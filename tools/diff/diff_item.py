"""Дифф-тест: сравнивает PowerShell-ядро (8787) и Python-ядро (8788).

Проверяет: разбор предметов, загрузку билда и вердикт по предмету.
Запуск: python tools/diff/diff_item.py
"""
import json
import sys
import urllib.request

PS_ITEM = "http://127.0.0.1:8787/api/item"
PY_ITEM = "http://127.0.0.1:8788/api/item"
PS_BUILD = "http://127.0.0.1:8787/api/build"
PY_BUILD = "http://127.0.0.1:8788/api/build"

SAMPLES = {
    "ring life+res": """Rarity: RARE
Test Ring
Prismatic Ring
--------
+50 to maximum Life
+40% to Fire Resistance
""",
    "helm es+armour": """Rarity: RARE
Test Helm
Expert Vaal Mask
--------
Armour: 120
Energy Shield: 45
--------
+60 to maximum Life
+30% to Cold Resistance
15% increased Energy Shield
""",
    "amulet allres": """Rarity: RARE
Test Amulet
Jade Amulet
--------
Item Level: 81
--------
+45 to maximum Life
+20% to all Elemental Resistances
+12 to Strength
""",
    "normal item": """Rarity: NORMAL
Vaal Cuirass
--------
Armour: 300
""",
    "not an item": "just some text",
}


def post(url, text):
    body = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=90) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}


def norm_item(res):
    if not res.get("ok"):
        return {"ok": False}
    it = res.get("item") or {}
    stats = {k: float(v) for k, v in (it.get("stats") or {}).items()}
    return {
        "ok": True,
        "rarity": it.get("rarity"),
        "name": it.get("name"),
        "base": it.get("base"),
        "slot": it.get("slot"),
        "itemLevel": it.get("itemLevel"),
        "quality": it.get("quality"),
        "mods": list(it.get("mods") or []),
        "pobBase": it.get("pobBase"),
        "stats": stats,
    }


def norm_result(res):
    r = res.get("result")
    if not r:
        return None
    def num(x):
        try:
            return round(float(x), 4)
        except (TypeError, ValueError):
            return x
    return {
        "slot": r.get("slot"),
        "hasCurrent": bool(r.get("current")),
        "dLife": num(r.get("dLife")), "dES": num(r.get("dES")),
        "dFire": num(r.get("dFire")), "dCold": num(r.get("dCold")), "dLight": num(r.get("dLight")),
        "newLife": num(r.get("newLife")), "newES": num(r.get("newES")),
        "newFire": num(r.get("newFire")), "newCold": num(r.get("newCold")), "newLight": num(r.get("newLight")),
        "wastedRes": num(r.get("wastedRes")),
        "verdict": r.get("verdict"),
        "verdictLabel": r.get("verdictLabel"),
        "poolPct": num(r.get("poolPct")),
        "reasons": list(r.get("reasons") or []),
    }


def norm_build(b):
    if not b.get("ok"):
        return {"ok": False}
    slots = sorted(b.get("slots") or [], key=lambda s: (s.get("slot") or "", s.get("name") or ""))
    return {
        "ok": True,
        "class": b.get("class"),
        "ascendancy": b.get("ascendancy"),
        "level": b.get("level"),
        "mainSkill": b.get("mainSkill"),
        "mainGemLevel": b.get("mainGemLevel"),
        "supports": b.get("supports"),
        "hasTrigger": b.get("hasTrigger"),
        "triggerSources": sorted(b.get("triggerSources") or []),
        "stats": {k: round(float(v), 4) for k, v in (b.get("stats") or {}).items()},
        "slots": slots,
    }


def diff(label, a, b):
    if a == b:
        print(f"OK   {label}")
        return 0
    print(f"FAIL {label}")
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b)):
            if a.get(key) != b.get(key):
                print(f"   {key}: PS={a.get(key)!r}  PY={b.get(key)!r}")
    else:
        print(f"   PS={a!r}  PY={b!r}")
    return 1


def main():
    failures = 0

    failures += diff("build", norm_build(get(PS_BUILD)), norm_build(get(PY_BUILD)))

    for name, text in SAMPLES.items():
        ps = post(PS_ITEM, text)
        py = post(PY_ITEM, text)
        failures += diff(f"item: {name}", norm_item(ps), norm_item(py))
        failures += diff(f"result: {name}", norm_result(ps), norm_result(py))

    print()
    print("discrepancies:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
