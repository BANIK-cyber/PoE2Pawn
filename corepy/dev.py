"""Порт Development.ps1: измерение вариантов (моды, гем, поддержки)."""
import json
import os
import xml.etree.ElementTree as ET

from . import parser as itemparser
from .pob import pob_calc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEMS_PATH = os.path.join(ROOT, "data", "gems.json")

_gems = None

CURATED_SUPPORTS = [
    "Concentrated Area", "Lightning Penetration", "Controlled Destruction",
    "Elemental Focus", "Unleash", "Chain II", "Pierce III",
]

MODS = [
    ("30% increased Critical Damage Bonus", "крит-множитель +30%",
     "#% increased Critical Damage Bonus", 25),
    ("40% increased Lightning Damage", "+40% к урону молнии",
     "#% increased Lightning Damage", 35),
]


def load_gems():
    global _gems
    if _gems is None:
        with open(GEMS_PATH, encoding="utf-8") as f:
            _gems = json.load(f)
    return _gems


def _dps(calc):
    return float(calc.get("dps", 0)) + float(calc.get("dot", 0))


def _read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def _skill_nodes(xml_text):
    root = ET.fromstring(xml_text)
    skills = [el for el in root.iter() if el.tag.split("}")[-1] == "Skill"]
    return skills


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


def _clone_with(xml_text, mutate):
    root = ET.fromstring(xml_text)
    mutate(root)
    return ET.tostring(root, encoding="unicode")


def measure(build, base, xml_path):
    """Возвращает строки вариантов; формат как у PowerShell-версии."""
    base_dps = _dps(base)
    base_ehp = float(base.get("ehp", 0))
    if base_dps <= 0:
        return []

    xml = _read(xml_path)
    rows = []

    # моды на кольцах и амулете
    for slot in ("Ring 1", "Ring 2", "Amulet"):
        it = build["slots"].get(slot)
        if not it:
            continue
        for mod, name, stat, mn in MODS:
            text = it["pobText"].rstrip() + "\n" + mod
            calc = pob_calc.calc_and_capture(_with_item(xml, text, slot))
            dps_pct = (_dps(calc) - base_dps) / base_dps * 100
            ehp_pct = ((float(calc.get("ehp", 0)) - base_ehp) / base_ehp * 100) if base_ehp > 0 else 0.0
            rows.append({
                "name": name, "slot": slot, "dps": dps_pct, "ehp": ehp_pct,
                "stat": stat, "min": mn, "kind": "mod",
                "cat": "accessory.amulet" if slot == "Amulet" else "accessory.ring",
            })
    # +1 к уровню камней молнии
    it = build["slots"].get("Amulet")
    if it:
        text = it["pobText"].rstrip() + "\n+1 to Level of all Lightning Skills"
        calc = pob_calc.calc_and_capture(_with_item(xml, text, "Amulet"))
        rows.append({
            "name": "+1 к уровню камней молнии", "slot": "Amulet",
            "dps": (_dps(calc) - base_dps) / base_dps * 100,
            "ehp": ((float(calc.get("ehp", 0)) - base_ehp) / base_ehp * 100) if base_ehp > 0 else 0.0,
            "stat": "# to Level of all Lightning Skills", "min": 1, "kind": "mod",
            "cat": "accessory.amulet",
        })

    # уровень основного гема +1
    group = int(build.get("mainSocketGroup") or 0)

    def bump_gem(root):
        skills = [el for el in root.iter() if el.tag.split("}")[-1] == "Skill"]
        if not (1 <= group <= len(skills)):
            return
        gems = [g for g in skills[group - 1] if g.tag.split("}")[-1] == "Gem"]
        if not gems:
            return
        lvl = int(gems[0].get("level") or 0)
        if lvl > 0:
            gems[0].set("level", str(lvl + 1))

    calc = pob_calc.calc_and_capture(_clone_with(xml, bump_gem))
    rows.append({
        "name": "уровень основного гема +1", "slot": None,
        "dps": (_dps(calc) - base_dps) / base_dps * 100,
        "ehp": ((float(calc.get("ehp", 0)) - base_ehp) / base_ehp * 100) if base_ehp > 0 else 0.0,
        # в PowerShell у строки гема поля min нет вовсе — значит null
        "stat": "", "min": None, "kind": "gem", "cat": None,
    })

    # замены поддержек по позициям (2 лучших кандидата)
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

            calc = pob_calc.calc_and_capture(_clone_with(xml, swap))
            runs += 1
            if _dps(calc) <= 1:
                continue
            dps_pct = (_dps(calc) - base_dps) / base_dps * 100
            if abs(dps_pct) < 0.1:
                continue
            rows.append({
                "name": f"{old_name} → {cand}", "slot": None,
                "dps": dps_pct, "ehp": 0.0, "stat": "", "min": 0,
                "kind": "support", "cat": None,
            })
        if runs >= 8:
            break

    # агрегация: одинаковый мод на разных слотах — одна строка
    agg = {}
    order = []
    for r in rows:
        label = r["name"]
        if r["kind"] != "mod" or not r["slot"]:
            key = label
            if key not in agg:
                agg[key] = {"label": label, "dps": r["dps"], "ehp": r["ehp"],
                            "stat": r["stat"], "min": r["min"], "cat": r["cat"], "kind": r["kind"]}
                order.append(key)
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
