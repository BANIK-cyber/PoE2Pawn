"""Тесты What-if: без реального PoB, calc подменяется."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from corepy.calc import whatif  # noqa: E402
from corepy.engine import pob as pobmod  # noqa: E402

XML = """<PathOfBuilding2>
  <Build className="Witch" level="84" mainSocketGroup="1"/>
  <Items activeItemSet="1">
    <Item id="1">Rarity: RARE
Test Ring
Prismatic Ring
--------
+50 to maximum Life
+30% to Fire Resistance</Item>
    <ItemSet id="1" title="Default">
      <Slot name="Ring 1" itemId="1"/>
    </ItemSet>
  </Items>
  <Skills>
    <SkillSet>
      <Skill enabled="true">
        <Gem nameSpec="Lightning Bolt" gemId="s" skillId="s" variantId="" level="18"/>
        <Gem nameSpec="Spell Cascade" gemId="a" skillId="a" variantId="" level="18"/>
      </Skill>
    </SkillSet>
  </Skills>
</PathOfBuilding2>"""

BASE_CALC = {"dps": 10000, "dot": 1000, "ehp": 5000, "life": 1400, "es": 1000,
             "fire": 80, "cold": 80, "light": 80, "chaos": 40}


def fake_calc(after=None):
    calls = {"n": 0, "xmls": []}

    def fn(xml_text):
        calls["n"] += 1
        calls["xmls"].append(xml_text)
        return BASE_CALC if calls["n"] == 1 else (after or BASE_CALC)

    return fn, calls


def test_single_mod_without_mutating_xml():
    original = XML
    fn, calls = fake_calc({"dps": 12000, "dot": 1000, "ehp": 5000, "life": 1400, "es": 1000,
                           "fire": 80, "cold": 80, "light": 80, "chaos": 40})
    res = whatif.simulate(XML, [{"kind": "mod", "slot": "Ring 1",
                                 "mod_line": "40% increased Lightning Damage"}],
                          calc_fn=fn, equip=pobmod.equip)
    assert original == XML, "исходный XML не должен меняться"
    assert calls["n"] == 2, "должно быть ровно два пересчёта: было и стало"
    assert res["applied"]
    assert res["applied"][0]["kind"] == "mod"
    # изменённый XML содержит добавленный мод
    assert "40% increased Lightning Damage" in calls["xmls"][1]
    assert res["after"]["dps"] == 13000.0
    assert res["delta"]["dps"] == 2000.0


def test_multiple_changes_mod_and_support():
    fn, calls = fake_calc({"dps": 15000, "dot": 1000, "ehp": 5100, "life": 1400, "es": 1000,
                           "fire": 80, "cold": 80, "light": 80, "chaos": 40})
    res = whatif.simulate(XML, [
        {"kind": "mod", "slot": "Ring 1", "mod_line": "25% increased Cast Speed"},
        {"kind": "support", "old_gem": "Spell Cascade", "new_gem": "Concentrated Area"},
    ], calc_fn=fn, equip=pobmod.equip)
    assert len(res["applied"]) == 2
    assert res["errors"] == []
    modified = calls["xmls"][1]
    assert "25% increased Cast Speed" in modified
    assert "Concentrated Area" in modified
    assert "Spell Cascade" not in modified
    assert XML.count("25% increased Cast Speed") == 0


def test_delta_and_pct_math():
    fn, _ = fake_calc({"dps": 12000, "dot": 1000, "ehp": 5500, "life": 1400, "es": 1000,
                       "fire": 80, "cold": 80, "light": 80, "chaos": 40})
    res = whatif.simulate(XML, [{"kind": "mod", "slot": "Ring 1",
                                 "mod_line": "40% increased Lightning Damage"}],
                          calc_fn=fn, equip=pobmod.equip)
    # было dps 11000, стало 13000
    assert res["delta"]["dps"] == 2000.0
    assert res["delta_pct"]["dps"] == pytest.approx(18.18, abs=0.02)
    assert res["delta"]["ehp"] == 500.0
    assert res["delta_pct"]["ehp"] == pytest.approx(10.0, abs=0.02)


def test_warning_when_resist_cap_breaks():
    fn, _ = fake_calc({"dps": 11000, "dot": 1000, "ehp": 5000, "life": 1400, "es": 1000,
                       "fire": 70, "cold": 80, "light": 80, "chaos": 40})
    res = whatif.simulate(XML, [{"kind": "item", "slot": "Ring 1",
                                 "item_text": "Rarity: RARE\nX\nY\n--------\n+10 to maximum Life"}],
                          calc_fn=fn, equip=pobmod.equip)
    codes = [w["code"] for w in res["warnings"]]
    assert "resist_cap" in codes
    assert any(w["metric"] == "fire" for w in res["warnings"] if w["code"] == "resist_cap")


def test_warning_when_ehp_drops():
    fn, _ = fake_calc({"dps": 11000, "dot": 1000, "ehp": 4700, "life": 1400, "es": 1000,
                       "fire": 80, "cold": 80, "light": 80, "chaos": 40})
    res = whatif.simulate(XML, [{"kind": "item", "slot": "Ring 1",
                                 "item_text": "Rarity: RARE\nX\nY\n--------\n+10 to maximum Life"}],
                          calc_fn=fn, equip=pobmod.equip)
    assert "-6.0" in res["warnings"][0]["message"] or "6.0" in res["warnings"][0]["message"]
    assert any(w["code"] == "ehp_drop" for w in res["warnings"])


def test_unknown_change_is_reported_not_raised():
    fn, _ = fake_calc()
    res = whatif.simulate(XML, [{"kind": "spell_swap"}], calc_fn=fn, equip=pobmod.equip)
    assert res["errors"], "неизвестное изменение должно попасть в errors"
    assert res["warnings"] == []


def test_simulate_without_applied_changes_calls_calc_once():
    fn, calls = fake_calc()

    def forbidden_equip(*_args, **_kwargs):
        raise AssertionError("без применённых изменений equip не вызывается")

    res = whatif.simulate(XML, [{"kind": "spell_swap"}], calc_fn=fn, equip=forbidden_equip)

    assert calls["n"] == 1, "без применённых изменений пересчёт только «было»"
    assert res["applied"] == []
    assert res["before"] == res["after"]
    assert res["delta"] == dict.fromkeys(whatif.METRICS, 0.0)
    assert res["delta_pct"] == dict.fromkeys(whatif.METRICS, 0.0)
    assert res["warnings"] == []


def test_apply_changes_reports_equip_error_and_continues():
    equip_calls = []

    def fake_equip(xml_text, item_text, slot):
        equip_calls.append((xml_text, item_text, slot))
        if len(equip_calls) == 1:
            raise RuntimeError("не удалось надеть")
        return f"{xml_text}<!-- changed -->"

    xml_text, applied, errors = whatif.apply_changes(
        XML,
        [
            {"kind": "item", "slot": "Ring 1", "item_text": "Rarity: RARE\nBroken"},
            {"kind": "mod", "slot": "Ring 1", "mod_line": "40% increased Lightning Damage"},
            {"kind": "spell_swap"},
        ],
        equip=fake_equip,
    )

    assert len(equip_calls) == 2
    assert applied == [
        {"kind": "mod", "slot": "Ring 1", "mod": "40% increased Lightning Damage"},
    ]
    assert errors == [
        {"index": 0, "error": "не удалось надеть"},
        {"index": 2, "error": "неизвестное изменение: spell_swap"},
    ]
    assert xml_text == f"{XML}<!-- changed -->"


def test_simulate_uses_only_passed_calc_fn_and_equip(monkeypatch):
    equip_calls = []
    calc_calls = []

    def forbidden_engine(*_args, **_kwargs):
        raise AssertionError("движок не должен вызываться напрямую")

    def fake_equip(xml_text, item_text, slot):
        equip_calls.append((xml_text, item_text, slot))
        return f"{xml_text}<!-- {slot} -->"

    def fake_calc(xml_text):
        calc_calls.append(xml_text)
        return dict(BASE_CALC)

    monkeypatch.setattr(pobmod, "equip", forbidden_engine)
    monkeypatch.setattr(pobmod, "calc_xml", forbidden_engine)

    res = whatif.simulate(
        XML,
        [{"kind": "mod", "slot": "Ring 1", "mod_line": "40% increased Lightning Damage"}],
        calc_fn=fake_calc,
        equip=fake_equip,
    )

    assert len(equip_calls) == 1
    assert equip_calls[0][0] == XML
    assert equip_calls[0][2] == "Ring 1"
    assert calc_calls == [XML, f"{XML}<!-- Ring 1 -->"]
    assert res["applied"]
