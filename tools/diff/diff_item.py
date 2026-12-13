"""Дифф-тест: сравнивает разбор предметов в PowerShell-ядре и в Python-ядре.

Запуск: python tools/diff/diff_item.py
Нужны оба сервера: PS на 8787, Python на 8788.
"""
import json
import sys
import urllib.request

PS = "http://127.0.0.1:8787/api/item"
PY = "http://127.0.0.1:8788/api/item"

SAMPLES = {
    "кольцо с жизнью и резистом": """Rarity: RARE
Test Ring
Prismatic Ring
--------
+50 to maximum Life
+40% to Fire Resistance
""",
    "шлем с ES и бронёй": """Rarity: RARE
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
    "амулет all res": """Rarity: RARE
Test Amulet
Jade Amulet
--------
Item Level: 81
--------
+45 to maximum Life
+20% to all Elemental Resistances
+12 to Strength
""",
    "нормальный предмет": """Rarity: NORMAL
Vaal Cuirass
--------
Armour: 300
""",
    "не предмет": "просто текст без предмета",
}


def call(url: str, text: str):
    body = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}


def normalize(res):
    if not res.get("ok"):
        return {"ok": False}
    it = res.get("item") or {}
    stats = it.get("stats") or {}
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
        "stats": {k: float(v) for k, v in stats.items()},
    }


def main():
    failures = 0
    for name, text in SAMPLES.items():
        a = normalize(call(PS, text))
        b = normalize(call(PY, text))
        if a == b:
            print(f"OK   {name}")
            continue
        failures += 1
        print(f"FAIL {name}")
        if a.get("ok") != b.get("ok"):
            print(f"   ok: PS={a.get('ok')} PY={b.get('ok')}")
            continue
        for key in sorted(set(a) | set(b)):
            if key == "stats":
                continue
            if a.get(key) != b.get(key):
                print(f"   {key}: PS={a.get(key)!r}  PY={b.get(key)!r}")
        sa, sb = a.get("stats") or {}, b.get("stats") or {}
        for key in sorted(set(sa) | set(sb)):
            if sa.get(key) != sb.get(key):
                print(f"   stats.{key}: PS={sa.get(key)}  PY={sb.get(key)}")
    print()
    print("расхождений:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
