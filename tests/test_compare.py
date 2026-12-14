"""Тесты Compare 3.6: без реального PoB, calc подменяется."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from corepy.calc import compare  # noqa: E402
from corepy.engine import pob as pobmod  # noqa: E402


def make_xml(items, tree_nodes=None, supports=None):
    """Собирает минимальный PoB-подобный XML с маркерами в предметах."""
    parts = ['<PathOfBuilding2>', '  <Build className="Witch" level="84" mainSocketGroup="1"/>']
    parts.append('  <Items activeItemSet="1">')
    iid = 1
    slots = []
    for slot, marker in items.items():
        parts.append(f'    <Item id="{iid}">Rarity: RARE\n{marker}\nBase\n--------\n+10 to maximum Life</Item>')
        slots.append(f'      <Slot name="{slot}" itemId="{iid}"/>')
        iid += 1
    parts.append('    <ItemSet id="1" title="Default">')
    parts.extend(slots)
    parts.append('    </ItemSet>')
    parts.append('  </Items>')
    if tree_nodes is not None:
        parts.append(f'  <Tree activeSpec="1"><Spec nodes="{tree_nodes}"/></Tree>')
    gems = ["Lightning Bolt"] if supports is None else supports
    parts.append('  <Skills><SkillSet><Skill enabled="true">')
    for gem in gems:
        parts.append(f'    <Gem nameSpec="{gem}" gemId="g" skillId="s" variantId="" level="18"/>')
    parts.append('  </Skill></SkillSet></Skills>')
    parts.append('</PathOfBuilding2>')
    return "\n".join(parts)


def fake_calc(calls=None):
    def fn(xml_text):
        if calls is not None:
            calls.append(xml_text)
        base = 100.0
        if "REF_MARKER" in xml_text:
            base = 150.0
        if "WEAPON_REF" in xml_text:
            base *= 1.30      # +30%
        if "TREE_REF" in xml_text:
            base *= 1.20      # +20% (от исходного 100)
        if "RING_REF" in xml_text:
            base *= 1.10
        cold = 75 if "REF_MARKER" in xml_text else 54
        return {"dps": base, "dot": 0, "ehp": 100 * (1.1 if "TREE_REF" in xml_text else 1),
                "life": 3500, "es": 0, "fire": 75, "cold": cold, "light": 75, "chaos": 12}
    return fn


def test_basic_compare():
    my = make_xml({"Weapon 1": "MY_WEAPON", "Ring 1": "MY_RING"})
    ref = make_xml({"Weapon 1": "REF_MARKER"}, tree_nodes="1,2,3")
    res = compare.compare_xml(my, ref, calc_fn=fake_calc(), equip=pobmod.equip)
    assert res["my"]["dps"] == 100.0
    assert res["reference"]["dps"] == 150.0
    assert res["delta"]["dps"] == 50.0
    assert res["delta_pct"]["dps"] == 50.0
    assert res["delta"]["fire"] == 0.0
    assert res["delta_pct"]["cold"] == pytest.approx(38.89, abs=0.05)


def test_breakdown_isolated_and_sorted():
    my = make_xml({"Weapon 1": "MY_WEAPON", "Ring 1": "MY_RING"}, tree_nodes="MY_TREE")
    ref = make_xml({"Weapon 1": "WEAPON_REF", "Ring 1": "RING_REF"},
                   tree_nodes="TREE_REF")
    res = compare.compare_xml(my, ref, calc_fn=fake_calc(), equip=pobmod.equip)
    by_key = {b["key"]: b for b in res["isolated_breakdown"]}
    assert by_key["weapon_1"]["dps"]["delta_pct"] == pytest.approx(30.0)
    assert by_key["tree"]["dps"]["delta_pct"] == pytest.approx(20.0)
    assert by_key["ring_1"]["dps"]["delta_pct"] == pytest.approx(10.0)
    order = [b["key"] for b in res["isolated_breakdown"]]
    assert order.index("weapon_1") < order.index("tree") < order.index("ring_1")


def test_missing_slot_is_skipped_and_not_calculated():
    my = make_xml({"Ring 1": "MY_RING", "Ring 2": "MY_RING"})
    ref = make_xml({"Ring 1": "RING_REF"}, supports=[])  # Ring 2 отсутствует
    calls = []
    res = compare.compare_xml(my, ref, calc_fn=fake_calc(calls), equip=pobmod.equip)
    skipped = {s["key"]: s for s in res["skipped"]}
    assert "ring_2" in skipped
    assert skipped["ring_2"]["available"] is False
    assert "отсутствует" in skipped["ring_2"]["reason"]
    # на фактор ring_2 расчёт не делался: 2 базовых + 1 фактор = 3 вызова
    assert len(calls) == 3


def test_missing_tree_does_not_crash():
    my = make_xml({"Ring 1": "MY_RING"})
    ref = make_xml({"Ring 1": "RING_REF"})  # дерева нет
    res = compare.compare_xml(my, ref, calc_fn=fake_calc(), equip=pobmod.equip)
    assert res["ok"] is True
    assert any(s["key"] == "tree" for s in res["skipped"])


def test_source_xml_not_mutated():
    my = make_xml({"Weapon 1": "MY_WEAPON"})
    ref = make_xml({"Weapon 1": "WEAPON_REF"})
    my_copy, ref_copy = my, ref
    compare.compare_xml(my, ref, calc_fn=fake_calc(), equip=pobmod.equip)
    assert my == my_copy
    assert ref == ref_copy


def test_top_priority_is_biggest_dps_factor():
    my = make_xml({"Weapon 1": "MY_WEAPON", "Ring 1": "MY_RING"}, tree_nodes="MY_TREE")
    ref = make_xml({"Weapon 1": "WEAPON_REF", "Ring 1": "RING_REF"},
                   tree_nodes="TREE_REF")
    res = compare.compare_xml(my, ref, calc_fn=fake_calc(), equip=pobmod.equip)
    assert res["top_priority"]["key"] == "weapon_1"
    assert res["top_priority"]["dps_delta_pct"] == pytest.approx(30.0)


def test_no_factors_gives_null_top_priority():
    my = make_xml({})
    ref = make_xml({})
    res = compare.compare_xml(my, ref, calc_fn=fake_calc(), equip=pobmod.equip)
    assert res["top_priority"] is None


def test_apply_slot_uses_passed_equip():
    calls = []

    def equip(xml_text, item_text, slot_name):
        calls.append((xml_text, item_text, slot_name))
        return "EQUIPPED"

    # when
    result = compare.apply_slot("<PathOfBuilding2/>", "Ring 1", "ITEM", equip=equip)

    # then
    assert result == "EQUIPPED"
    assert calls == [("<PathOfBuilding2/>", "ITEM", "Ring 1")]


def test_compare_xml_uses_passed_equip_for_factors():
    my = make_xml({"Weapon 1": "MY_WEAPON", "Ring 1": "MY_RING"})
    ref = make_xml({"Weapon 1": "WEAPON_REF"})
    equip_calls = []
    calc_inputs = []

    def equip(xml_text, item_text, slot_name):
        equip_calls.append((slot_name, item_text))
        return xml_text.replace("MY_WEAPON", "WEAPON_REF")

    # when
    res = compare.compare_xml(my, ref, calc_fn=fake_calc(calc_inputs), equip=equip)

    # then: расчёт получил XML, подставленный переданным equip, а не движком
    assert [slot for slot, _item in equip_calls] == ["Weapon 1"]
    assert "WEAPON_REF" in equip_calls[0][1]
    assert any("MY_RING" in xml and "WEAPON_REF" in xml for xml in calc_inputs)
    assert res["isolated_breakdown"][0]["key"] == "weapon_1"
    assert res["isolated_breakdown"][0]["dps"]["delta_pct"] == pytest.approx(30.0)
