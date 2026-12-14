"""Порт Trade.ps1 + TradePrice.ps1: запросы к официальному трейду."""
import base64
import json
import os
import time
import urllib.parse
import zlib
from datetime import datetime, timedelta

import requests

from .store import paths
PRICES_TTL_MIN = 60
DEFAULT_LEAGUE = "Conquerors of Wraeclast"
UA = "PoE2Pawn/1.0 (personal build advisor)"
BASE = "https://www.pathofexile.com/api/trade2"

_stats = None
_prices = None
_prices_saved = None


def load_prices():
    """Кэш цен с диска: {key: {text, amount, currency}}, живёт час."""
    global _prices, _prices_saved
    if _prices is not None:
        return _prices
    _prices = {}
    PRICES_PATH = paths.data_write("prices.json")
    if os.path.exists(PRICES_PATH):
        try:
            with open(PRICES_PATH, encoding="utf-8") as f:
                data = json.load(f)
            saved = datetime.fromisoformat(data.get("savedAt"))
            if datetime.now() - saved < timedelta(minutes=PRICES_TTL_MIN):
                _prices = data.get("prices") or {}
                _prices_saved = saved
        except Exception:  # noqa: BLE001
            _prices = {}
    return _prices


def save_prices():
    global _prices_saved
    if _prices is None:
        return
    PRICES_PATH = paths.data_write("prices.json")
    os.makedirs(os.path.dirname(PRICES_PATH), exist_ok=True)
    _prices_saved = datetime.now()
    with open(PRICES_PATH, "w", encoding="utf-8") as f:
        json.dump({"savedAt": _prices_saved.isoformat(), "prices": _prices}, f, ensure_ascii=False)


def stats_map():
    global _stats
    if _stats is None:
        with open(paths.data_file("trade-stats.json"), encoding="utf-8-sig") as f:
            data = json.load(f)
        _stats = data.get("stats", {})
    return _stats


def _norm(text):
    """Нормализация формулировки: «+#% total …» и «#% total …» — одно и то же."""
    return (str(text or "").strip().lstrip("+").replace("  ", " ").lower())


def stat_id(text):
    """Ищет id стата в справочнике: сначала точно, потом по нормализованному виду."""
    smap = stats_map()
    if text in smap:
        return smap[text]
    target = _norm(text)
    for key, value in smap.items():
        if _norm(key) == target:
            return value
    return None


def build_query(row, status="any"):
    """row = {cat, stats:[{text,min}]} → JSON-строка запроса трейда."""
    smap = stats_map()
    filters = []
    for s in row.get("stats") or []:
        sid = stat_id(s.get("text"))
        if not sid:
            continue
        filters.append({"id": sid, "value": {"min": int(s.get("min") or 0)}, "disabled": False})
    if not filters or not row.get("cat"):
        return None
    query = {
        "query": {
            "status": {"option": status},
            "stats": [{"type": "and", "filters": filters}],
            "filters": {"type_filters": {"filters": {"category": {"option": row["cat"]}}}},
        },
        "sort": {"price": "asc"},
    }
    return json.dumps(query, separators=(",", ":"))


# ---- единый генератор публичных ссылок на поиск трейда ---------------------

def encode_query(query_json: str) -> str:
    """Id поиска: base64url(gzip(json запроса)) — так его понимает сайт трейда."""
    raw = (query_json or "").encode("utf-8")
    comp = zlib.compressobj(6, zlib.DEFLATED, 31)
    blob = comp.compress(raw) + comp.flush()
    return base64.urlsafe_b64encode(blob).decode("ascii").rstrip("=")


def search_url(search_id: str, league=None) -> str:
    league_enc = requests.utils.quote(league or current_league())
    return f"https://www.pathofexile.com/trade2/search/poe2/{league_enc}/{search_id}"


def url_for_query(query_json: str, league=None) -> str:
    """Готовая ссылка на сайт трейда по JSON запроса."""
    return search_url(encode_query(query_json), league)


def attach_plan_links(plan, league=None):
    """Добавляет trade_url и причину его отсутствия к пунктам плана закупки."""
    for p in plan or []:
        p["trade_url"] = None
        p["trade_note"] = None
        if not p.get("cat") or not p.get("stats"):
            p["trade_note"] = "недостаточно данных для ссылки: нет категории или статов"
            continue
        try:
            query = build_query({"cat": p["cat"], "stats": p["stats"]})
        except Exception:  # noqa: BLE001
            query = None
        if not query:
            p["trade_note"] = "ни один стат не найден в справочнике трейда"
            continue
        p["trade_url"] = url_for_query(query, league)
    return plan


def _request(method, url, body=None):
    for attempt in range(2):
        try:
            if method == "POST":
                r = requests.post(url, data=body, headers={"Content-Type": "application/json", "User-Agent": UA}, timeout=30)
            else:
                r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
            if r.status_code == 429:
                # не ждём обещанные сотни секунд: честно сообщаем о лимите
                wait = int(r.headers.get("Retry-After") or (30 + attempt * 30))
                if attempt == 0 and wait <= 15:
                    time.sleep(wait)
                    continue
                raise RuntimeError(f"трейд ограничил запросы, подожди {wait} с")
            r.raise_for_status()
            return r.json()
        except Exception:  # noqa: BLE001
            if attempt == 1:
                raise
            time.sleep(2)
    return None


def current_league():
    try:
        from .store import config
        return config.load().get("league") or DEFAULT_LEAGUE
    except Exception:  # noqa: BLE001
        return DEFAULT_LEAGUE


def price_for_query(query_json, league=None):
    league = league or current_league()
    league_enc = requests.utils.quote(league)
    search = _request("POST", f"{BASE}/search/{league_enc}", query_json)
    if not search or not search.get("id") or not search.get("result"):
        return {"text": "нет предложений", "amount": "", "currency": "", "count": 0}

    ids = ",".join(search["result"][:10])
    time.sleep(2)
    fetch = _request("GET", f"{BASE}/fetch/{ids}?query={search['id']}")
    if not fetch:
        return {"text": "цена скрыта", "amount": "", "currency": "", "count": 0}

    prices = []
    for item in fetch.get("result") or []:
        st = item.get("listing") or {}
        pr = st.get("price") or {}
        if pr.get("amount") is not None and pr.get("currency"):
            account = (st.get("account") or {})
            prices.append({
                "amount": float(pr["amount"]),
                "currency": str(pr["currency"]),
                "online": bool(account.get("online")),
            })
    if not prices:
        return {"text": "цена скрыта", "amount": "", "currency": "", "count": 0}

    cur = max({c: sum(1 for p in prices if p["currency"] == c) for c in {p["currency"] for p in prices}}.items(),
              key=lambda kv: kv[1])[0]
    same = sorted([p for p in prices if p["currency"] == cur], key=lambda p: p["amount"])
    med = same[len(same) // 2]["amount"]
    mn = same[0]["amount"]
    online = [p for p in same if p["online"]]
    online_med = online[(len(online) - 1) // 2]["amount"] if online else None

    ratio = (med / mn) if mn > 0 else 1
    if online_med is not None:
        main_text = f"{online_med:.0f}"
    elif ratio >= 3:
        main_text = f"от {mn:.0f}"
    elif mn == med:
        main_text = f"{med:.0f}"
    else:
        main_text = f"{mn:.0f}–{med:.0f}"

    second = ""
    if online_med is not None and mn <= online_med * 0.75:
        second = f"{mn:.0f}"

    trade_url = search_url(search["id"], league)
    return {
        "text": f"{main_text} {cur}",
        "amount": main_text,
        "amount2": second,
        "currency": cur,
        "count": len(prices),
        "median": med,
        "min": mn,
        "onlineMedian": online_med,
        "url": trade_url,
        "searchId": search["id"],
    }
