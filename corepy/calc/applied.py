"""Преобразование XML и статистика виртуально надетых предметов."""
import hashlib


def effective_xml(xml_text, items, equip):
    """Возвращает XML с надетыми виртуальными предметами.

    `items` — записи applied.json, их передаёт вызывающий код.
    """
    if not items:
        return xml_text
    result = xml_text
    for entry in items:
        slot = entry.get("slot")
        text = entry.get("item")
        if not slot or not text:
            continue
        try:
            result = equip(result, text, slot)
        except Exception:  # noqa: BLE001
            continue
    return result


def stats_from_pob(calc):
    """Статы для диагностики, посчитанные PoB с учётом виртуальных предметов."""
    return {
        "Life": float(calc.get("life", 0)),
        "EnergyShield": float(calc.get("es", 0)),
        "TotalEHP": float(calc.get("ehp", 0)),
        "FireResist": float(calc.get("fire", 0)),
        "ColdResist": float(calc.get("cold", 0)),
        "LightningResist": float(calc.get("light", 0)),
        "ChaosResist": float(calc.get("chaos", 0)),
        "Armour": float(calc.get("armour", 0)),
        "Evasion": float(calc.get("evasion", 0)),
        "CritChance": float(calc.get("crit", 0)),
        "Str": float(calc.get("str", 0)),
        "Dex": float(calc.get("dex", 0)),
        "Int": float(calc.get("int", 0)),
        "Mana": float(calc.get("mana", 0)),
    }


def key_for(xml_text):
    return hashlib.sha1(xml_text.encode("utf-8")).hexdigest()[:12]
