"""Unit-тесты сравнения предметов (corepy.calc.itemcompare) без движка и сети."""
import pytest

from corepy.calc import itemcompare

RING = """Rarity: RARE
Test Ring
Prismatic Ring
--------
+50 to maximum Life
+40% to Fire Resistance
"""

BETTER_RING = """Rarity: RARE
Better Ring
Prismatic Ring
--------
+70 to maximum Life
+50% to Fire Resistance
"""

EXPECTED_WITHOUT_POB = {
    "ok": True,
    "a": {
        "name": "Test Ring",
        "base": "Prismatic Ring",
        "slot": "Ring",
        "rarity": "RARE",
        "mods": ["+50 to maximum Life", "+40% to Fire Resistance"],
    },
    "b": {
        "name": "Better Ring",
        "base": "Prismatic Ring",
        "slot": "Ring",
        "rarity": "RARE",
        "mods": ["+70 to maximum Life", "+50% to Fire Resistance"],
    },
    "diff": [
        {"key": "life", "label": "жизнь", "a": 50.0, "b": 70.0, "delta": 20.0, "better": "b"},
        {"key": "fire", "label": "огонь", "a": 40.0, "b": 50.0, "delta": 10.0, "better": "b"},
    ],
    "pob": None,
    "verdict": "b",
    "advice": [
        "Лучше второй: Better Ring.",
        "Второй добавляет 10% к «огонь».",
    ],
}


def test_compare_rejects_unparsed_item():
    calls = []

    def fail(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("движок не должен вызываться")

    # when
    result = itemcompare.compare("мусор", "мусор", calc_fn=fail, equip=fail)

    # then
    assert result == {"ok": False, "error": "не понял один из предметов"}
    assert calls == []


@pytest.mark.parametrize(
    ("build", "base_calc", "xml"),
    [
        pytest.param(None, {"dps": 100.0}, "<xml/>", id="without_build"),
        pytest.param({"slots": {}}, None, "<xml/>", id="without_base_calc"),
        pytest.param({"slots": {}}, {"dps": 100.0}, "", id="without_xml"),
    ],
)
def test_compare_without_pob_context_skips_calculation(build, base_calc, xml):
    calls = []

    def fail(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("движок не должен вызываться")

    # when
    result = itemcompare.compare(
        RING,
        BETTER_RING,
        build=build,
        base_calc=base_calc,
        xml=xml,
        calc_fn=fail,
        equip=fail,
    )

    # then
    assert result == EXPECTED_WITHOUT_POB
    assert calls == []


def test_compare_with_pob_uses_passed_calc_and_equip():
    equip_calls = []
    calc_inputs = []

    def equip(xml_text, item_text, slot_name):
        equip_calls.append((xml_text, item_text, slot_name))
        return xml_text + ("BETTER" if "Better Ring" in item_text else "WORSE")

    def calc_fn(xml_text):
        calc_inputs.append(xml_text)
        if xml_text.endswith("BETTER"):
            return {"dps": 130.0, "dot": 0.0, "ehp": 2400.0}
        return {"dps": 110.0, "dot": 0.0, "ehp": 2200.0}

    # when
    result = itemcompare.compare(
        RING,
        BETTER_RING,
        build={"slots": {"Ring 1": {}}},
        base_calc={"dps": 100.0, "dot": 0.0, "ehp": 2000.0},
        xml="<xml/>",
        slot="Ring 1",
        calc_fn=calc_fn,
        equip=equip,
    )

    # then
    expected = {
        **EXPECTED_WITHOUT_POB,
        "pob": {
            "slot": "Ring 1",
            "dps": {"base": 100.0, "a": 110.0, "b": 130.0, "aPct": 10.0, "bPct": 30.0},
            "ehp": {"base": 2000.0, "a": 2200.0, "b": 2400.0, "aPct": 10.0, "bPct": 20.0},
        },
        "advice": [
            "Лучше второй: Better Ring.",
            "По урону разница +20.0% в пользу второго.",
            "По живучести разница +10.0% в пользу второго.",
            "Второй добавляет 10% к «огонь».",
        ],
    }
    assert result == expected
    assert equip_calls == [
        ("<xml/>", RING, "Ring 1"),
        ("<xml/>", BETTER_RING, "Ring 1"),
    ]
    assert calc_inputs == ["<xml/>WORSE", "<xml/>BETTER"]


@pytest.mark.parametrize("failure", ["equip", "calc_fn"])
def test_compare_pob_failure_sets_pob_none(failure):
    def fail(*_args, **_kwargs):
        raise RuntimeError("движок упал")

    def ok_equip(xml_text, _item_text, _slot_name):
        return xml_text

    def ok_calc(_xml_text):
        return {"dps": 100.0, "dot": 0.0, "ehp": 2000.0}

    if failure == "equip":
        equip, calc_fn = fail, ok_calc
    else:
        equip, calc_fn = ok_equip, fail

    # when
    result = itemcompare.compare(
        RING,
        BETTER_RING,
        build={"slots": {"Ring 1": {}}},
        base_calc={"dps": 100.0, "dot": 0.0, "ehp": 2000.0},
        xml="<xml/>",
        slot="Ring 1",
        calc_fn=calc_fn,
        equip=equip,
    )

    # then
    assert result == EXPECTED_WITHOUT_POB
