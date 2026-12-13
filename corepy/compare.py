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
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s)
    return s


def compare_builds(mine, ref, mine_pob=None, ref_pob=None):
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
