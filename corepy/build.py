"""Порт Core.ps1: загрузка билда PoB и сравнение предмета с надетым."""
import os
import re
import xml.etree.ElementTree as ET

from . import parser


def _strip_ns(tag: str) -> str:
    return tag.split("}")[-1]


def _local_name(el):
    return _strip_ns(el.tag)


def _findall(root, path):
    """Ищет узлы по пути без учёта namespace."""
    parts = path.split("/")
    nodes = [root]
    for part in parts:
        nxt = []
        for n in nodes:
            for ch in list(n):
                if _local_name(ch) == part:
                    nxt.append(ch)
        nodes = nxt
        if not nodes:
            return []
    return nodes


def _iter_all(root, name):
    out = []
    for el in root.iter():
        if _local_name(el) == name:
            out.append(el)
    return out


SLOT_CANDIDATES = {
    "Helmet": ["Helmet"], "Body Armour": ["Body Armour"], "Gloves": ["Gloves"], "Boots": ["Boots"],
    "Amulet": ["Amulet"], "Belt": ["Belt"], "Ring": ["Ring 1", "Ring 2"],
    "Weapon": ["Weapon 1", "Weapon 2"], "Shield": ["Weapon 2", "Weapon 1"],
    "Focus": ["Weapon 2", "Weapon 1"], "Quiver": ["Weapon 2", "Weapon 1"],
    "Flask": ["Flask 1", "Flask 2"], "Jewel": [],
}


def load_build(xml_path: str, db=None):
    db = db or parser.load_db()
    tree = ET.parse(xml_path)
    root = tree.getroot()

    build_el = None
    for el in root.iter():
        if _local_name(el) == "Build":
            build_el = el
            break
    if build_el is None:
        raise ValueError("в XML нет узла Build")

    stats = {}
    for ps in _iter_all(root, "PlayerStat"):
        key = ps.get("stat")
        if key and key not in stats:
            try:
                stats[key] = float(ps.get("value"))
            except (TypeError, ValueError):
                pass

    item_texts = {}
    for it in _iter_all(root, "Item"):
        iid = it.get("id")
        if iid:
            item_texts[iid] = "".join(it.itertext())

    slots = {}
    for s in _iter_all(root, "Slot"):
        iid = s.get("itemId")
        name = s.get("name")
        if iid and iid != "0" and iid in item_texts and name:
            parsed = parser.parse_item(item_texts[iid], db)
            if parsed:
                parsed["pobSlot"] = name
                slots[name] = parsed

    config = {}
    for inp in _iter_all(root, "Input"):
        nm = inp.get("name")
        if not nm:
            continue
        val = inp.get("number")
        if val is None:
            val = inp.get("boolean")
        if val is not None:
            config[nm] = val

    trigger_sources = []
    for it in _iter_all(root, "Item"):
        text = "".join(it.itertext())
        if re.search(r"Trigger [^\r\n]* on (Critical Hit|Hit|Kill|Block)", text):
            lines = [l.strip() for l in re.split(r"\r?\n", text) if l and l.strip()]
            trigger_sources.append(lines[1] if len(lines) > 1 else "предмет")

    cast_on_crit = False
    for gem in _iter_all(root, "Gem"):
        if re.match(r"^Cast on Critical|Blasphemy|Cast when", gem.get("nameSpec") or ""):
            cast_on_crit = True

    main_group = int(build_el.get("mainSocketGroup") or 0)
    skill_nodes = [el for el in root.iter() if _local_name(el) == "Skill"]
    skill_group_count = sum(
        1 for sn in skill_nodes
        if sn.get("enabled") == "true" and any(_local_name(g) == "Gem" for g in list(sn))
    )

    main_skill = None
    main_gem_level = 0
    support_count = 0
    if 1 <= main_group <= len(skill_nodes):
        gems = [g for g in list(skill_nodes[main_group - 1]) if _local_name(g) == "Gem"]
        if gems:
            g = gems[0]
            main_skill = g.get("nameSpec")
            try:
                main_gem_level = int(g.get("level") or 0)
            except ValueError:
                main_gem_level = 0
            support_count = max(0, len(gems) - 1)

    seen = set()
    uniq_triggers = []
    for t in trigger_sources:
        if t not in seen:
            seen.add(t)
            uniq_triggers.append(t)

    return {
        "class": build_el.get("className"),
        "ascendancy": build_el.get("ascendClassName"),
        "level": int(build_el.get("level") or 0),
        "stats": stats,
        "slots": slots,
        "config": config,
        "triggerSources": uniq_triggers,
        "hasTrigger": bool(uniq_triggers) or cast_on_crit,
        "mainSkill": main_skill,
        "mainGemLevel": main_gem_level,
        "supportCount": support_count,
        "skillGroupCount": skill_group_count,
        "mainSocketGroup": main_group,
        "path": xml_path,
    }


def slot_candidates(slot):
    return SLOT_CANDIDATES.get(slot, [slot])


def _stat(stats, key):
    return float(stats.get(key, 0))


def _ps_int(x):
    """PowerShell [int] округляет к ближайшему (banker rounding), а не отбрасывает."""
    return int(round(float(x)))


def compare_item(build, candidate):
    st = build["stats"]
    life = _stat(st, "Life")
    es = _stat(st, "EnergyShield")
    fire = _stat(st, "FireResist")
    cold = _stat(st, "ColdResist")
    light = _stat(st, "LightningResist")
    chaos = _stat(st, "ChaosResist")

    # тот же порядок, что в PowerShell-ядре: по имени слота
    ordered_slots = [build["slots"][k] for k in sorted(build["slots"].keys())]
    es_sum = sum(float(p["stats"]["es"]) for p in ordered_slots)
    arm_sum = sum(float(p["stats"]["armour"]) for p in ordered_slots)
    k_es = (es / es_sum) if es_sum > 0 else 1.0
    arm_total = _stat(st, "Armour")
    k_arm = (arm_total / arm_sum) if arm_sum > 0 else 1.0

    cands = slot_candidates(candidate["slot"]) or [""]
    best = None
    for slot_name in cands:
        cur = build["slots"].get(slot_name) if slot_name else None
        cur_life = float(cur["stats"]["life"]) if cur else 0.0
        cur_es = float(cur["stats"]["es"]) if cur else 0.0
        cur_fire = float(cur["stats"]["fire"]) if cur else 0.0
        cur_cold = float(cur["stats"]["cold"]) if cur else 0.0
        cur_light = float(cur["stats"]["light"]) if cur else 0.0
        cur_chaos = float(cur["stats"]["chaos"]) if cur else 0.0

        d_life = float(candidate["stats"]["life"]) - cur_life
        # «#% increased maximum Life» — прибавка считается от текущего пула
        life_pct = float(candidate["stats"].get("lifePct", 0) or 0)
        if life_pct:
            d_life += life * (life_pct / 100.0)
        # «#% increased maximum Strength» — в PoE2 1 сила даёт +2 жизни
        str_pct = float(candidate["stats"].get("strPct", 0) or 0)
        str_now = _stat(st, "Str")
        if str_pct and str_now:
            d_life += 2.0 * str_now * (str_pct / 100.0)
        d_es = (float(candidate["stats"]["es"]) - cur_es) * k_es
        # «#% increased maximum Energy Shield» — процент от текущего щита
        es_pct = float(candidate["stats"].get("esPct", 0) or 0)
        if es_pct:
            d_es += es * (es_pct / 100.0)
        d_fire = float(candidate["stats"]["fire"]) - cur_fire
        d_cold = float(candidate["stats"]["cold"]) - cur_cold
        d_light = float(candidate["stats"]["light"]) - cur_light
        d_chaos = float(candidate["stats"]["chaos"]) - cur_chaos

        new_life = life + d_life
        new_es = es + d_es
        raw_fire = fire + d_fire
        raw_cold = cold + d_cold
        raw_light = light + d_light
        new_chaos = chaos + d_chaos
        new_fire = min(75.0, raw_fire)
        new_cold = min(75.0, raw_cold)
        new_light = min(75.0, raw_light)
        wasted = (raw_fire - new_fire) + (raw_cold - new_cold) + (raw_light - new_light)

        score = (new_life + new_es) - (life + es)
        for before, now in ((fire, new_fire), (cold, new_cold), (light, new_light)):
            was_ok = before >= 75
            now_ok = now >= 75
            if was_ok and not now_ok:
                score -= 300
            if not was_ok and now_ok:
                score += 200

        res = {
            "slot": slot_name,
            "current": cur,
            "dLife": d_life, "dES": d_es,
            "dFire": d_fire, "dCold": d_cold, "dLight": d_light, "dChaos": d_chaos,
            "newLife": new_life, "newES": new_es,
            "newFire": new_fire, "newCold": new_cold, "newLight": new_light, "newChaos": new_chaos,
            "wastedRes": wasted,
            "score": score,
        }
        if best is None or res["score"] > best["score"]:
            best = res

    if best is None:
        return None

    old_pool = life + es
    new_pool = best["newLife"] + best["newES"]
    pool_pct = ((new_pool - old_pool) / old_pool * 100) if old_pool > 0 else 0.0

    gaps = [
        {"n": "огонь", "gap": max(0.0, 75 - fire), "have": fire, "item": float(candidate["stats"]["fire"])},
        {"n": "холод", "gap": max(0.0, 75 - cold), "have": cold, "item": float(candidate["stats"]["cold"])},
        {"n": "молния", "gap": max(0.0, 75 - light), "have": light, "item": float(candidate["stats"]["light"])},
    ]
    gap_total = 0.0
    covered_total = 0.0
    reasons = []
    for gp in gaps:
        if gp["gap"] <= 0:
            continue
        gap_total += gp["gap"]
        covered = min(gp["gap"], gp["item"])
        if covered <= 0:
            continue
        covered_total += covered
        left = _ps_int(gp["gap"] - covered)
        if left <= 0:
            reasons.append(f"закрывает кап {gp['n']} полностью")
        else:
            reasons.append(f"добирает {gp['n']} +{_ps_int(covered)}, до капа останется {left}")

    covered_ratio = (covered_total / gap_total) if gap_total > 0 else 0.0

    diff_pool = _ps_int(new_pool - old_pool)
    if pool_pct >= 0:
        reasons.append(f"пул +{diff_pool} ({round(pool_pct, 1)}%)")
    else:
        reasons.append(f"пул {diff_pool} ({round(pool_pct, 1)}%)")

    if not best["current"]:
        reasons.append("слот пустой — предмет его закроет")
    if best["wastedRes"] > 0:
        reasons.append(f"{_ps_int(best['wastedRes'])}% резистов уйдёт в излишек")

    score = (covered_ratio * 3) + (pool_pct / 5)
    if (not best["current"]) and pool_pct > 0:
        score += 1.5

    verdict = "maybe"
    if score >= 1.8:
        verdict = "yes"
    elif score <= 0.3:
        verdict = "no"
    if pool_pct <= -5 and covered_ratio == 0:
        verdict = "no"

    label = {"yes": "НУЖЕН", "no": "НЕ НУЖЕН"}.get(verdict, "СОМНИТЕЛЬНО")

    best["verdict"] = verdict
    best["verdictLabel"] = label
    best["poolPct"] = pool_pct
    best["reasons"] = reasons
    best["coveredRatio"] = covered_ratio
    return best
