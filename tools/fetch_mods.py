"""Собирает тексты модов с poe2db и проверяет, понимает ли их наш парсер.

Запуск: python tools/fetch_mods.py
Результат: data/mods.json и отчёт о непокрытых формулировках в консоль.
"""
import json
import os
import re
import sys

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from corepy.calc import parser  # noqa: E402

OUT = os.path.join(ROOT, "data", "mods.json")
UA = "PoE2Pawn/1.0 (personal build advisor)"
PAGES = [
    "Rings", "Amulets", "Belts", "Helmets_int", "Body_Armours_int",
    "Gloves_int", "Boots_int", "Foci", "Wands", "Staves", "Talismans",
    "Ruby", "Emerald", "Sapphire", "Diamond",
]

BLOCK = re.compile(r'class="(explicitMod|implicitMod|runeMod)"[^>]*>(.*?)</div>', re.S)
TAG = re.compile(r"<[^>]+>")
# диапазоны вида 40—60 и одиночные числа
RANGE = re.compile(r"\d+(?:\.\d+)?(?:\s*[—\-–]\s*\d+(?:\.\d+)?)?")


def normalize(text):
    t = TAG.sub("", text)
    t = t.replace("&#39;", "'").replace("&quot;", '"').replace("&amp;", "&")
    t = t.replace("\u2014", "-").replace("\u2013", "-")
    t = re.sub(r"\s+", " ", t).strip()
    t = RANGE.sub("#", t)
    return t


def sample(template):
    """Подставляет в шаблон правдоподобное число, чтобы проверить регексы."""
    return template.replace("#", "10")


def covered(template):
    s = sample(template)
    for _, pattern in parser.STAT_RULES:
        if re.search(pattern, s):
            return True
    return False


def main():
    offline = "--offline" in sys.argv
    all_mods = {}
    if offline and os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            all_mods = json.load(f)
        print(f"читаю готовый {OUT}")
    else:
        pass
    for page in ([] if offline else PAGES):
        url = f"https://poe2db.tw/us/{page}"
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=45)
            r.raise_for_status()
        except Exception as e:  # noqa: BLE001
            print(f"{page}: не скачалось — {e}")
            continue
        found = set()
        for _, body in BLOCK.findall(r.text):
            norm = normalize(body)
            if len(norm) < 4 or "#" not in norm:
                continue
            found.add(norm)
        all_mods[page] = sorted(found)
        print(f"{page}: {len(found)} формулировок")

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(all_mods, f, ensure_ascii=False, indent=1)

    uniq = sorted({m for mods in all_mods.values() for m in mods})
    covered_list = [m for m in uniq if covered(m)]
    missed = [m for m in uniq if not covered(m)]
    key = re.compile(r"Life|Energy Shield|Resistance|Armour|Evasion|Strength|Dexterity|"
                     r"Intelligence|Spirit|Mana|Block|Shield", re.I)
    relevant = [m for m in missed if key.search(m)]
    print()
    print(f"всего формулировок: {len(uniq)}")
    print(f"парсер понимает:    {len(covered_list)}")
    print(f"не понимает:        {len(missed)}")
    print(f"из них про жизнь/щит/резисты/атрибуты: {len(relevant)}")
    print()
    print("непокрытые важные:")
    for m in relevant[:40]:
        print("  " + m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
