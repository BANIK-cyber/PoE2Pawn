"""Автоматический курс Divine.

Порядок: ручной divineRate из настроек → кэш (2 часа) → запрос к API биржи.
Любая ошибка сети даёт 0 — то есть прежнее поведение «курс недоступен».
"""
import json
import os
import statistics
import time
from datetime import datetime, timedelta

import requests

from . import paths
from . import settings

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


def _league():
    try:
        return settings.load().get("league") or "Conquerors of Wraeclast"
    except Exception:  # noqa: BLE001
        return "Conquerors of Wraeclast"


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


def fetch_rate(league=None):
    """Пробует источники по очереди. Возвращает (rate, source) или (None, None)."""
    league = league or _league()
    for name, fn in (("trade-exchange", _fetch_trade), ("poe2scout", _fetch_scout)):
        try:
            rate = fn(league)
        except Exception:  # noqa: BLE001
            continue
        if rate and rate > 0:
            return float(rate), name
    return None, None


def manual_rate():
    try:
        value = float(settings.load().get("divineRate") or 0)
        return value if value > 0 else None
    except (TypeError, ValueError):
        return None


def get_rate(force=False, league=None):
    """Курс хаоса за 1 Divine. 0 — курс недоступен."""
    manual = manual_rate()
    if manual:
        return manual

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


def status():
    """Для UI: откуда курс и когда обновлён."""
    manual = manual_rate()
    if manual:
        return {"rate": manual, "source": "manual"}
    cached = _read_cache()
    return {"rate": cached.get("rate") or 0, "source": cached.get("source") or "unavailable"}
