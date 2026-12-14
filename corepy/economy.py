"""Этап 3.1: экономика кандидатов — сколько урона даёт апгрейд за свою цену."""
from . import dev as devmod
from . import trade as trademod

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


def _category(slot_ru):
    for slot, ru in SLOT_RU.items():
        if ru == slot_ru:
            return SLOT_CATEGORY.get(slot)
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
            # цена «просто мода» — это 1 алх; чтобы цифра была осмысленной,
            # для украшений требуем ещё и жизнь, как на реальном апгрейде
            "extra": ({"text": "# to maximum Life", "min": 70}
                      if cat.startswith("accessory.") else None),
        })
    out.sort(key=lambda r: -r["dps"])
    return out[:limit]


def price_candidates(candidates):
    """Добавляет цену и эффективность. Цены берутся из кэша, иначе из трейда."""
    cache = trademod.load_prices()
    fetched = False

    for cand in candidates:
        key = f"eco|{cand['slot']}|{cand['stat']}|{cand['min']}"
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

        try:
            amount = float(price.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0.0
        if amount > 0:
            cand["per_currency"] = round(cand["dps"] / amount, 2)
        else:
            cand["per_currency"] = None

    if fetched:
        trademod.save_prices()

    priced = [c for c in candidates if c.get("price") and c.get("per_currency")]
    priced.sort(key=lambda c: -c["per_currency"])
    for i, cand in enumerate(priced):
        cand["best"] = i == 0
    return candidates
