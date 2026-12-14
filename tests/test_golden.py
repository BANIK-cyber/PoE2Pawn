"""Golden-снимки текущих расчётов и преобразований PoE2Pawn.

Тесты характеристические: эталоны сняты с текущего кода на замороженных входах
из ``tests/fixtures/golden/``. Сравнивается целый результат, а не отдельные поля,
поэтому переписывание модулей не должно менять поведение незаметно.
"""
import copy
import json
from pathlib import Path

import pytest

from corepy import doctor, economy
from corepy.calc import advice, combat, compare, parser, psfmt, whatif
from corepy.calc import build as buildmod
from corepy.engine import pob as pobmod

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "golden"
SNAPSHOTS = GOLDEN / "snapshots"


def load_json(name):
    return json.loads((GOLDEN / name).read_text(encoding="utf-8"))


def load_text(name):
    return (GOLDEN / name).read_text(encoding="utf-8")


def load_db():
    return load_json("bases.json")["bases"]


def check_snapshot(actual, filename, key):
    """Сверяет результат с JSON-снимком целиком."""
    path = SNAPSHOTS / filename
    data = json.loads(path.read_text(encoding="utf-8"))
    assert actual == data[key]


# ---------------------------------------------------------------- parser

PARSER_INPUTS = load_json("parser_inputs.json")
BASES = load_db()


@pytest.mark.parametrize("case", sorted(PARSER_INPUTS["parse_item"]))
def test_parse_item(case):
    # when
    actual = parser.parse_item(PARSER_INPUTS["parse_item"][case], BASES)
    # then
    check_snapshot(actual, "parser.json", f"parse_item.{case}")


@pytest.mark.parametrize("case", sorted(PARSER_INPUTS["is_item_text"]))
def test_is_item_text(case):
    actual = parser.is_item_text(PARSER_INPUTS["is_item_text"][case])
    check_snapshot(actual, "parser.json", f"is_item_text.{case}")


@pytest.mark.parametrize("case", sorted(PARSER_INPUTS["is_russian_item"]))
def test_is_russian_item(case):
    actual = parser.is_russian_item(PARSER_INPUTS["is_russian_item"][case])
    check_snapshot(actual, "parser.json", f"is_russian_item.{case}")


@pytest.mark.parametrize("case", sorted(PARSER_INPUTS["guess_slot"]))
def test_guess_slot(case):
    args = PARSER_INPUTS["guess_slot"][case]
    actual = parser.guess_slot(args["base_name"], args["text"])
    check_snapshot(actual, "parser.json", f"guess_slot.{case}")


@pytest.mark.parametrize("case", sorted(PARSER_INPUTS["base_info"]))
def test_base_info(case):
    actual = parser.base_info(PARSER_INPUTS["base_info"][case], BASES)
    check_snapshot(actual, "parser.json", f"base_info.{case}")


@pytest.mark.parametrize("case", sorted(PARSER_INPUTS["find_base_name"]))
def test_find_base_name(case):
    actual = parser.find_base_name(PARSER_INPUTS["find_base_name"][case], BASES)
    check_snapshot(actual, "parser.json", f"find_base_name.{case}")


# ---------------------------------------------------------------- build

def build_from_xml(name):
    return buildmod.load_build(str(GOLDEN / name), BASES)


@pytest.mark.parametrize(
    ("case", "xml_name"),
    [
        ("minimal", "build_min.xml"),
        ("maximal", "build.xml"),
    ],
)
def test_load_build(case, xml_name):
    path = str(GOLDEN / xml_name)
    # when
    actual = buildmod.load_build(path, BASES)
    # then: путь зависит от каталога запуска, поэтому в снимке он маскируется
    assert actual["path"] == path
    check_snapshot({**actual, "path": "<build-path>"}, "build.json", f"load_build.{case}")


BUILD_INPUTS = load_json("build_inputs.json")


@pytest.mark.parametrize("case", sorted(BUILD_INPUTS["compare_item_cases"]))
def test_compare_item(case):
    data = BUILD_INPUTS["compare_item_cases"][case]
    build = build_from_xml(data["build"])
    candidate = parser.parse_item(BUILD_INPUTS["compare_item"][data["candidate"]]["item_text"], BASES)
    # when
    actual = buildmod.compare_item(build, candidate)
    # then
    check_snapshot(actual, "build.json", f"compare_item.{case}")


# ---------------------------------------------------------------- advice

ADVICE_INPUTS = load_json("advice_inputs.json")


def advice_build(source):
    if source == "rich":
        return copy.deepcopy(ADVICE_INPUTS["plan_ok_build"])
    return build_from_xml(source)


@pytest.mark.parametrize(
    ("case", "source"),
    [
        ("minimal", "build_min.xml"),
        ("typical", "build.xml"),
        ("maximal", "rich"),
    ],
)
def test_build_advice(case, source):
    actual = advice.build_advice(advice_build(source))
    check_snapshot(actual, "advice.json", f"build_advice.{case}")


@pytest.mark.parametrize(
    ("case", "source"),
    [
        ("minimal", "build_min.xml"),
        ("typical", "build.xml"),
        ("maximal", "rich"),
    ],
)
def test_purchase_plan(case, source):
    build = advice_build(source)
    advice_data = advice.build_advice(build)
    # when
    actual = advice.purchase_plan(advice_data, build)
    # then
    check_snapshot(actual, "advice.json", f"purchase_plan.{case}")


# ---------------------------------------------------------------- psfmt

@pytest.mark.parametrize(
    ("case", "value"),
    [
        ("zero", 0),
        ("half_even_down", 2.5),
        ("half_even_up", 3.5),
        ("negative_half_even", -2.5),
        ("negative_round", -214.94),
        ("numeric_string", "12.6"),
    ],
)
def test_ps_int(case, value):
    check_snapshot(psfmt.ps_int(value), "psfmt.json", f"ps_int.{case}")


@pytest.mark.parametrize(
    ("case", "value", "decimals"),
    [
        ("zero", 0, 0),
        ("thousands", 3339, 0),
        ("one_decimal", 1.25, 1),
        ("two_decimals", 1.25, 2),
        ("three_decimals", 1.25, 3),
        ("large_grouped", 1234.567, 2),
        ("negative", -1234.5, 0),
    ],
)
def test_ps_num(case, value, decimals):
    check_snapshot(psfmt.ps_num(value, decimals), "psfmt.json", f"ps_num.{case}")


@pytest.mark.parametrize(
    ("case", "value", "decimals"),
    [
        ("zero", 0, 0),
        ("thousands", 3339, 0),
        ("one_decimal", 1.25, 1),
        ("two_decimals", 1.25, 2),
        ("negative", -1234.5, 0),
    ],
)
def test_ps_plain(case, value, decimals):
    check_snapshot(psfmt.ps_plain(value, decimals), "psfmt.json", f"ps_plain.{case}")


# ---------------------------------------------------------------- combat

COMBAT_INPUTS = load_json("combat_inputs.json")


def combat_build(source):
    if source is None:
        return {}
    if source == "trigger_build":
        return copy.deepcopy(COMBAT_INPUTS["trigger_build"])
    return build_from_xml(source)


@pytest.mark.parametrize(
    ("case", "build_source", "pob_key", "after_key", "cfg_key"),
    [
        ("minimal", None, None, None, None),
        ("typical", "build.xml", "pob", None, None),
        ("with_after", "build.xml", "pob", "after", None),
        ("trigger", "trigger_build", "trigger_pob", None, "trigger_cfg"),
    ],
)
def test_build_analysis(case, build_source, pob_key, after_key, cfg_key):
    build = combat_build(build_source)
    pob = None if pob_key is None else copy.deepcopy(COMBAT_INPUTS[pob_key])
    after = None if after_key is None else copy.deepcopy(COMBAT_INPUTS[after_key])
    cfg = None if cfg_key is None else copy.deepcopy(COMBAT_INPUTS[cfg_key])
    # when
    actual = combat.build_analysis(build, pob, after=after, cfg=cfg)
    # then
    check_snapshot(actual, "combat.json", f"build_analysis.{case}")


# ---------------------------------------------------------------- doctor

DOCTOR_INPUTS = load_json("doctor_inputs.json")


@pytest.mark.parametrize("case", sorted(DOCTOR_INPUTS["score_cases"]))
def test_score_build(case):
    data = DOCTOR_INPUTS["score_cases"][case]
    actual = doctor.score_build(data["advice"], data["calc"])
    check_snapshot(actual, "doctor.json", f"score_build.{case}")


@pytest.mark.parametrize("case", sorted(DOCTOR_INPUTS["collect_cases"]))
def test_collect_actions(case):
    data = DOCTOR_INPUTS["collect_cases"][case]
    actual = doctor.collect_actions(data["dev_rows"], data["tree_nodes"], data["advisor_data"])
    check_snapshot(actual, "doctor.json", f"collect_actions.{case}")


@pytest.mark.parametrize("case", sorted(DOCTOR_INPUTS["report_cases"]))
def test_build_report(case):
    data = DOCTOR_INPUTS["report_cases"][case]
    actual = doctor.build_report(
        data["advice"],
        data["dev_rows"],
        data["tree_nodes"],
        data["advisor_data"],
        data["calc"],
    )
    check_snapshot(actual, "doctor.json", f"build_report.{case}")


# ---------------------------------------------------------------- economy

ECONOMY_INPUTS = load_json("economy_inputs.json")


@pytest.mark.parametrize("case", sorted(ECONOMY_INPUTS["to_divine"]))
def test_to_divine(case):
    data = ECONOMY_INPUTS["to_divine"][case]
    actual = economy.to_divine(data["amount"], data["currency"], data["rate"])
    check_snapshot(actual, "economy.json", f"to_divine.{case}")


@pytest.mark.parametrize("case", sorted(ECONOMY_INPUTS["resistance_filter"]))
def test_resistance_filter(case):
    data = ECONOMY_INPUTS["resistance_filter"][case]
    actual = economy.resistance_filter(data["res_sum"], data["keep_ratio"], data["threshold"])
    check_snapshot(actual, "economy.json", f"resistance_filter.{case}")


@pytest.mark.parametrize("case", sorted(ECONOMY_INPUTS["build_candidates"]))
def test_build_candidates(case):
    data = ECONOMY_INPUTS["build_candidates"][case]
    actual = economy.build_candidates(data["rows"], limit=data["limit"], slots=data["slots"])
    check_snapshot(actual, "economy.json", f"build_candidates.{case}")


@pytest.mark.parametrize("case", sorted(ECONOMY_INPUTS["apply_metrics"]))
def test_apply_metrics(case):
    data = ECONOMY_INPUTS["apply_metrics"][case]
    candidate = copy.deepcopy(data["cand"])
    # when
    actual = economy.apply_metrics(candidate, data["rate"])
    # then
    check_snapshot(actual, "economy.json", f"apply_metrics.{case}")


@pytest.mark.parametrize("mode", ["value", "dps", "defense", "balanced"])
def test_rank(mode):
    actual = economy.rank(copy.deepcopy(ECONOMY_INPUTS["rank_candidates"]), mode)
    check_snapshot(actual, "economy.json", f"rank.{mode}")


@pytest.mark.parametrize("case", sorted(ECONOMY_INPUTS["summary_cases"]))
def test_summary(case):
    candidates = copy.deepcopy(ECONOMY_INPUTS["summary_cases"][case])
    actual = economy.summary(candidates)
    check_snapshot(actual, "economy.json", f"summary.{case}")


ADVISOR_SOURCES = {
    "main": "advisor_candidates",
    "unpriced": "unpriced_candidates",
}


@pytest.mark.parametrize("case", sorted(ECONOMY_INPUTS["advisor_cases"]))
def test_advisor(case, monkeypatch):
    data = ECONOMY_INPUTS["advisor_cases"][case]
    key = ADVISOR_SOURCES.get(data["source"])
    candidates = copy.deepcopy(ECONOMY_INPUTS[key]) if key else []
    monkeypatch.setattr(economy, "divine_rate", lambda: data["rate"])
    # when
    actual = economy.advisor(candidates, budget=data["budget"], currency="divine", mode=data["mode"])
    # then
    check_snapshot(actual, "economy.json", f"advisor.{case}")


# ---------------------------------------------------------------- whatif

WHATIF_INPUTS = load_json("whatif_inputs.json")
WHATIF_XML = load_text("whatif.xml")


def whatif_calc(before, after, calls):
    def calc(xml_text):
        calls.append(xml_text)
        return copy.deepcopy(before if len(calls) == 1 else after)

    return calc


@pytest.mark.parametrize("case", sorted(WHATIF_INPUTS["apply_changes_cases"]))
def test_apply_changes(case):
    changes = WHATIF_INPUTS["apply_changes_cases"][case]
    original = WHATIF_XML
    # when
    xml_text, applied, errors = whatif.apply_changes(original, changes, equip=pobmod.equip)
    # then: исходная строка XML не меняется, правки идут в копии
    assert original == WHATIF_XML
    check_snapshot(
        {"xml": xml_text, "applied": applied, "errors": errors},
        "whatif.json",
        f"apply_changes.{case}",
    )


@pytest.mark.parametrize("case", sorted(WHATIF_INPUTS["simulate_cases"]))
def test_simulate(case):
    data = WHATIF_INPUTS["simulate_cases"][case]
    original = WHATIF_XML
    calls = []
    # when
    actual = whatif.simulate(
        original,
        data["changes"],
        calc_fn=whatif_calc(data["before"], data["after"], calls),
        equip=pobmod.equip,
    )
    # then
    assert original == WHATIF_XML, "исходный XML не должен меняться"
    if actual["applied"]:
        assert len(calls) == 2, "должно быть ровно два пересчёта: было и стало"
        assert calls[0] == original
        assert calls[1] != original, "пересчёт после изменений идёт по изменённой копии"
    else:
        assert len(calls) == 1, "без применённых изменений пересчёт «после» не нужен"
    check_snapshot(actual, "whatif.json", f"simulate.{case}")


# ---------------------------------------------------------------- compare

COMPARE_INPUTS = load_json("compare_inputs.json")
COMPARE_POB = COMPARE_INPUTS["pob_results"]
COMPARE_MARKERS = COMPARE_INPUTS["markers"]
COMPARE_MY = load_text("compare_my.xml")
COMPARE_REF = load_text("compare_ref.xml")
COMPARE_MIN_MY = load_text("compare_min_my.xml")
COMPARE_MIN_REF = load_text("compare_min_ref.xml")


def compare_calc(calls=None):
    def calc(xml_text):
        if calls is not None:
            calls.append(xml_text)
        if COMPARE_MARKERS["ref_build"] in xml_text:
            return copy.deepcopy(COMPARE_POB["reference"])
        for token, key in COMPARE_MARKERS["factor_tokens"].items():
            if token in xml_text:
                return copy.deepcopy(COMPARE_POB[key])
        return copy.deepcopy(COMPARE_POB["my"])

    return calc


def assert_factor_candidates(calls):
    """Каждый фактор — от исходного моего XML, без накопления правок."""
    tokens = list(COMPARE_MARKERS["factor_tokens"])
    for candidate in calls:
        assert COMPARE_MARKERS["my_build"] in candidate
        found = [token for token in tokens if token in candidate]
        assert len(found) == 1


@pytest.mark.parametrize("case", sorted(COMPARE_INPUTS["metrics_of_cases"]))
def test_metrics_of(case):
    actual = compare.metrics_of(COMPARE_INPUTS["metrics_of_cases"][case])
    check_snapshot(actual, "compare.json", f"metrics_of.{case}")


@pytest.mark.parametrize("case", sorted(COMPARE_INPUTS["diff_of_cases"]))
def test_diff_of(case):
    data = COMPARE_INPUTS["diff_of_cases"][case]
    delta, delta_pct = compare.diff_of(data["my"], data["ref"])
    check_snapshot({"delta": delta, "delta_pct": delta_pct}, "compare.json", f"diff_of.{case}")


@pytest.mark.parametrize("case", sorted(COMPARE_INPUTS["compare_builds_cases"]))
def test_compare_builds(case):
    data = COMPARE_INPUTS["compare_builds_cases"][case]
    actual = compare.compare_builds(data["mine"], data["ref"], data["mine_pob"], data["ref_pob"])
    check_snapshot(actual, "compare.json", f"compare_builds.{case}")


def test_isolated_breakdown():
    my_xml, ref_xml = COMPARE_MY, COMPARE_REF
    baseline = compare.metrics_of(COMPARE_POB["my"])
    calls = []
    # when
    actual = compare.isolated_breakdown(
        my_xml, ref_xml, baseline, compare_calc(calls), equip=pobmod.equip
    )
    # then
    assert my_xml == COMPARE_MY
    assert ref_xml == COMPARE_REF
    available = [factor for factor in actual if factor.get("available")]
    assert len(calls) == len(available)
    assert_factor_candidates(calls)
    check_snapshot(actual, "compare.json", "isolated_breakdown.main")


def test_compare_xml():
    my_xml, ref_xml = COMPARE_MY, COMPARE_REF
    calls = []
    # when
    actual = compare.compare_xml(
        my_xml, ref_xml, calc_fn=compare_calc(calls), equip=pobmod.equip
    )
    # then
    assert my_xml == COMPARE_MY
    assert ref_xml == COMPARE_REF
    assert len(calls) == 6, "два базовых пересчёта и по одному на каждый доступный фактор"
    assert calls[0] == my_xml
    assert calls[1] == ref_xml
    assert_factor_candidates(calls[2:])
    check_snapshot(actual, "compare.json", "compare_xml.main")


def test_compare_xml_with_baseline():
    baseline = compare.metrics_of(COMPARE_POB["my"])
    calls = []
    # when
    actual = compare.compare_xml(
        COMPARE_MY,
        COMPARE_REF,
        calc_fn=compare_calc(calls),
        equip=pobmod.equip,
        my_baseline=baseline,
    )
    # then
    assert len(calls) == 5, "мой XML уже посчитан, остаются эталон и доступные факторы"
    assert calls[0] == COMPARE_REF
    assert_factor_candidates(calls[1:])
    check_snapshot(actual, "compare.json", "compare_xml.main")


def test_compare_xml_minimal_without_slots_and_tree():
    calls = []
    # when
    actual = compare.compare_xml(
        COMPARE_MIN_MY, COMPARE_MIN_REF, calc_fn=compare_calc(calls), equip=pobmod.equip
    )
    # then
    assert len(calls) == 2, "отсутствующие слоты и дерево не должны запускать расчёт факторов"
    check_snapshot(actual, "compare.json", "compare_xml.minimal")
