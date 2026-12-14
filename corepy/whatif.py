"""What-if: примерить изменения на копии XML и сравнить «было → стало».

Исходный файл билда не трогаем: все правки идут в строке XML в памяти,
пересчёт — один вызов pob.calc_xml.
"""
import copy
import xml.etree.ElementTree as ET

from . import dev as devmod
from . import pob as pobmod

METRICS = ("dps", "ehp", "life", "es", "fire", "cold", "light", "chaos")


# ---------- изменение 1: предмет или тестовый мод в слот ----------

def find_mod_line(label=None, stat=None):
    """Находит строку мода по русской подписи или тексту стата из dev.py."""
    for mod_line, name, stat_text, _mn, _tags in devmod.MOD_POOL:
        if label and name == label:
            return mod_line
        if stat and stat_text == stat:
            return mod_line
    return None


def apply_item(xml_text, slot, item_text):
    return pobmod.pob_calc.equip(xml_text, item_text, slot)


def apply_mod(xml_text, slot, mod_line=None, label=None, stat=None):
    """Добавляет строку мода к текущему предмету слота (или к новому, если слота нет)."""
    mod = mod_line or find_mod_line(label=label, stat=stat)
    if not mod:
        raise ValueError(f"не понял мод: {label or stat or mod_line}")
    root = ET.fromstring(xml_text)
    items = root.find("Items")
    active_id = items.get("activeItemSet") if items is not None else None
    item_text = None
    if items is not None:
        sets = items.findall("ItemSet")
        active = next((s for s in sets if active_id and s.get("id") == active_id),
                      sets[0] if sets else None)
        if active is not None:
            for sl in active.findall("Slot"):
                if sl.get("name") == slot:
                    item_id = sl.get("itemId")
                    if item_id and item_id != "0":
                        for it in items.findall("Item"):
                            if it.get("id") == item_id:
                                item_text = it.text or ""
                                break
                    break
    if not item_text:
        # слота нет или он пуст — примеряем «голый» предмет с этим модом
        base = "Rarity: RARE\nTest Item\nTest Base\n--------\n"
        item_text = base
    new_text = item_text.rstrip() + "\n" + mod
    return pobmod.pob_calc.equip(xml_text, new_text, slot)


# ---------- изменение 2: замена камня поддержки ----------

def _find_support_index(xml_text, group, name):
    gems = devmod._group_gems(xml_text, group)
    for i, g in enumerate(gems):
        if (g.get("nameSpec") or "") == name:
            return i
    return None


def apply_support(xml_text, new_gem, group=None, old_gem=None, gem_pos=None):
    """Заменяет поддержку по имени (old_gem) или по позиции (gem_pos)."""
    root = ET.fromstring(xml_text)
    if group is None:
        build_el = next((el for el in root.iter() if el.tag.split("}")[-1] == "Build"), None)
        group = int((build_el.get("mainSocketGroup") if build_el is not None else 1) or 1)

    info = devmod.load_gems().get(new_gem) or {}
    if old_gem:
        idx = _find_support_index(xml_text, group, old_gem)
        if idx is None:
            raise ValueError(f"поддержка «{old_gem}» не найдена в группе {group}")
    else:
        idx = int(gem_pos)
    return devmod._swap_support(xml_text, group, idx, new_gem, info)


# ---------- сборка ----------

def apply_changes(xml_text, changes):
    """Применяет список изменений к копии XML. Возвращает (xml, applied, errors)."""
    result = xml_text
    applied = []
    errors = []
    for i, ch in enumerate(changes or []):
        kind = (ch.get("kind") or "").lower()
        try:
            if kind == "item":
                result = apply_item(result, ch["slot"], ch["item_text"])
                applied.append({"kind": kind, "slot": ch.get("slot")})
            elif kind == "mod":
                result = apply_mod(result, ch["slot"], mod_line=ch.get("mod_line"),
                                   label=ch.get("label"), stat=ch.get("stat"))
                applied.append({"kind": kind, "slot": ch.get("slot"),
                                "mod": ch.get("mod_line") or ch.get("label") or ch.get("stat")})
            elif kind == "support":
                result = apply_support(result, ch["new_gem"], group=ch.get("group_idx"),
                                       old_gem=ch.get("old_gem"), gem_pos=ch.get("gem_pos"))
                applied.append({"kind": kind, "old": ch.get("old_gem"), "new": ch.get("new_gem")})
            else:
                errors.append({"index": i, "error": f"неизвестное изменение: {kind or '?'}"})
        except Exception as e:  # noqa: BLE001
            errors.append({"index": i, "error": str(e)})
    return result, applied, errors


def metrics_of(calc):
    out = {}
    calc = calc or {}
    try:
        out["dps"] = round(float(calc.get("dps", 0)) + float(calc.get("dot", 0)), 2)
    except (TypeError, ValueError):
        out["dps"] = 0.0
    for key in ("ehp", "life", "es", "fire", "cold", "light", "chaos"):
        try:
            out[key] = round(float(calc.get(key, 0) or 0), 2)
        except (TypeError, ValueError):
            out[key] = 0.0
    return out


def diff_metrics(before, after):
    delta, delta_pct = {}, {}
    for key in METRICS:
        b = before.get(key) or 0.0
        a = after.get(key) or 0.0
        delta[key] = round(a - b, 2)
        delta_pct[key] = round(((a - b) / b * 100.0) if b else 0.0, 2)
    return delta, delta_pct


def warnings_for(before, after, delta_pct):
    warnings = []
    for key, name in (("fire", "огонь"), ("cold", "холод"), ("light", "молния")):
        if (before.get(key) or 0) >= 75 and (after.get(key) or 0) < 75:
            warnings.append({
                "code": "resist_cap",
                "message": f"после изменения {name} {after.get(key):.0f}% — кап 75% слетел",
                "metric": key,
            })
    if (delta_pct.get("ehp") or 0) <= -3:
        warnings.append({
            "code": "ehp_drop",
            "message": f"EHP упал на {abs(delta_pct['ehp']):.1f}%",
            "metric": "ehp",
        })
    if (delta_pct.get("dps") or 0) <= -5:
        warnings.append({
            "code": "dps_drop",
            "message": f"урон упал на {abs(delta_pct['dps']):.1f}%",
            "metric": "dps",
        })
    return warnings


def simulate(xml_text, changes, calc=None):
    """Считает «было → стало». calc — функция пересчёта (для тестов подменяется)."""
    calc_fn = calc or (lambda x: pobmod.calc_xml(x, want_groups=False))
    before_calc = calc_fn(xml_text)
    before = metrics_of(before_calc)

    modified, applied, errors = apply_changes(xml_text, changes)
    if not applied:
        return {
            "ok": True, "applied": [], "errors": errors,
            "before": before, "after": before,
            "delta": {k: 0.0 for k in METRICS},
            "delta_pct": {k: 0.0 for k in METRICS},
            "warnings": [],
        }

    after_calc = calc_fn(modified)
    after = metrics_of(after_calc)
    delta, delta_pct = diff_metrics(before, after)
    return {
        "ok": True,
        "applied": applied,
        "errors": errors,
        "before": before,
        "after": after,
        "delta": delta,
        "delta_pct": delta_pct,
        "warnings": warnings_for(before, after, delta_pct),
    }
