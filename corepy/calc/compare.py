"""Порт Compare.ps1: сравнение билда с эталоном."""
from .psfmt import ps_num

RU_SLOT = {
    "Helmet": "шлем", "Body Armour": "тело", "Gloves": "перчатки", "Boots": "ботинки",
    "Amulet": "амулет", "Belt": "пояс", "Ring 1": "кольцо 1", "Ring 2": "кольцо 2",
    "Weapon 1": "оружие",
}
SLOTS = ["Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt", "Ring 1", "Ring 2", "Weapon 1"]


def _row(t, a, b, better="=", note=""):
    return {"t": t, "a": a, "b": b, "better": better, "note": note}


def _num(v):
    if v is None:
        return "—"
    try:
        return ps_num(v)
    except (TypeError, ValueError):
        return str(v)


def _cfg_key(key):
    s = key
    for prefix in ("condition", "multiplier", "input"):
        if s.startswith(prefix):
            s = s[len(prefix):]
            break
    import re
    return re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s)


def compare_builds(mine, ref, mine_pob=None, ref_pob=None):  # noqa: C901  (перенесённое сравнение билдов: поведение не меняем)
    rows = []

    a_skill = f"{mine['mainSkill']} · {mine['mainGemLevel']} ур." if mine.get("mainSkill") else "не выбран"
    b_skill = f"{ref['mainSkill']} · {ref['mainGemLevel']} ур." if ref.get("mainSkill") else "не выбран"
    better = "="
    if mine["mainGemLevel"] < ref["mainGemLevel"]:
        better = "b"
    elif mine["mainGemLevel"] > ref["mainGemLevel"]:
        better = "a"
    rows.append(_row("Основной скилл", a_skill, b_skill, better, "уровень гема — главный множитель урона"))

    better = "="
    if mine["supportCount"] < ref["supportCount"]:
        better = "b"
    elif mine["supportCount"] > ref["supportCount"]:
        better = "a"
    rows.append(_row("Поддержек в группе", str(mine["supportCount"]), str(ref["supportCount"]),
                     better, "каждая поддержка — отдельный множитель"))

    if mine_pob:
        dps_a = float(mine_pob.get("dps", 0)) + float(mine_pob.get("dot", 0))
        dps_b = (float(ref_pob.get("dps", 0)) + float(ref_pob.get("dot", 0))) if ref_pob else None
        better = "="
        if dps_b is not None:
            if dps_a < dps_b:
                better = "b"
            elif dps_a > dps_b:
                better = "a"
        rows.append(_row("Урон (DPS)", _num(dps_a), _num(dps_b), better, "считает PoB для основного скилла"))

        hit_a = float(mine_pob.get("hitPhys", 0))
        hit_b = float(ref_pob.get("hitPhys", 0)) if ref_pob else None
        better = "="
        if hit_b is not None:
            if hit_a < hit_b:
                better = "b"
            elif hit_a > hit_b:
                better = "a"
        rows.append(_row("Слабейший удар (физ.)", _num(hit_a), _num(hit_b), better, "планка выживаемости"))

        pool_a = float(mine_pob.get("life", 0)) + float(mine_pob.get("es", 0))
        pool_b = (float(ref_pob.get("life", 0)) + float(ref_pob.get("es", 0))) if ref_pob else None
        better = "="
        if pool_b is not None:
            if pool_a < pool_b:
                better = "b"
            elif pool_a > pool_b:
                better = "a"
        rows.append(_row("Пул жизни и ES", _num(pool_a), _num(pool_b), better, ""))

        res_a = f"{float(mine_pob.get('fire', 0)):.0f}/{float(mine_pob.get('cold', 0)):.0f}/{float(mine_pob.get('light', 0)):.0f}"
        if ref_pob:
            res_b = f"{float(ref_pob.get('fire', 0)):.0f}/{float(ref_pob.get('cold', 0)):.0f}/{float(ref_pob.get('light', 0)):.0f}"
        else:
            res_b = "—"
        better = "="
        if ref_pob:
            min_a = min(float(mine_pob.get("fire", 0)), float(mine_pob.get("cold", 0)), float(mine_pob.get("light", 0)))
            min_b = min(float(ref_pob.get("fire", 0)), float(ref_pob.get("cold", 0)), float(ref_pob.get("light", 0)))
            if min_a < min_b:
                better = "b"
            elif min_a > min_b:
                better = "a"
        rows.append(_row("Резисты огонь/холод/молния", res_a, res_b, better, "кап 75%"))

        na = int(float(mine_pob.get("totalNodes", 0) or 0))
        nb = int(float(ref_pob.get("totalNodes", 0) or 0)) if ref_pob else 0
        rows.append(_row("Узлов дерева", str(na), str(nb), "=", ""))

        ca = int(float(mine_pob.get("critNodes", 0) or 0))
        cb = int(float(ref_pob.get("critNodes", 0) or 0)) if ref_pob else 0
        rows.append(_row("Из них в крит", str(ca), str(cb), "=", "меньше — лучше для DoT"))

        da = int(float(mine_pob.get("dotNodes", 0) or 0))
        db = int(float(ref_pob.get("dotNodes", 0) or 0)) if ref_pob else 0
        better = "="
        if da < db:
            better = "b"
        elif da > db:
            better = "a"
        rows.append(_row("Из них в DoT и хаос", str(da), str(db), better, ""))

    items = []
    for slot in SLOTS:
        ia = mine["slots"].get(slot)
        ib = ref["slots"].get(slot)
        na = ia["name"] if ia else "пусто"
        nb = ib["name"] if ib else "пусто"
        if na != nb:
            items.append(_row(RU_SLOT.get(slot, slot), na, nb, "=", ""))

    if not items:
        rows.append(_row("Предметы", "как у эталона", "—", "=", "различий по слотам нет"))
    else:
        rows.extend(items[:6])
        if len(items) > 6:
            rows.append(_row("…и ещё", str(len(items) - 6), "", "=", ""))

    keys = sorted(set((mine.get("config") or {}).keys()) | set((ref.get("config") or {}).keys()))
    cfg_diff = []
    for k in keys:
        va = mine["config"].get(k, "—")
        vb = ref["config"].get(k, "—")
        if str(va) != str(vb):
            cfg_diff.append(f"{_cfg_key(k)}: {va} → {vb}")
    if cfg_diff:
        rows.append(_row("Конфиг PoB", "; ".join(cfg_diff[:3]), f"различий: {len(cfg_diff)}", "=",
                         "часто именно тут разница в DPS"))

    return rows

# ---------------------------------------------------------------- Compare 3.6
# Ниже — новый слой «мой билд vs эталон» с изолированной декомпозицией.
# Существующий compare_builds() (для /api/ref) не тронут.

import copy
import xml.etree.ElementTree as ET

COMPARE_METRICS = ("dps", "ehp", "life", "es", "fire", "cold", "light", "chaos")

# факторы строго по ТЗ: оружие, кольца, амулет, тело, поддержки, дерево
SLOT_FACTORS = [
    ("weapon_1", "Weapon 1", "Weapon 1"),
    ("weapon_2", "Weapon 2", "Weapon 2"),
    ("ring_1", "Ring 1", "Ring 1"),
    ("ring_2", "Ring 2", "Ring 2"),
    ("amulet", "Amulet", "Amulet"),
    ("body_armour", "Body Armour", "Body Armour"),
]


def _root(xml_text):
    return ET.fromstring(xml_text)


def _find_child_local(root, local):
    for el in root.iter():
        if el.tag.split("}")[-1] == local:
            return el
    return None


def _active_itemset(items):
    if items is None:
        return None
    active_id = items.get("activeItemSet")
    sets = items.findall("ItemSet")
    for s in sets:
        if active_id and s.get("id") == active_id:
            return s
    return sets[0] if sets else None


def slot_item_text(xml_text, slot_name):
    """Текст предмета из слота активного набора."""
    root = _root(xml_text)
    items = _find_child_local(root, "Items")
    itemset = _active_itemset(items)
    if itemset is None:
        return None
    for sl in itemset.findall("Slot"):
        if sl.get("name") == slot_name:
            item_id = sl.get("itemId")
            if not item_id or item_id == "0":
                return None
            for it in items.findall("Item"):
                if it.get("id") == item_id:
                    return it.text or ""
    return None


def _main_group(root):
    b = _find_child_local(root, "Build")
    try:
        return int((b.get("mainSocketGroup") if b is not None else 0) or 1)
    except (TypeError, ValueError):
        return 1


def _skill_nodes(root):
    return [el for el in root.iter() if el.tag.split("}")[-1] == "Skill"]


def group_gems(xml_text, group=None):
    """Список Gem-элементов группы (deepcopy), либо пустой список."""
    root = _root(xml_text)
    nodes = _skill_nodes(root)
    if group is None:
        group = _main_group(root)
    if not (1 <= group <= len(nodes)):
        return []
    return [copy.deepcopy(g) for g in nodes[group - 1]
            if g.tag.split("}")[-1] == "Gem"]


def apply_slot(my_xml, slot_name, item_text, *, equip):
    """Подставляет предмет в слот копии XML через переданную функцию equip."""
    return equip(my_xml, item_text, slot_name)


def apply_supports(my_xml, ref_xml, group=None):
    """Копирует камни группы из эталона в копию моего XML."""
    ref_root = _root(ref_xml)
    ref_nodes = _skill_nodes(ref_root)
    ref_group = group if group is not None else _main_group(ref_root)
    if not (1 <= ref_group <= len(ref_nodes)):
        return None, "в эталоне не найдена группа скиллов"
    ref_gems = [g for g in ref_nodes[ref_group - 1]
                if g.tag.split("}")[-1] == "Gem"]
    if not ref_gems:
        return None, "в эталонной группе нет камней"

    my_root = _root(my_xml)
    my_nodes = _skill_nodes(my_root)
    my_group = _main_group(my_root) if group is None else group
    if not (1 <= my_group <= len(my_nodes)):
        return None, "в моём билде не найдена группа скиллов"
    target = my_nodes[my_group - 1]
    for g in list(target):
        if g.tag.split("}")[-1] == "Gem":
            target.remove(g)
    for g in ref_gems:
        target.append(copy.deepcopy(g))
    return ET.tostring(my_root, encoding="unicode"), None


def has_tree(xml_text):
    return _find_child_local(_root(xml_text), "Tree") is not None


def apply_tree(my_xml, ref_xml):
    """Подменяет <Tree> целиком (ноды, ascendancy, spec) на эталонный."""
    ref_root = _root(ref_xml)
    ref_tree = None
    for el in ref_root.iter():
        if el.tag.split("}")[-1] == "Tree":
            ref_tree = el
            break
    if ref_tree is None:
        return None, "в эталонном билде нет дерева пассивок"
    my_root = _root(my_xml)
    parent = None
    for p in my_root.iter():
        for ch in list(p):
            if ch.tag.split("}")[-1] == "Tree":
                parent = p
                old = ch
                break
        if parent is not None:
            break
    if parent is None:
        return None, "в моём билде нет дерева пассивок"
    idx = list(parent).index(old)
    parent.remove(old)
    parent.insert(idx, copy.deepcopy(ref_tree))
    return ET.tostring(my_root, encoding="unicode"), None


def metrics_of(calc):
    calc = calc or {}
    out = {}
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


def diff_of(my, ref):
    delta, delta_pct = {}, {}
    for key in COMPARE_METRICS:
        a = my.get(key) or 0.0
        b = ref.get(key) or 0.0
        delta[key] = round(b - a, 2)
        if a == 0:
            delta_pct[key] = None
        else:
            delta_pct[key] = round((b - a) / abs(a) * 100.0, 2)
    return delta, delta_pct


def _factor(key, label, available, reason="", calc=None):
    return {"key": key, "label": label, "available": available,
            "reason": reason, "calc": calc}


def isolated_breakdown(my_xml, ref_xml, my_baseline, calc_fn, *, equip):
    """Каждый фактор — от ИСХОДНОГО my_xml, не от предыдущего результата."""
    factors = []

    for key, label, slot in SLOT_FACTORS:
        ref_item = slot_item_text(ref_xml, slot)
        if not ref_item:
            factors.append(_factor(key, label, available=False,
                                   reason="В эталонном билде слот отсутствует"))
            continue
        try:
            candidate = apply_slot(my_xml, slot, ref_item, equip=equip)
        except Exception as e:  # noqa: BLE001
            factors.append(_factor(key, label, available=False,
                                   reason=f"Не удалось подставить: {e}"))
            continue
        factors.append(_factor(key, label, available=True, reason="",
                               calc=(candidate, slot)))

    # Support Gems
    ref_gems = group_gems(ref_xml)
    if not ref_gems:
            factors.append(_factor("supports", "Support Gems", available=False,
                                   reason="в эталоне нет камней поддержки"))
    else:
        try:
            candidate, err = apply_supports(my_xml, ref_xml)
        except Exception as e:  # noqa: BLE001
            candidate, err = None, str(e)
        if candidate:
            factors.append(_factor("supports", "Support Gems", available=True,
                                   reason="", calc=candidate))
        else:
            factors.append(_factor("supports", "Support Gems", available=False,
                                   reason=err or "Не удалось подставить"))

    # Passive Tree
    if not has_tree(ref_xml):
        factors.append(_factor("tree", "Passive Tree", available=False,
                               reason="в эталоне нет дерева"))
    else:
        try:
            candidate, err = apply_tree(my_xml, ref_xml)
        except Exception as e:  # noqa: BLE001
            candidate, err = None, str(e)
        if candidate:
            factors.append(_factor("tree", "Passive Tree", available=True,
                                   reason="", calc=candidate))
        else:
            factors.append(_factor("tree", "Passive Tree", available=False,
                                   reason=err or "Не удалось подставить"))

    result = []
    for f in factors:
        if not f["available"] or f.get("calc") is None:
            result.append({
                "key": f["key"], "label": f["label"],
                "available": False, "reason": f["reason"],
            })
            continue
        candidate = f["calc"]
        if isinstance(candidate, tuple):
            candidate = candidate[0]
        after_calc = calc_fn(candidate)
        after = metrics_of(after_calc)
        delta, delta_pct = diff_of(my_baseline, after)
        result.append({
            "key": f["key"], "label": f["label"], "available": True,
            "dps": {"before": my_baseline["dps"], "after": after["dps"],
                    "delta": delta["dps"], "delta_pct": delta_pct["dps"]},
            "ehp": {"before": my_baseline["ehp"], "after": after["ehp"],
                    "delta": delta["ehp"], "delta_pct": delta_pct["ehp"]},
        })
    return result


def compare_xml(my_xml, ref_xml, *, calc_fn, equip, my_baseline=None):
    """Сравнение билдов с изолированной декомпозицией факторов.

    `calc_fn` считает XML через PoB, `equip` подставляет предмет в слот —
    обе функции передаёт вызывающий слой.
    """
    if my_baseline is None:
        my_baseline = metrics_of(calc_fn(my_xml))
    ref_metrics = metrics_of(calc_fn(ref_xml))
    delta, delta_pct = diff_of(my_baseline, ref_metrics)

    breakdown = isolated_breakdown(my_xml, ref_xml, my_baseline, calc_fn, equip=equip)

    available = [b for b in breakdown if b.get("available")]
    available.sort(
        key=lambda b: (b.get("dps") or {}).get("delta_pct") if (b.get("dps") or {}).get("delta_pct") is not None else -1e9,
        reverse=True)

    top = None
    for b in available:
        pct = (b.get("dps") or {}).get("delta_pct")
        if pct is not None and pct > 0:
            top = {
                "key": b["key"], "label": b["label"],
                "reason": "наибольший маржинальный прирост DPS при подстановке блока эталона",
                "dps_delta_pct": pct,
            }
            break

    return {
        "ok": True,
        "my": my_baseline,
        "reference": ref_metrics,
        "delta": delta,
        "delta_pct": delta_pct,
        "isolated_breakdown": available,
        "skipped": [b for b in breakdown if not b.get("available")],
        "top_priority": top,
        "method": "isolated",
        "note": "каждый фактор считается от исходного моего XML; проценты не складываются в 100%",
    }
