"""Автоматический курс Divine.

``get_rate``: ручной курс → свежий кэш (2 часа) → обменник Trade Exchange →
poe2scout → 0, если курс недоступен. ``status`` ничего не запрашивает в сеть и
не читает конфиг: отдаёт ``{rate, source, updatedAt}`` из ручного курса
(``manual``) или свежего файла кэша (``trade-exchange``/``poe2scout``), иначе
честный 0 с источником ``unavailable``.
"""
import json
import statistics
from datetime import datetime, timedelta

import requests

from ..store import paths

TTL_HOURS = 2
TIMEOUT = 4
UA = "PoE2Pawn/1.0 (personal build advisor)"
TRADE_BASE = "https://www.pathofexile.com/api/trade2"
SCOUT_BASE = "https://poe2scout.com/api"

_cache = {"rate": None, "saved": None, "source": None}


def _cache_path():
    return paths.data_write("divine-rate.json")


def _read_cache():
    global _cache
    try:
        with open(_cache_path(), encoding="utf-8") as f:
            data = json.load(f)
        saved = datetime.fromisoformat(data["savedAt"])
        if datetime.now() - saved < timedelta(hours=TTL_HOURS):
            _cache = {"rate": float(data["rate"]), "saved": saved,
                      "source": data.get("source") or "cache"}
        return _cache
    except Exception:  # noqa: BLE001
        return _cache


def _write_cache(rate, source):
    global _cache
    try:
        saved = datetime.now()
        with open(_cache_path(), "w", encoding="utf-8") as f:
            json.dump({"rate": rate, "source": source, "savedAt": saved.isoformat()}, f)
        _cache = {"rate": rate, "saved": saved, "source": source}
    except Exception:  # noqa: BLE001
        pass


def _fetch_trade(league):
    """Официальная биржа: сколько хаоса просят за 1 Divine."""
    url = f"{TRADE_BASE}/exchange/{requests.utils.quote(league)}"
    body = {
        # сортировка по цене для биржи не поддерживается (Unknown sort key)
        "query": {"status": {"option": "online"}, "have": ["chaos"],
                  "want": ["divine"], "minimum": 1},
    }
    r = requests.post(url, json=body, headers={"User-Agent": UA,
                                               "Content-Type": "application/json"},
                      timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()

    rates = []
    result = data.get("result") or {}
    # биржа может вернуть как готовые офферы, так и список id для отдельного fetch
    if isinstance(result, list) and result and isinstance(result[0], str):
        ids = ",".join(result[:10])
        r2 = requests.get(f"{TRADE_BASE}/fetch/{ids}?query={data.get('id')}",
                          headers={"User-Agent": UA}, timeout=TIMEOUT)
        if r2.status_code == 200:
            result = r2.json().get("result") or {}
    entries = result.values() if isinstance(result, dict) else result
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        for offer in ((entry.get("listing") or {}).get("offers") or []):
            have = offer.get("exchange") or {}
            want = offer.get("item") or {}
            try:
                amount = float(have.get("amount") or 0)
                for_amount = float(want.get("amount") or 0)
            except (TypeError, ValueError):
                continue
            if have.get("currency") == "chaos" and want.get("currency") == "divine" and for_amount > 0:
                rates.append(amount / for_amount)
    if not rates:
        return None
    rates.sort()
    return statistics.median(rates)


def _fetch_scout(league):
    """Запасной источник: poe2scout.com."""
    url = f"{SCOUT_BASE}/items/currency"
    r = requests.get(url, params={"league": league}, headers={"User-Agent": UA}, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()
    rows = data if isinstance(data, list) else data.get("items") or []
    divine = chaos = None
    for row in rows:
        name = str(row.get("name") or row.get("apiId") or "").lower()
        price = row.get("currentPrice") or row.get("price") or row.get("chaosEquivalent")
        try:
            price = float(price) if price is not None else None
        except (TypeError, ValueError):
            price = None
        if price is None:
            continue
        if "divine" in name:
            divine = price
        elif name in ("chaos", "chaos orb"):
            chaos = price
    if divine and chaos:
        return chaos / divine
    return divine if divine and divine > 1 else None


def fetch_rate(league):
    """Пробует источники по очереди. Возвращает (rate, source) или (None, None)."""
    for name, fn in (("trade-exchange", _fetch_trade), ("poe2scout", _fetch_scout)):
        try:
            rate = fn(league)
        except Exception:  # noqa: BLE001
            continue
        if rate and rate > 0:
            return float(rate), name
    return None, None


def get_rate(*, manual_rate: float | None, league: str, force: bool = False) -> float:
    """Курс хаоса за 1 Divine. 0 — курс недоступен."""
    if manual_rate and manual_rate > 0:
        return float(manual_rate)

    if not force:
        cached = _read_cache()
        if cached.get("rate"):
            return float(cached["rate"])

    try:
        rate, source = fetch_rate(league)
    except Exception:  # noqa: BLE001  (сеть подвела — ведём себя как раньше)
        return 0.0
    if rate:
        _write_cache(rate, source)
        return rate
    return 0.0


def status(manual_rate: float | None = None):
    """Для UI: курс, источник и время обновления (ISO 8601).

    Ручной курс важнее кэша; иначе читается свежий файл кэша. Если
    надёжного курса нет, возвращается честный 0 с источником unavailable.
    """
    if manual_rate and manual_rate > 0:
        return {"rate": float(manual_rate), "source": "manual", "updatedAt": None}
    cached = _read_fresh_cache_file()
    if cached is None:
        return {"rate": 0, "source": "unavailable", "updatedAt": None}
    return cached


def _read_fresh_cache_file():
    """Свежий кэш из файла с известным источником; память и сеть не трогает."""
    try:
        with open(_cache_path(), encoding="utf-8") as f:
            data = json.load(f)
        saved = datetime.fromisoformat(data["savedAt"])
        rate = float(data["rate"])
        source = data.get("source")
        fresh = datetime.now() - saved < timedelta(hours=TTL_HOURS)
        if not fresh or source not in ("trade-exchange", "poe2scout") or rate <= 0:
            return None
        return {"rate": rate, "source": source, "updatedAt": saved.isoformat()}
    except Exception:  # noqa: BLE001  (нет или битый файл кэша — курс недоступен)
        return None
