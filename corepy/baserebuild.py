"""Порт gen-bases.ps1 + gen-gems.py: пересборка баз предметов и камней из данных PoB."""
import json
import os
import re
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POB_DIR = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "PathOfBuilding-PoE2")
BASES_OUT = os.path.join(ROOT, "data", "bases.json")
GEMS_OUT = os.path.join(ROOT, "data", "gems.json")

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


def rebuild_bases(pob_dir=POB_DIR):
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
            if not name:
                continue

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

            prev = bases.get(name)
            if not prev or (prev["armour"] + prev["es"] + prev["evasion"]) < (arm + es + ev):
                bases[name] = {"slot": slot, "armour": arm, "evasion": ev, "es": es, "reqLevel": req_level}

    out = {"generatedAt": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
           "count": len(bases), "bases": bases}
    with open(BASES_OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    return len(bases)


def rebuild_gems():
    """Камни собираются из самого PoB через Lua (см. tools/gen-gems.py)."""
    import subprocess
    import sys
    script = os.path.join(ROOT, "tools", "gen-gems.py")
    if not os.path.exists(script):
        return 0
    subprocess.run([sys.executable, script], cwd=ROOT, check=True, capture_output=True)
    if os.path.exists(GEMS_OUT):
        with open(GEMS_OUT, encoding="utf-8") as f:
            return len(json.load(f))
    return 0


def rebuild_all():
    n_bases = rebuild_bases()
    n_gems = rebuild_gems()
    return {"bases": n_bases, "gems": n_gems}
