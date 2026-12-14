"""Этапы 3.1–3.3: экономика кандидатов, поиск под бюджет и советник."""
import time
from . import dev as devmod
from . import trade as trademod
from . import settings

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

# во сколько хаоса обычно оценивается диван: настраивается в конфиге
DEFAULT_DIVINE_RATE = 0.0


def _category(slot_ru):
    for slot, ru in SLOT_RU.items():
        if ru == slot_ru:
            return SLOT_CATEGORY.get(slot)
    return None


def divine_rate():
    """Сколько хаоса в одном Divine. Берём из настроек, иначе 0 (конвертация выключена)."""
    cfg = settings.load()
    try:
        return float(cfg.get("divineRate") or DEFAULT_DIVINE_RATE)
    except (TypeError, ValueError):
        return DEFAULT_DIVINE_RATE


def strip_slot(label, slot):
    """Подпись из dev уже содержит слот — в отчёте он отдельным полем."""
    prefix = f"{slot} · "
    return label[len(prefix):] if label and label.startswith(prefix) else (label or "")


def _to_divine(amount, currency, rate):
    if amount is None:
        return None
    if currency == "divine":
        return float(amount)
    if currency == "chaos" and rate > 0:
        return float(amount) / rate
    if currency in ("alch", "aug", "transmute") and rate > 0:
        return float(amount) / (rate * 20)
    return None


def build_candidates(rows, limit=6):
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
        })
    out.sort(key=lambda r: -r["dps"])
    return out[:limit]


def price_candidates(candidates, time_budget=25.0):
    """Добавляет цену (медиана), эффективность и ссылку на поиск в трейде."""
    cache = trademod.load_prices()
    fetched = False
    rate = divine_rate()
    started = time.time()

    for cand in candidates:
        if time.time() - started > time_budget:
            cand.setdefault("note", "не успели спросить цену — лимит времени")
            continue
        key = f"eco2|{cand['slot']}|{cand['stat']}|{cand['min']}|{bool(cand.get('extra'))}"
        price = cache.get(key)
        if price is None:
            query = trademod.build_query({
                "cat": cand["cat"],
                "stats": ([{"text": cand["stat"], "min": cand["min"]}]
                          + ([cand["extra"]] if cand.get("extra") else [])),
            })
            if not query:
                cand["price"] = None
                cand["note"] = "нет соответствия в справочнике трейда"
                continue
            try:
                price = trademod.price_for_query(query)
                cache[key] = price
                fetched = True
            except Exception as e:  # noqa: BLE001
                cand["price"] = None
                cand["note"] = f"трейд не ответил: {e}"
                continue
        cand["price"] = price

        median = price.get("median")
        currency = price.get("currency") or ""
        cand["median"] = median
        cand["currency"] = currency
        cand["url"] = price.get("url")

        if median and median > 0:
            cand["per_currency"] = round(cand["dps"] / float(median), 2)
        else:
            cand["per_currency"] = None

        cand["divine"] = _to_divine(median, currency, rate)

    if fetched:
        trademod.save_prices()

    priced = [c for c in candidates if c.get("per_currency")]
    priced.sort(key=lambda c: -c["per_currency"])
    for i, cand in enumerate(priced):
        cand["best"] = i == 0
    return candidates


def advisor(candidates, budget=None, currency="divine"):
    """Этап 3.3: тройка лучших апгрейдов в рамках бюджета."""
    rate = divine_rate()
    fits, too_expensive, unknown = [], [], []

    for cand in candidates:
        if not cand.get("per_currency"):
            unknown.append(cand)
            continue
        if budget is None:
            fits.append(cand)
            continue
        divine = cand.get("divine")
        if divine is None:
            unknown.append(cand)
            continue
        if divine <= budget:
            fits.append(cand)
        else:
            too_expensive.append(cand)

    fits.sort(key=lambda c: -c["per_currency"])
    top = fits[:3]

    advice = []
    for i, cand in enumerate(top, start=1):
        price = cand["price"].get("text") if cand.get("price") else "?"
        advice.append({
            "place": i,
            "slot": cand["slot"],
            "mod": strip_slot(cand["label"], cand["slot"]),
            "dps": round(cand["dps"], 2),
            "price": price,
            "divine": round(cand["divine"], 2) if cand.get("divine") is not None else None,
            "per_currency": cand["per_currency"],
            "url": cand.get("url"),
        })

    note = None
    if rate <= 0:
        note = ("курс Divine не задан — бюджет не проверяется. "
                "Укажи divineRate в настройках (сколько хаоса в 1 Divine).")
    elif not fits:
        note = "в бюджете ничего не нашлось — подними бюджет или снизь требования"

    return {
        "advice": advice,
        "fits": len(fits),
        "too_expensive": len(too_expensive),
        "unknown": len(unknown),
        "rate": rate,
        "note": note,
    }
