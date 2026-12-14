"""Виртуально надетые предметы: план пересчитывается, будто они уже на тебе."""
import hashlib
import json
import os

from .. import parser as itemparser  # noqa: F401  (совместимость импорта)
from ..pob import pob_calc
from . import paths


def _file():
    return paths.data_write("applied.json")


def load():
    path = _file()
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:  # noqa: BLE001
        return []


def save(items):
    with open(_file(), "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)


def add(slot, item_text, name):
    items = load()
    items = [x for x in items if x.get("slot") != slot]
    items.append({"slot": slot, "item": item_text, "name": name})
    save(items)
    return items


def remove(slot=None):
    if slot is None:
        save([])
        return []
    items = [x for x in load() if x.get("slot") != slot]
    save(items)
    return items


def effective_xml(xml_text):
    """Возвращает XML с надетыми виртуальными предметами."""
    items = load()
    if not items:
        return xml_text
    result = xml_text
    for entry in items:
        slot = entry.get("slot")
        text = entry.get("item")
        if not slot or not text:
            continue
        try:
            result = pob_calc.equip(result, text, slot)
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
