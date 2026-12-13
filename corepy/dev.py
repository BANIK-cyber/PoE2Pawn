"""Порт Development.ps1: измерение вариантов (моды, гем, поддержки)."""
import json
import os
import xml.etree.ElementTree as ET

from . import parser as itemparser  # noqa: F401
from .pob import pob_calc, calc_many

from . import paths

_gems = None

CURATED_SUPPORTS = [
    "Concentrated Area", "Lightning Penetration", "Controlled Destruction",
    "Elemental Focus", "Unleash", "Chain II", "Pierce III",
]

# пул модов для замера: формулировки сверены с poe2db (tools/fetch_mods.py)
MOD_POOL = [
    ("30% increased Critical Damage Bonus", "крит-множитель +30%",
     "#% increased Critical Damage Bonus", 25, {"critical"}),
    ("40% increased Lightning Damage", "+40% к урону молнии",
     "#% increased Lightning Damage", 35, {"lightning"}),
    ("35% increased Spell Damage", "+35% к урону заклинаний",
     "#% increased Spell Damage", 30, {"spell"}),
    ("30% increased Projectile Damage", "+30% к урону снарядов",
     "#% increased Projectile Damage", 25, {"projectile"}),
    ("25% increased Cast Speed", "+25% к скорости каста",
     "#% increased Cast Speed", 15, {"spell", "lightning"}),
    ("25% increased Elemental Damage", "+25% к стихийному урону",
     "#% increased Elemental Damage", 20, {"elemental", "lightning", "cold", "fire"}),
    ("20% increased Area of Effect", "+20% к области",
     "#% increased Area of Effect", 10, {"area"}),
]

# эти два меряем всегда: они чаще всего и решают
ALWAYS_MODS = 2

# порядок предпочтения, если теги совпали одинаково
MOD_PRIORITY = [
    "#% increased Spell Damage",
    "#% increased Lightning Damage",
    "#% increased Projectile Damage",
    "#% increased Cast Speed",
    "#% increased Critical Damage Bonus",
    "#% increased Elemental Damage",
    "#% increased Area of Effect",
]


def _pick_mods(build):
    """Выбирает моды под теги основного скилла."""
    gems = load_gems()
    info = gems.get(build.get("mainSkill") or "") or {}
    tags = {t.lower() for t in (info.get("tags") or [])}
    always = MOD_POOL[:ALWAYS_MODS]
    rest = MOD_POOL[ALWAYS_MODS:]
    scored = []
    for mod in rest:
        overlap = len(mod[4] & tags)
        rank = MOD_PRIORITY.index(mod[2]) if mod[2] in MOD_PRIORITY else len(MOD_PRIORITY)
        scored.append((overlap, rank, mod))
    scored.sort(key=lambda x: (-x[0], x[1]))
    picked = always + [item[2] for item in scored[:2]]
    return picked


def load_gems():
    global _gems
    if _gems is None:
        with open(paths.data_file("gems.json"), encoding="utf-8") as f:
            _gems = json.load(f)
    return _gems


def _dps(calc):
    return float(calc.get("dps", 0)) + float(calc.get("dot", 0))


def _read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def _skill_nodes(xml_text):
    root = ET.fromstring(xml_text)
    return [el for el in root.iter() if el.tag.split("}")[-1] == "Skill"]


def _group_gem_names(xml_text, group):
    skills = _skill_nodes(xml_text)
    if not (1 <= group <= len(skills)):
        return []
    return [g.get("nameSpec") for g in skills[group - 1] if g.tag.split("}")[-1] == "Gem"]


def _with_item(xml_text, item_text, slot):
    return pob_calc.equip(xml_text, item_text, slot)


def _support_candidates(build, xml_text):
    gems = load_gems()
    group = int(build.get("mainSocketGroup") or 0)
    used = set(_group_gem_names(xml_text, group))

    skill_tags = set()
    info = gems.get(build.get("mainSkill") or "")
    if info:
        skill_tags = set(info.get("tags") or [])

    interest = {"lightning", "spell", "projectile", "area", "critical", "damage", "elemental",
                "penetration", "duration"}

    out = []
    for name in CURATED_SUPPORTS:
        info = gems.get(name)
        if not info or info.get("kind") != "support":
            continue
        if name in used:
            continue
        out.append(name)

    scored = []
    for name, info in gems.items():
        if info.get("kind") != "support" or name in used:
            continue
        score = 0.0
        for tag in (info.get("tags") or []):
            if tag in skill_tags:
                score += 2
            elif tag in interest:
                score += 1
        if score > 0:
            scored.append((score, name))
    scored.sort(key=lambda x: (-x[0], x[1]))
    for _, name in scored:
        if len(out) >= 6:
            break
        if name not in out:
            out.append(name)
    return out


def support_swaps(build, xml_text):
    """Список замен поддержек с позициями: [(pos, old, new, xml)]."""
    group = int(build.get("mainSocketGroup") or 0)
    support_names = _group_gem_names(xml_text, group)[1:]
    cands = _support_candidates(build, xml_text)[:2]
    out = []
    runs = 0
    for pos, old_name in enumerate(support_names):
        for cand in cands:
            if runs >= 8:
                break
            info = load_gems().get(cand) or {}
            out.append((pos, old_name, cand, _swap_support(xml_text, group, pos, cand, info)))
            runs += 1
        if runs >= 8:
            break
    return out


def _swap_support(xml_text, group, pos, cand, info):
    def swap(root):
        skills = [el for el in root.iter() if el.tag.split("}")[-1] == "Skill"]
        if not (1 <= group <= len(skills)):
            return
        gems = [g for g in skills[group - 1] if g.tag.split("}")[-1] == "Gem"]
        if len(gems) <= pos + 1:
            return
        node = gems[pos + 1]
        node.set("nameSpec", cand)
        node.set("gemId", str(info.get("gemId") or ""))
        node.set("skillId", str(info.get("skillId") or ""))
        node.set("variantId", str(info.get("variant") or ""))

    return _clone_with(xml_text, swap)


def measure_supports(build, base, xml_text, workers: int = 4):
    """Меряет только замены поддержек — быстро, для пошагового плана."""
    base_dps = _dps(base)
    if base_dps <= 0:
        return []
    swaps = support_swaps(build, xml_text)
    if not swaps:
        return []
    calcs = calc_many([s[3] for s in swaps], workers=workers)
    rows = []
    for (pos, old, cand, _x), calc in zip(swaps, calcs):
        dps = _dps(calc)
        if dps <= 1:
            continue
        pct = (dps - base_dps) / base_dps * 100
        if abs(pct) < 0.1:
            continue
        rows.append({"pos": pos, "old": old, "new": cand, "dps": pct})
    rows.sort(key=lambda r: -r["dps"])
    return rows


def _clone_with(xml_text, mutate):
    root = ET.fromstring(xml_text)
    mutate(root)
    return ET.tostring(root, encoding="unicode")


def measure(build, base, xml_path, workers: int = 4, xml_text=None):
    """Возвращает строки вариантов; формат как у PowerShell-версии."""
    base_dps = _dps(base)
    base_ehp = float(base.get("ehp", 0))
    if base_dps <= 0:
        return []

    xml = xml_text if xml_text is not None else _read(xml_path)
    jobs = []  # (kind, meta, xml)

    # моды на кольцах и амулете
    for slot in ("Ring 1", "Ring 2", "Amulet"):
        it = build["slots"].get(slot)
        if not it:
            continue
        for mod, name, stat, mn, _tags in _pick_mods(build):
            text = it["pobText"].rstrip() + "\n" + mod
            jobs.append(("mod", {"name": name, "slot": slot, "stat": stat, "min": mn},
                         _with_item(xml, text, slot)))

    # +1 к уровню камней молнии
    it = build["slots"].get("Amulet")
    if it:
        text = it["pobText"].rstrip() + "\n+1 to Level of all Lightning Skills"
        jobs.append(("mod", {"name": "+1 к уровню камней молнии", "slot": "Amulet",
                             "stat": "# to Level of all Lightning Skills", "min": 1},
                     _with_item(xml, text, "Amulet")))

    # уровень основного гема +1
    group = int(build.get("mainSocketGroup") or 0)

    def bump_gem(root):
        skills = [el for el in root.iter() if el.tag.split("}")[-1] == "Skill"]
        if not (1 <= group <= len(skills)):
            return
        gems = [g for g in skills[group - 1] if g.tag.split("}")[-1] == "Gem"]
        if gems:
            lvl = int(gems[0].get("level") or 0)
            if lvl > 0:
                gems[0].set("level", str(lvl + 1))

    jobs.append(("gem", {"name": "уровень основного гема +1", "slot": None,
                         "stat": "", "min": None}, _clone_with(xml, bump_gem)))

    # замены поддержек по позициям (2 лучших кандидата, максимум 8 прогонов)
    support_names = _group_gem_names(xml, group)[1:]
    cands = _support_candidates(build, xml)[:2]
    runs = 0
    for pos, old_name in enumerate(support_names):
        for cand in cands:
            if runs >= 8:
                break
            info = load_gems().get(cand) or {}

            def swap(root, pos=pos, cand=cand, info=info):
                skills = [el for el in root.iter() if el.tag.split("}")[-1] == "Skill"]
                if not (1 <= group <= len(skills)):
                    return
                gems = [g for g in skills[group - 1] if g.tag.split("}")[-1] == "Gem"]
                if len(gems) <= pos + 1:
                    return
                node = gems[pos + 1]
                node.set("nameSpec", cand)
                node.set("gemId", str(info.get("gemId") or ""))
                node.set("skillId", str(info.get("skillId") or ""))
                node.set("variantId", str(info.get("variant") or ""))

            jobs.append(("support", {"name": f"{old_name} → {cand}", "slot": None,
                                     "stat": "", "min": 0}, _clone_with(xml, swap)))
            runs += 1
        if runs >= 8:
            break

    calcs = calc_many([j[2] for j in jobs], workers=workers)

    rows = []
    for (kind, meta, _), calc in zip(jobs, calcs):
        dps = _dps(calc)
        if kind == "support" and dps <= 1:
            continue
        dps_pct = (dps - base_dps) / base_dps * 100
        if kind == "support" and abs(dps_pct) < 0.1:
            continue
        ehp_pct = ((float(calc.get("ehp", 0)) - base_ehp) / base_ehp * 100) if base_ehp > 0 else 0.0
        rows.append({
            "name": meta["name"], "slot": meta["slot"], "dps": dps_pct, "ehp": ehp_pct,
            "stat": meta["stat"], "min": meta["min"], "kind": kind,
            "cat": ("accessory.amulet" if meta["slot"] == "Amulet"
                    else "accessory.ring" if meta["slot"] else None),
        })

    # агрегация: одинаковый мод на разных слотах — одна строка
    agg = {}
    order = []
    for r in rows:
        label = r["name"]
        if r["kind"] != "mod" or not r["slot"]:
            if label not in agg:
                agg[label] = {"label": label, "dps": r["dps"], "ehp": r["ehp"],
                              "stat": r["stat"], "min": r["min"], "cat": r["cat"], "kind": r["kind"]}
                order.append(label)
            continue
        ru = {"Ring 1": "кольцо 1", "Ring 2": "кольцо 2", "Amulet": "амулет"}[r["slot"]]
        if label not in agg:
            agg[label] = {"label": label, "slots": [], "dps": r["dps"], "ehp": r["ehp"],
                          "stat": r["stat"], "min": r["min"], "cat": r["cat"], "kind": r["kind"]}
            order.append(label)
        agg[label]["slots"].append(ru)

    out = []
    for key in order:
        a = agg[key]
        slots = a.get("slots") or []
        label = f"{', '.join(dict.fromkeys(slots))} · {a['label']}" if slots else a["label"]
        out.append({
            "label": label, "dps": a["dps"], "ehp": a["ehp"],
            "stat": a["stat"], "min": a["min"], "cat": a["cat"], "kind": a["kind"],
        })
    out.sort(key=lambda r: (-r["dps"], r["label"]))
    return out
