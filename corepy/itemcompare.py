"""Сравнение двух предметов: что даёт каждый, разница, вердикт и совет."""
from .calc import build as buildmod
from .calc import parser as itemparser
from .engine import pob as pobmod

STAT_LABELS = [
    ("life", "жизнь", 0),
    ("es", "энергощит", 0),
    ("armour", "броня", 0),
    ("evasion", "уклонение", 0),
    ("fire", "огонь", 0),
    ("cold", "холод", 0),
    ("light", "молния", 0),
    ("chaos", "хаос", 0),
    ("allEle", "все стихии", 0),
    ("str", "сила", 0),
    ("dex", "ловкость", 0),
    ("int", "интеллект", 0),
    ("spirit", "дух", 0),
    ("mana", "мана", 0),
    ("lifePct", "макс. жизнь", 0),
    ("esPct", "макс. энергощит", 0),
    ("armourPct", "броня", 0),
    ("evasionPct", "уклонение", 0),
]


def _num(item, key):
    return float((item.get("stats") or {}).get(key, 0) or 0)


def _fmt(v):
    if abs(v - round(v)) < 0.05:
        return str(int(round(v)))
    return f"{v:.1f}"


def _resolve_slot(build, item, wanted=None):
    """Кольцо/оружие в билде называются «Ring 1», «Weapon 2» — подбираем реальный слот."""
    if not build:
        return wanted
    slots = build.get("slots") or {}
    if wanted and wanted in slots:
        return wanted
    base_slot = wanted or item.get("slot")
    candidates = buildmod.slot_candidates(base_slot) or [base_slot]
    for name in candidates:
        if name not in slots:
            return name
    try:
        best = buildmod.compare_item(build, item)
        if best and best.get("slot"):
            return best["slot"]
    except Exception:  # noqa: BLE001
        pass
    return candidates[0] if candidates else base_slot


def compare(a_text, b_text, build=None, base_calc=None, xml="", slot=None):
    a = itemparser.parse_item(a_text or "")
    b = itemparser.parse_item(b_text or "")
    if not a or not b:
        return {"ok": False, "error": "не понял один из предметов"}

    diff = []
    for key, label, _ in STAT_LABELS:
        va, vb = _num(a, key), _num(b, key)
        if abs(va - vb) < 0.01:
            continue
        diff.append({
            "key": key, "label": label,
            "a": va, "b": vb, "delta": vb - va,
            "better": "b" if vb > va else "a",
        })

    pob = None
    advice = []
    if build and base_calc is not None and xml:
        target = _resolve_slot(build, a, slot or a.get("slot") or b.get("slot"))
        if target:
            try:
                calc_a = pobmod.calc_xml(pobmod.equip(xml, a.get("pobText") or a_text, target), want_groups=False)
                calc_b = pobmod.calc_xml(pobmod.equip(xml, b.get("pobText") or b_text, target), want_groups=False)
                base_dps = float(base_calc.get("dps", 0)) + float(base_calc.get("dot", 0))
                base_ehp = float(base_calc.get("ehp", 0))

                def pct(x, base):
                    return ((float(x) - base) / base * 100) if base > 0 else 0.0

                dps_a = float(calc_a.get("dps", 0)) + float(calc_a.get("dot", 0))
                dps_b = float(calc_b.get("dps", 0)) + float(calc_b.get("dot", 0))
                pob = {
                    "slot": target,
                    "dps": {"base": base_dps, "a": dps_a, "b": dps_b,
                            "aPct": pct(dps_a, base_dps), "bPct": pct(dps_b, base_dps)},
                    "ehp": {"base": base_ehp, "a": float(calc_a.get("ehp", 0)), "b": float(calc_b.get("ehp", 0)),
                            "aPct": pct(calc_a.get("ehp", 0), base_ehp), "bPct": pct(calc_b.get("ehp", 0), base_ehp)},
                }
            except Exception:  # noqa: BLE001
                pob = None

    score_a = score_b = 0.0
    for d in diff:
        weight = 1.0
        if d["key"] in ("life", "es"):
            weight = 1.0
        elif d["key"] in ("fire", "cold", "light"):
            weight = 1.6
        elif d["key"] in ("chaos",):
            weight = 0.7
        elif d["key"] in ("armour", "evasion", "armourPct", "evasionPct"):
            weight = 0.5
        if d["delta"] > 0:
            score_b += weight * min(d["delta"], 80)
        else:
            score_a += weight * min(-d["delta"], 80)

    verdict = "равно"
    if score_b > score_a + 5:
        verdict = "b"
    elif score_a > score_b + 5:
        verdict = "a"

    if pob:
        pa = pob["dps"]["aPct"] + pob["ehp"]["aPct"] * 0.6
        pb = pob["dps"]["bPct"] + pob["ehp"]["bPct"] * 0.6
        if pb > pa + 1:
            verdict = "b"
        elif pa > pb + 1:
            verdict = "a"

    if verdict == "b":
        advice.append(f"Лучше второй: {b.get('name')}.")
    elif verdict == "a":
        advice.append(f"Лучше первый: {a.get('name')}.")
    else:
        advice.append("Предметы почти равны — решай по цене и свободному слоту.")

    if pob:
        dd = pob["dps"]["bPct"] - pob["dps"]["aPct"]
        de = pob["ehp"]["bPct"] - pob["ehp"]["aPct"]
        if abs(dd) >= 0.5:
            advice.append(f"По урону разница {dd:+.1f}% в пользу {'второго' if dd > 0 else 'первого'}.")
        if abs(de) >= 0.5:
            advice.append(f"По живучести разница {de:+.1f}% в пользу {'второго' if de > 0 else 'первого'}.")
        if dd > 0.5 and de < -0.5:
            advice.append("Второй сильнее бьёт, но слабее держит удар — смотри, что важнее в бою.")
        elif dd < -0.5 and de > 0.5:
            advice.append("Второй крепче, но урон ниже — для триггерного билда урон обычно важнее.")

    res_b = (a.get("stats") or {}).get("fire", 0)
    for d in diff:
        if d["key"] in ("fire", "cold", "light") and abs(d["delta"]) >= 10:
            who = "второй" if d["delta"] > 0 else "первый"
            advice.append(f"{who.capitalize()} добавляет {_fmt(abs(d['delta']))}% к «{d['label']}».")

    return {
        "ok": True,
        "a": {"name": a.get("name"), "base": a.get("base"), "slot": a.get("slot"), "rarity": a.get("rarity"),
              "mods": a.get("mods")},
        "b": {"name": b.get("name"), "base": b.get("base"), "slot": b.get("slot"), "rarity": b.get("rarity"),
              "mods": b.get("mods")},
        "diff": diff,
        "pob": pob,
        "verdict": verdict,
        "advice": advice[:5],
    }
