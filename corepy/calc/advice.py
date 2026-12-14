"""Порт Advice.ps1: диагностика билда и план закупки."""
from .psfmt import ps_int, ps_num, ps_plain

ARMOUR_SLOTS = ("Helmet", "Body Armour", "Gloves", "Boots")
GEN = {"Огонь": "огня", "Холод": "холода", "Молния": "молнии"}
RU0 = {"Helmet": "шлем", "Body Armour": "тело", "Gloves": "перчатки", "Boots": "ботинки",
       "Amulet": "амулет", "Belt": "пояс", "Ring 1": "кольцо 1", "Ring 2": "кольцо 2",
       "Weapon 1": "оружие"}
RU = {"Helmet": "шлем", "Body Armour": "тело", "Gloves": "перчатки", "Boots": "ботинки",
      "Amulet": "амулет", "Belt": "пояс", "Ring 1": "кольцо 1", "Ring 2": "кольцо 2"}
GEAR = ("Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt", "Ring 1", "Ring 2")
DOT_SKILLS = r"Essence Drain|Contagion|Bane|Withering|Ignite|Poison|Bleed|Bonestorm|Ravenous"


def _num(stats, key):
    return float(stats.get(key, 0))


def ele_multiplier(res):
    if res >= 75:
        return 1.0
    return (100 - res) / 25.0


def build_advice(build):  # noqa: C901  (перенесённая диагностика: поведение и формулы не меняем)
    st = build["stats"]
    life = _num(st, "Life")
    es = _num(st, "EnergyShield")
    arm = _num(st, "Armour")
    ev = _num(st, "Evasion")
    fire = _num(st, "FireResist")
    cold = _num(st, "ColdResist")
    light = _num(st, "LightningResist")
    chaos = _num(st, "ChaosResist")
    crit = _num(st, "CritChance")
    ehp = _num(st, "TotalEHP") if "TotalEHP" in st else life + es
    pool = life + es

    problems = []

    for name, val in (("Огонь", fire), ("Холод", cold), ("Молния", light)):
        if val < 75:
            mult = ele_multiplier(val)
            gain = round((mult - 1) * 100)
            problems.append({
                "sev": "high",
                "title": f"{name} {ps_int(val)}% — недокап {ps_int(75 - val)}",
                "detail": f"Сейчас урон {name.lower()} бьёт в {ps_plain(mult, 1)} раза больнее, чем при капе.",
                "fix": f"Нужно +{ps_int(75 - val)}% на кольце, амулете или поясе.",
                "gain": f"+{ps_int(gain)}% живучести против {GEN[name]}",
            })

    if chaos < 75:
        problems.append({
            "sev": "mid",
            "title": f"Хаос {ps_int(chaos)}% — ниже капа",
            "detail": "Хаос-урон пробивает энергощит сильнее, а с 20% любая хаос-пачка опасна.",
            "fix": "Хаос-резист дорогой: 1–2 мода дают +20–30%.",
            "gain": "приоритет ниже элементалок",
        })

    slot_names = ["Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt", "Ring 1", "Ring 2", "Weapon 1"]
    for sn in slot_names:
        if sn not in build["slots"]:
            gain = "+20–25% к пулу" if sn == "Body Armour" else "+5–10% к пулу"
            problems.append({
                "sev": "high" if sn == "Body Armour" else "mid",
                "title": f"Пустой слот: {RU0[sn]}",
                "detail": "Любой приличный предмет сюда — самый дешёвый прирост.",
                "fix": "Доспех с жизнью или ES + резистами." if sn == "Body Armour" else "Предмет с жизнью и резистами.",
                "gain": gain,
            })

    main_skill = build.get("mainSkill")
    if main_skill and crit > 20 and __import__("re").search(DOT_SKILLS, main_skill):
        problems.append({
            "sev": "mid",
            "title": f"Крит {ps_int(crit)}% при DoT-скилле ({main_skill})",
            "detail": "Урон по времени не критует: крит-шанс и крит-множитель на него не работают.",
            "fix": "Точки и моды в крит можно переложить в DoT-множитель и хаос-урон.",
            "gain": "урон не растёт от крита",
        })

    if arm == 0 and ev == 0 and es > 0:
        problems.append({
            "sev": "low",
            "title": "Нет ни брони, ни уклонения",
            "detail": "Только энергощит: физический удар проходит почти целиком.",
            "fix": "Не обязательно: ES-билды живут на щите и реген.",
            "gain": "зависит от стиля игры",
        })

    rows = []
    for k in sorted(build["slots"].keys()):
        if k not in GEAR:
            continue
        it = build["slots"][k]
        issues = []
        ist = it["stats"]
        if ist["life"] == 0 and it["slot"] not in ARMOUR_SLOTS:
            issues.append("нет жизни")
        elif 0 < ist["life"] < 60:
            issues.append(f"мало жизни ({ps_int(ist['life'])})")
        res_sum = ist["fire"] + ist["cold"] + ist["light"]
        if res_sum == 0:
            issues.append("нет резистов")
        elif res_sum < 40:
            issues.append("слабые резисты")
        if it["slot"] in ARMOUR_SLOTS and ist["es"] == 0 and ist["armour"] == 0 and ist["evasion"] == 0:
            issues.append("нет защиты")
        base_info = it.get("baseInfo")
        if base_info and it.get("itemLevel", 0) > 0 and base_info.get("reqLevel", 0) > 0 and base_info["reqLevel"] < 50:
            issues.append("низкая база")
        if not issues:
            issues.append("в порядке")
        rows.append({
            "slot": k, "display": RU.get(k), "name": it["name"], "base": it["base"],
            "issues": issues,
        })

    rows.sort(key=lambda r: (1 if "в порядке" in r["issues"] else 0, -len(r["issues"]), r["slot"]))

    high = sum(1 for p in problems if p["sev"] == "high")
    verdict = "high" if high > 0 else ("mid" if problems else "ok")

    return {
        "life": life, "es": es, "pool": pool, "ehp": ehp,
        "fire": fire, "cold": cold, "light": light, "chaos": chaos,
        "crit": crit, "armour": arm, "evasion": ev,
        "problems": problems,
        "rows": rows,
        "mainSkill": main_skill,
        "verdict": verdict,
    }


CAT_BY_SLOT = {
    "Helmet": "armour.helmet", "Body Armour": "armour.chest", "Gloves": "armour.gloves",
    "Boots": "armour.boots", "Amulet": "accessory.amulet", "Belt": "accessory.belt",
    "Ring 1": "accessory.ring", "Ring 2": "accessory.ring",
}
RU_NAMES = {"Ring 1": "кольцо 1", "Ring 2": "кольцо 2", "Amulet": "амулет", "Belt": "пояс",
            "Helmet": "шлем", "Gloves": "перчатки", "Boots": "ботинки"}
CAT_MAP = {"Ring 1": "accessory.ring", "Ring 2": "accessory.ring",
           "Amulet": "accessory.amulet", "Belt": "accessory.belt"}


def purchase_plan(advice, build):  # noqa: C901  (перенесённый план закупки: поведение и формулы не меняем)
    plan = []
    fire = float(advice["fire"])
    cold = float(advice["cold"])
    light = float(advice["light"])
    gap_fire = max(0.0, 75 - fire)
    gap_cold = max(0.0, 75 - cold)
    gap_light = max(0.0, 75 - light)

    needed = []
    if gap_fire > 0: needed.append(f"огонь {ps_int(gap_fire)}%")
    if gap_light > 0: needed.append(f"молния {ps_int(gap_light)}%")
    if gap_cold > 0: needed.append(f"холод {ps_int(gap_cold)}%")
    need_text = ", ".join(needed) if needed else "резисты в порядке"

    if "Body Armour" not in build["slots"]:
        stats = [{"text": "# to maximum Life", "min": 80}]
        if gap_fire > 0:
            stats.append({"text": "#% to Fire Resistance", "min": min(35, ps_int(gap_fire))})
        if gap_light > 0:
            stats.append({"text": "#% to Lightning Resistance", "min": min(35, ps_int(gap_light))})
        plan.append({"n": 1, "slot": "тело", "target": "доспех с жизнью или ES",
                     "why": "слот пустой", "effect": "+20–25% пула", "weight": 25,
                     "cat": "armour.chest", "stats": stats})

    used = ["Body Armour"]
    sim_fire, sim_light, sim_cold = fire, light, cold
    i = len(plan)
    added_res = 0
    for rs in ("Ring 1", "Ring 2", "Amulet", "Belt"):
        if added_res >= 3:
            break
        it = build["slots"].get(rs)
        cur_res = (it["stats"]["fire"] + it["stats"]["cold"] + it["stats"]["light"]) if it else 0
        if cur_res >= 70:
            continue
        i += 1

        gains = []
        weight = 0.0
        for key, nm in (("fire", "огня"), ("light", "молнии"), ("cold", "холода")):
            cur = {"fire": sim_fire, "light": sim_light, "cold": sim_cold}[key]
            if cur < 75:
                after = min(75.0, cur + 35)
                if after > cur:
                    gain = (((100 - cur) / (100 - after)) - 1) * 100
                    weight += gain
                    gains.append({"g": gain, "n": nm})
                    if key == "fire": sim_fire = after
                    elif key == "light": sim_light = after
                    else: sim_cold = after

        eff_text = "жизнь и запас"
        if gains:
            top = sorted(gains, key=lambda x: -x["g"])[:2]
            eff_text = " · ".join(f"+{ps_num(g['g'])}% {g['n']}" for g in top)
            if len(gains) > 2:
                eff_text += " · …"

        stats = [{"text": "# to maximum Life", "min": 55}]
        if gap_fire > 0:
            stats.append({"text": "#% to Fire Resistance", "min": min(35, ps_int(gap_fire))})
        if gap_light > 0:
            stats.append({"text": "#% to Lightning Resistance", "min": min(35, ps_int(gap_light))})

        plan.append({
            "n": i, "slot": RU_NAMES[rs],
            "target": f"нужно: {need_text} и жизнь",
            "why": f"сейчас на нём резистов: {ps_int(cur_res)}%" if it else "слот пустой",
            "effect": eff_text, "weight": weight,
            "cat": CAT_MAP[rs], "stats": stats,
        })
        used.append(rs)
        added_res += 1

    for r in advice["rows"]:
        if r["slot"] in used:
            continue
        if "нет жизни" in r["issues"]:
            i += 1
            plan.append({
                "n": i, "slot": r["display"], "target": "то же, но с жизнью (+80…120)",
                "why": "нет ни одного мода на жизнь", "effect": "+4–6% пула", "weight": 4,
                "cat": CAT_BY_SLOT.get(r["slot"]), "stats": [{"text": "# to maximum Life", "min": 80}],
            })
            used.append(r["slot"])

    if not plan:
        plan.append({"n": 1, "slot": "—", "target": "ничего не менять", "why": "билд в порядке",
                     "effect": "всё на месте", "weight": 0, "cat": None, "stats": []})

    plan.sort(key=lambda p: -(p["weight"] or 0))
    for idx, p in enumerate(plan, start=1):
        p["n"] = idx
    return plan
