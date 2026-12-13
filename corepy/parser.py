"""Порт ItemParser.ps1 на Python (для сверки с эталонным PowerShell-ядром)."""
import json
import os
import re

from . import paths

_db_cache = None


def load_db(path: str = None) -> dict:
    global _db_cache
    if _db_cache is None:
        path = path or paths.data_file("bases.json")
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        _db_cache = data.get("bases", data)
    return _db_cache


def empty_stats() -> dict:
    return {
        "life": 0.0, "es": 0.0, "armour": 0.0, "evasion": 0.0,
        "fire": 0.0, "cold": 0.0, "light": 0.0, "chaos": 0.0, "allEle": 0.0,
        "spirit": 0.0, "mana": 0.0, "str": 0.0, "dex": 0.0, "int": 0.0,
        "esPct": 0.0, "armourPct": 0.0, "evasionPct": 0.0, "lifePct": 0.0,
        "strPct": 0.0, "dexPct": 0.0, "intPct": 0.0, "spiritPct": 0.0,
    }


SLOT_RULES = [
    ("Ring", "Ring"), ("Amulet", "Amulet"), ("Talisman", "Amulet"), ("Belt", "Belt"),
    ("Gloves", "Gloves"), ("Boots", "Boots"),
    ("Helmet", "Helmet"), ("Tiara", "Helmet"), ("Crown", "Helmet"), ("Mask", "Helmet"),
    ("Cap", "Helmet"), ("Hood", "Helmet"), ("Greathelm", "Helmet"), ("Bascinet", "Helmet"),
    ("Armour", "Body Armour"), ("Vest", "Body Armour"), ("Raiment", "Body Armour"),
    ("Robe", "Body Armour"), ("Tunic", "Body Armour"), ("Coat", "Body Armour"),
    ("Jacket", "Body Armour"), ("Garb", "Body Armour"), ("Regalia", "Body Armour"),
    ("Plate", "Body Armour"), ("Mail", "Body Armour"), ("Cuirass", "Body Armour"),
    ("Shield", "Shield"), ("Focus", "Focus"), ("Quiver", "Quiver"),
    ("Flask", "Flask"), ("Jewel", "Jewel"),
]


def base_info(base_name, db=None):
    if not base_name:
        return None
    db = db or load_db()
    info = db.get(base_name)
    if not info:
        return None
    return {"slot": info.get("slot"), "armour": info.get("armour", 0),
            "evasion": info.get("evasion", 0), "es": info.get("es", 0)}


def find_base_name(name, db=None):
    if not name:
        return None
    db = db or load_db()
    best, best_len = None, 0
    low = name.lower()
    for n in db.keys():
        if len(n) > best_len and n.lower() in low:
            best, best_len = n, len(n)
    return best


def guess_slot(base_name: str, text: str) -> str:
    for pat, slot in SLOT_RULES:
        if pat in base_name:
            return slot
    if re.search(r"Attacks per Second|Critical Hit Chance|Physical Damage", text):
        return "Weapon"
    return "Unknown"


NUM = r"([+\-]?\d+(?:\.\d+)?)"

STAT_RULES = [
    ("life", r"%s\s*to\s*maximum\s+Life" % NUM),
    ("es", r"%s\s*to\s*maximum\s+Energy\s+Shield" % NUM),
    ("mana", r"%s\s*to\s*maximum\s+Mana" % NUM),
    ("spirit", r"%s\s*to\s+Spirit" % NUM),
    ("fire", r"%s%%\s*to\s*Fire\s+Resistance" % NUM),
    ("cold", r"%s%%\s*to\s*Cold\s+Resistance" % NUM),
    ("light", r"%s%%\s*to\s*Lightning\s+Resistance" % NUM),
    ("chaos", r"%s%%\s*to\s*Chaos\s+Resistance" % NUM),
    ("allEle", r"%s%%\s*to\s*all\s+(?:Elemental\s+)?Resistances" % NUM),
    ("str", r"%s\s*to\s*Strength" % NUM),
    ("dex", r"%s\s*to\s*Dexterity" % NUM),
    ("int", r"%s\s*to\s*Intelligence" % NUM),
    ("lifePct", r"%s%%\s*increased\s+(?:maximum\s+)?Life" % NUM),
    ("esPct", r"%s%%\s*increased\s+(?:maximum\s+)?Energy\s+Shield" % NUM),
    ("strPct", r"%s%%\s*increased\s+Strength" % NUM),
    ("dexPct", r"%s%%\s*increased\s+Dexterity" % NUM),
    ("intPct", r"%s%%\s*increased\s+Intelligence" % NUM),
    ("spiritPct", r"%s%%\s*increased\s+Spirit" % NUM),
    ("esPct", r"%s%%\s*increased\s+Energy\s+Shield" % NUM),
    ("armourPct", r"%s%%\s*increased\s+Armour" % NUM),
    ("evasionPct", r"%s%%\s*increased\s+Evasion" % NUM),
    ("evasion", r"%s\s*to\s*Evasion\s+Rating" % NUM),
    ("armour", r"%s\s*to\s*Armour" % NUM),
]


def is_item_text(text: str) -> bool:
    if not text:
        return False
    return bool(re.search(r"(?m)^Rarity:\s*\w+", text)) and "--------" in text


def is_russian_item(text: str) -> bool:
    if not text:
        return False
    if re.search(r"(?m)^(Редкость|Редкий|Уникальный|Волшебный|Обычный)\s*:", text):
        return True
    return "Уровень предмета" in text


def parse_item(text: str, db=None):
    if not text:
        return None
    db = db or load_db()
    raw = text.replace("\r", "")
    lines = [l.strip() for l in raw.split("\n")]

    first = None
    for i, l in enumerate(lines):
        m = re.match(r"^Rarity:\s*(\w+)", l)
        if m:
            first = i
            rarity = m.group(1)
            break
    if first is None:
        return None

    header = []
    for i in range(first + 1, len(lines)):
        l = lines[i]
        if not l:
            continue
        if re.match(r"^-+$", l):
            break
        header.append(l)
        if len(header) >= 3:
            break

    name = header[0] if header else ""
    base = None
    binfo = None
    matched_base = None
    if rarity == "Normal":
        base = name
        binfo = base_info(base, db)
    elif len(header) >= 2:
        base = header[1]
        binfo = base_info(base, db)
        if not binfo:
            match = find_base_name(base, db)
            if match:
                binfo = base_info(match, db)
                matched_base = match
    else:
        base = find_base_name(name, db)
        if base:
            binfo = base_info(base, db)
    if not base:
        base = name

    stats = empty_stats()
    mods = []
    props = {}
    item_level = 0
    quality = 0
    in_mods = False

    for line in lines:
        l = line.strip()
        if not l:
            continue
        if re.match(r"^-+$", l):
            in_mods = True
            continue

        m = re.match(r"^Item Level:\s*(\d+)", l)
        if m:
            item_level = int(m.group(1)); continue
        m = re.match(r"^Quality:\s*\+?(\d+)", l)
        if m:
            quality = int(m.group(1)); continue
        m = re.match(r"^Armour:\s*(\d+)", l)
        if m:
            props["armour"] = int(m.group(1)); continue
        m = re.match(r"^Evasion Rating:\s*(\d+)", l)
        if m:
            props["evasion"] = int(m.group(1)); continue
        m = re.match(r"^Energy Shield:\s*(\d+)", l)
        if m:
            props["es"] = int(m.group(1)); continue
        m = re.match(r"^Spirit:\s*(\d+)", l)
        if m:
            props["spirit"] = int(m.group(1)); continue
        m = re.match(r"^Mana:\s*(\d+)", l)
        if m:
            props["mana"] = int(m.group(1)); continue
        if re.match(r"^(Sockets|Requirements|Level|Str|Dex|Int|Unique ID):", l):
            continue
        if re.match(r"^(Corrupted)$", l):
            continue

        if re.match(r"^[+\-]?\d", l) or re.search(r"increased|reduced|Adds|Grants|Regenerate|Leech|Chance|Recover|Convert", l):
            mods.append(l)

    for m in mods:
        for key, pat in STAT_RULES:
            mm = re.search(pat, m)
            if mm:
                stats[key] += float(mm.group(1))
                break

    stats["fire"] += stats["allEle"]
    stats["cold"] += stats["allEle"]
    stats["light"] += stats["allEle"]

    for k in ("es", "armour", "evasion", "spirit"):
        if props.get(k):
            stats[k] = float(props[k])

    slot = binfo["slot"] if binfo else guess_slot(base, raw)
    if "Charm" in base:
        slot = "Charm"

    pob_base = matched_base or base
    pob_text = raw
    if pob_base != base:
        idx = lines.index(base) if base in lines else -1
        if idx >= 0:
            copy = list(lines)
            copy[idx] = pob_base
            pob_text = "\n".join(copy)

    return {
        "rarity": rarity,
        "name": name,
        "base": base,
        "slot": slot,
        "itemLevel": item_level,
        "quality": quality,
        "stats": stats,
        "mods": mods,
        "raw": raw,
        "pobText": pob_text,
        "pobBase": pob_base,
        "baseInfo": binfo,
    }
