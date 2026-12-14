"""Экономика кандидатов и Upgrade Advisor.

Слой строго отделён от расчётов: `/api/dev` даёт варианты, этот модуль добавляет
цену трейда и считает эффективность в Divine.
"""
import time

from .calc import dev as devmod  # noqa: F401  (оставлено для совместимости импорта)
from .market import rates
from .market import trade as trademod
from .store import config

SLOT_CATEGORY = {
    "Ring 1": "accessory.ring",
    "Ring 2": "accessory.ring",
    "Amulet": "accessory.amulet",
    "Belt": "accessory.belt",
    "Helmet": "armour.helmet",
    "Body Armour": "armour.chest",
    "Gloves": "armour.gloves",
    "Boots": "armour.boots",
}

SLOT_RU = {
    "Ring 1": "кольцо 1",
    "Ring 2": "кольцо 2",
    "Amulet": "амулет",
}

# курс задаётся в настройках; в коде никакого «примерного» курса нет
DEFAULT_DIVINE_RATE = 0.0

# валюты, которые умеем переводить в Divine при известном курсе хаоса
DIVINE_ALIASES = {"divine", "divines"}
CHAOS_ALIASES = {"chaos", "chaoses"}


def _category(slot_ru):
    for slot, ru in SLOT_RU.items():
        if ru == slot_ru:
            return SLOT_CATEGORY.get(slot)
    return None


def divine_rate():
    """Сколько хаоса в одном Divine.

    Ручной divineRate из настроек важнее; если его нет — берём авто-курс
    (кэш 2 часа, при ошибке сети 0).
    """
    cfg = config.load()
    try:
        value = float(cfg.get("divineRate") or 0)
    except (TypeError, ValueError):
        value = 0
    manual = value if value > 0 else None
    if manual is not None:
        return manual
    try:
        league = cfg.get("league") or trademod.DEFAULT_LEAGUE
        return rates.get_rate(manual_rate=manual, league=league)
    except Exception:  # noqa: BLE001
        return DEFAULT_DIVINE_RATE


def strip_slot(label, slot):
    """Подпись из dev уже содержит слот — в отчёте он отдельным полем."""
    prefix = f"{slot} · "
    return label[len(prefix):] if label and label.startswith(prefix) else (label or "")


def to_divine(amount, currency, rate):
    """Перевод суммы в Divine.

    divine → как есть; chaos → делим на курс; неизвестная валюта → None.
    Нулевая или отсутствующая сумма → None (никакого деления на ноль).
    """
    try:
        value = float(amount)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    cur = (currency or "").lower()
    if cur in DIVINE_ALIASES:
        return value
    if cur in CHAOS_ALIASES:
        if rate and rate > 0:
            return value / rate
        return None
    return None


def _slot_resists(slots, slot_ru):
    """Суммарные стихийные резисты на текущем предмете слота."""
    if not slots:
        return 0.0
    name = None
    for slot, ru in SLOT_RU.items():
        if ru == slot_ru:
            name = slot
            break
    if not name:
        return 0.0
    item = slots.get(name) or {}
    stats = item.get("stats") or {}
    try:
        return float(stats.get("fire", 0) or 0) + float(stats.get("cold", 0) or 0) \
            + float(stats.get("light", 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def resistance_filter(res_sum, keep_ratio=0.75, threshold=30.0):
    """Требование сохранить резисты при поиске замены.

    Возвращает стат-фильтр для трейда или None, если предмет «пустой».
    """
    if res_sum is None or res_sum < threshold:
        return None
    need = int(round(res_sum * keep_ratio))
    if need <= 0:
        return None
    return {"text": "#% total Elemental Resistance", "min": need}


def build_candidates(rows, limit=6, slots=None):
    """Оставляет только моды на шмот, которые можно искать в трейде."""
    out = []
    for row in rows:
        if row.get("kind") != "mod":
            continue
        if not row.get("stat") or not row.get("min"):
            continue
        slot = row.get("best_slot")
        if not slot:
            continue
        cat = _category(slot)
        if not cat:
            continue
        res_sum = _slot_resists(slots, slot)
        out.append({
            "slot": slot,
            "label": row.get("label"),
            "dps": float(row.get("dps") or 0),
            "ehp": float(row.get("ehp") or 0),
            "stat": row.get("stat"),
            "min": int(row.get("min") or 0),
            "cat": cat,
            # «просто мод» стоит 1 алх; для украшений требуем ещё и жизнь
            "extra": ({"text": "# to maximum Life", "min": 70}
                      if cat.startswith("accessory.") else None),
            # чтобы не покупать «пустую болванку», сохраняем резисты текущего предмета
            "res_filter": resistance_filter(res_sum),
            "res_sum": res_sum,
        })
    out.sort(key=lambda r: -r["dps"])
    return out[:limit]


def apply_metrics(cand, rate):
    """Заполняет экономические поля кандидата по уже полученной цене."""
    price = cand.get("price") or {}
    median = price.get("median")
    currency = price.get("currency") or ""
    available = bool(median) and float(median) > 0

    cand["dps_gain"] = round(float(cand.get("dps") or 0), 2)
    cand["ehp_gain"] = round(float(cand.get("ehp") or 0), 2)
    cand["price_available"] = available
    cand["price_value"] = float(median) if available else None
    cand["currency"] = currency or None
    cand["trade_url"] = price.get("url")
    cand["price_source"] = cand.get("price_source") or ("trade" if available else None)

    if not available:
        cand["price_divine"] = None
        cand["dps_per_divine"] = None
        # совместимость с прошлым полем
        cand["per_currency"] = None
        cand["divine"] = None
        return cand

    price_divine = to_divine(median, currency, rate)
    cand["price_divine"] = round(price_divine, 4) if price_divine else None
    if price_divine and price_divine > 0:
        cand["dps_per_divine"] = round(cand["dps_gain"] / price_divine, 2)
    else:
        cand["dps_per_divine"] = None

    # старые поля остаются для обратной совместимости UI
    cand["per_currency"] = round(cand["dps_gain"] / float(median), 2)
    cand["divine"] = cand["price_divine"]
    return cand


def price_candidates(candidates, time_budget=25.0, use_cache=True):
    """Добавляет цену (медиана) и экономические метрики."""
    cache = trademod.load_prices() if use_cache else {}
    fetched = False
    rate = divine_rate()
    league = config.load().get("league") or trademod.DEFAULT_LEAGUE
    started = time.time()

    for cand in candidates:
        if time.time() - started > time_budget:
            cand.setdefault("note", "не успели спросить цену — лимит времени")
            cand["price_available"] = False
            cand["price_divine"] = None
            cand["dps_per_divine"] = None
            continue
        key = (f"eco3|{cand['slot']}|{cand['stat']}|{cand['min']}|"
               f"{bool(cand.get('extra'))}|{(cand.get('res_filter') or {}).get('min', 0)}")
        price = cache.get(key) if use_cache else None
        from_cache = price is not None
        if price is None:
            query = trademod.build_query({
                "cat": cand["cat"],
                "stats": ([{"text": cand["stat"], "min": cand["min"]}]
                          + ([cand["extra"]] if cand.get("extra") else [])
                          + ([cand["res_filter"]] if cand.get("res_filter") else [])),
            })
            if not query:
                cand["price"] = None
                cand["note"] = "нет соответствия в справочнике трейда"
                apply_metrics(cand, rate)
                continue
            try:
                price = trademod.price_for_query(query, league=league)
                cache[key] = price
                fetched = True
            except Exception as e:  # noqa: BLE001
                cand["price"] = None
                cand["note"] = f"трейд не ответил: {e}"
                apply_metrics(cand, rate)
                continue
        cand["price"] = price
        cand["price_source"] = "cache" if from_cache else "trade"
        apply_metrics(cand, rate)

    if fetched and use_cache:
        trademod.save_prices()

    priced = [c for c in candidates if c.get("dps_per_divine")]
    priced.sort(key=lambda c: -c["dps_per_divine"])
    for i, cand in enumerate(priced):
        cand["best"] = i == 0
    return candidates


def rank(candidates, mode="value"):
    """Сортировка под режим. Кандидаты без цены в value-рейтинг не попадают."""
    if mode == "dps":
        return sorted(candidates, key=lambda c: -(c.get("dps_gain") or 0))
    if mode == "defense":
        return sorted(candidates, key=lambda c: -(c.get("ehp_gain") or 0))
    if mode == "balanced":
        return sorted(candidates, key=lambda c: -((c.get("dps_gain") or 0) + (c.get("ehp_gain") or 0) * 0.35))
    # value: только те, у кого есть цена в Divine
    priced = [c for c in candidates if c.get("dps_per_divine")]
    return sorted(priced, key=lambda c: -c["dps_per_divine"])


def summary(candidates):
    """Компактные карточки для верха вкладки."""
    def first(rows):
        return rows[0] if rows else None

    def card(cand, value_key, value_fmt):
        if not cand:
            return {"available": False, "value": None, "slot": None, "mod": None}
        raw = cand.get(value_key)
        return {
            "available": raw is not None,
            "value": value_fmt(raw) if raw is not None else None,
            "slot": cand.get("slot"),
            "mod": strip_slot(cand.get("label"), cand.get("slot")),
            "trade_url": cand.get("trade_url"),
        }

    by_dps = first(rank(candidates, "dps"))
    by_value = first(rank(candidates, "value"))
    by_def = first([c for c in rank(candidates, "defense") if (c.get("ehp_gain") or 0) > 0])
    by_bal = first(rank(candidates, "balanced"))

    return {
        "dps": card(by_dps, "dps_gain", lambda v: round(v, 2)),
        "value": card(by_value, "dps_per_divine", lambda v: round(v, 2)),
        "defense": card(by_def, "ehp_gain", lambda v: round(v, 2)),
        "balanced": card(by_bal, "dps_gain", lambda v: round((v or 0) +
                        (by_bal.get("ehp_gain") or 0) * 0.35 if by_bal else 0, 2)),
    }


def advisor(candidates, budget=None, currency="divine", mode="value"):
    """Тройка лучших апгрейдов. В value-режиме — по dps_per_divine."""
    rate = divine_rate()
    ranked = rank(candidates, mode)
    no_price = [c for c in candidates if not c.get("dps_per_divine")]

    fits, too_expensive = [], []
    for cand in ranked:
        if budget is None:
            fits.append(cand)
            continue
        price_divine = cand.get("price_divine")
        if price_divine is None:
            no_price.append(cand)
            continue
        (fits if price_divine <= budget else too_expensive).append(cand)

    advice = []
    for i, cand in enumerate(fits[:3], start=1):
        price_text = (cand.get("price") or {}).get("text") or "?"
        advice.append({
            "place": i,
            "slot": cand["slot"],
            "mod": strip_slot(cand["label"], cand["slot"]),
            "label": cand["label"],
            "dps_gain": cand.get("dps_gain"),
            "ehp_gain": cand.get("ehp_gain"),
            "price": price_text,
            "price_available": cand.get("price_available", False),
            "price_value": cand.get("price_value"),
            "currency": cand.get("currency"),
            "price_divine": cand.get("price_divine"),
            "dps_per_divine": cand.get("dps_per_divine"),
            "per_currency": cand.get("per_currency"),
            "price_source": cand.get("price_source"),
            "trade_url": cand.get("trade_url"),
            "url": cand.get("trade_url"),
        })

    note = None
    if mode == "value" and rate <= 0:
        note = ("курс Divine не задан — эффективность в Divine недоступна. "
                "Укажи divineRate в настройках (сколько хаоса в 1 Divine).")
    elif mode == "value" and not fits:
        note = "в бюджете ничего не нашлось — подними бюджет или снизь требования"
    elif mode == "value" and len(no_price) == len(candidates):
        note = "ни для одного кандидата нет цены трейда"

    return {
        "advice": advice,
        "mode": mode,
        "summary": summary(candidates),
        "fits": len(fits),
        "too_expensive": len(too_expensive),
        "no_price": len(no_price),
        "unknown": len(no_price),
        "rate": rate,
        "note": note,
    }
