"""Добор покрытия перенесённых dev/itemcompare: fallback основного камня и chaos в оценке."""
from corepy.calc import dev as calc_dev
from corepy.calc import itemcompare

XML = (
    '<PathOfBuilding2><Skills><SkillSet><Skill>'
    '<Gem nameSpec="Other"/>'
    '</Skill></SkillSet></Skills></PathOfBuilding2>'
)

CHAOS_LOW = """Rarity: RARE
Chaos Ring Low
Prismatic Ring
--------
+10% to Chaos Resistance
"""

CHAOS_HIGH = """Rarity: RARE
Chaos Ring High
Prismatic Ring
--------
+30% to Chaos Resistance
"""

MANA_LOW = """Rarity: RARE
Mana Ring Low
Prismatic Ring
--------
+50 to maximum Mana
"""

MANA_HIGH = """Rarity: RARE
Mana Ring High
Prismatic Ring
--------
+80 to maximum Mana
"""


def test_group_gems_classified_falls_back_to_first_skill(monkeypatch):
    """Если mainSkill не найден по имени, основной камень — первый skill группы."""
    monkeypatch.setattr(calc_dev, "load_gems", lambda: {"Other": {"kind": "skill"}})
    main_idx, supports = calc_dev._group_gems_classified({"mainSkill": "Missing"}, XML, 1)
    assert main_idx == 0
    assert supports == []


def test_compare_chaos_difference_contributes_to_score():
    """Разница хаоса учитывается в оценке (ветка chaos в весах itemcompare)."""
    res = itemcompare.compare(
        CHAOS_LOW, CHAOS_HIGH,
        calc_fn=lambda *_a, **_k: {}, equip=lambda *_a, **_k: "",
    )
    assert res["ok"] is True
    chaos = [d for d in res["diff"] if d["key"] == "chaos"]
    assert chaos
    assert chaos[0]["delta"] == 20.0
    assert res["verdict"] == "b"


def test_compare_mana_difference_uses_default_weight_branch():
    """Разница маны: ключ не входит в особые группы весов — проверяется ветка по умолчанию."""
    res = itemcompare.compare(
        MANA_LOW, MANA_HIGH,
        calc_fn=lambda *_a, **_k: {}, equip=lambda *_a, **_k: "",
    )
    assert res["ok"] is True
    mana = [d for d in res["diff"] if d["key"] == "mana"]
    assert mana
    assert mana[0]["delta"] == 30.0
    assert res["verdict"] == "b"
