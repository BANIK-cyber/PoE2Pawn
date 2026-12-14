"""Разбор справочника баз предметов из данных Path of Building."""
import os
import re


SLOT_MAP = {
    "amulet": "Amulet", "talisman": "Amulet",
    "belt": "Belt", "ring": "Ring",
    "body": "Body Armour", "helmet": "Helmet", "gloves": "Gloves", "boots": "Boots",
    "shield": "Shield", "focus": "Focus", "quiver": "Quiver",
    "flask": "Flask", "jewel": "Jewel",
    "wand": "Weapon", "bow": "Weapon", "staff": "Weapon", "sword": "Weapon", "axe": "Weapon",
    "mace": "Weapon", "claw": "Weapon", "dagger": "Weapon", "sceptre": "Weapon", "spear": "Weapon",
    "crossbow": "Weapon", "flail": "Weapon", "traptool": "Weapon", "fishing": "Weapon",
    "incursionlimb": "Weapon",
}


def _parse_stats(chunk):
    """Достаёт броню, уклонение, энергощит и требуемый уровень из блока базы."""
    arm = ev = es = 0
    m_arm = re.search(r"armour\s*=\s*\{([^}]*)\}", chunk)
    if m_arm:
        inner = m_arm.group(1)
        for key, var in (("Armour", "arm"), ("Evasion", "ev"), ("EnergyShield", "es")):
            mm = re.search(key + r"\s*=\s*(\d+)", inner)
            if mm:
                if var == "arm":
                    arm = int(mm.group(1))
                elif var == "ev":
                    ev = int(mm.group(1))
                else:
                    es = int(mm.group(1))

    req_level = 0
    m_req = re.search(r"req\s*=\s*\{([^}]*)\}", chunk)
    if m_req:
        mm = re.search(r"level\s*=\s*(\d+)", m_req.group(1))
        if mm:
            req_level = int(mm.group(1))
    return arm, ev, es, req_level


def parse_bases(pob_dir: str) -> dict:
    """Читает Data/Bases/*.lua из папки PoB и возвращает словарь баз без конверта."""
    src = os.path.join(pob_dir, "Data", "Bases")
    if not os.path.isdir(src):
        raise FileNotFoundError(f"нет папки баз PoB: {src}")

    bases = {}
    for fname in os.listdir(src):
        if not fname.endswith(".lua"):
            continue
        slot = SLOT_MAP.get(fname[:-4].lower())
        if not slot:
            continue
        with open(os.path.join(src, fname), encoding="utf-8-sig") as f:
            text = f.read()

        for chunk in re.split(r"itemBases\[", text)[1:]:
            m = re.search(r'name\s*=\s*"([^"]+)"', chunk)
            if not m:
                continue
            name = m.group(1)
            arm, ev, es, req_level = _parse_stats(chunk)

            prev = bases.get(name)
            if not prev or (prev["armour"] + prev["es"] + prev["evasion"]) < (arm + es + ev):
                bases[name] = {"slot": slot, "armour": arm, "evasion": ev, "es": es, "reqLevel": req_level}

    return bases
