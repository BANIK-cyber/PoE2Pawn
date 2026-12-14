"""Тесты Build Doctor: оценка, действия, устойчивость к сбоям (без сети/PoB)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from corepy.calc import doctor  # noqa: E402


def advice(**over):
    base = {
        "life": 1400, "es": 1200, "ehp": 5200,
        "fire": 75, "cold": 75, "light": 75, "chaos": 45,
        "problems": [],
    }
    base.update(over)
    return base


def test_healthy_build_scores_high():
    res = doctor.score_build(advice())
    assert res["score"] == 100
    assert res["color"] == "green"
    assert res["penalties"] == []


def test_problems_lower_score():
    res = doctor.score_build(advice(
        fire=71, cold=62, light=37,
        problems=[
            {"sev": "high", "title": "Огонь 71% — недокап 4"},
            {"sev": "high", "title": "Холод 62% — недокап 13"},
            {"sev": "high", "title": "Молния 37% — недокап 38"},
            {"sev": "mid", "title": "Хаос 45% — ниже капа"},
        ]))
    assert 0 <= res["score"] < 100
    assert res["score"] < 60
    assert res["penalties"]
    assert res["color"] in ("amber", "red")


def test_score_clamped_to_zero():
    problems = [{"sev": "high", "title": f"p{i}"} for i in range(30)]
    res = doctor.score_build(advice(fire=0, cold=0, light=0, ehp=1500, problems=problems))
    assert res["score"] == 0


def test_low_ehp_penalty():
    res = doctor.score_build(advice(ehp=1800))
    assert res["score"] < 100
    assert any(p["kind"] == "ehp" for p in res["penalties"])


def test_collect_actions_builds_three():
    dev_rows = [
        {"kind": "support", "label": "Spell Cascade → Concentrated Area", "dps": 85.72},
        {"kind": "support", "label": "x → y", "dps": 10.0},
        {"kind": "mod", "label": "кольцо · +20%", "dps": 7.0},
    ]
    tree_nodes = [
        {"name": "Electric Amplification + Stormcharged", "dps": 23.85, "ehp": 0.5},
        {"name": "слабый узел", "dps": 1.0, "ehp": 0.0},
    ]
    advisor_data = {"advice": [{
        "slot": "кольцо 1", "mod": "+25% к скорости каста",
        "dps_gain": 20.83, "price": "1 chaos", "price_divine": 0.03,
        "dps_per_divine": 624.9, "trade_url": "https://www.pathofexile.com/trade2/search/x",
    }]}
    actions = doctor.collect_actions(dev_rows, tree_nodes, advisor_data)
    kinds = {a["kind"] for a in actions}
    assert kinds == {"item", "support", "tree"}
    assert actions[0]["kind"] == "support", "самый большой прирост урона — первым"
    item = next(a for a in actions if a["kind"] == "item")
    assert item["trade_url"].startswith("https://www.pathofexile.com/trade2/")


def test_collect_actions_without_data():
    assert doctor.collect_actions(None, None, None) == []
    assert doctor.collect_actions([], [], {}) == []


def test_build_report_survives_missing_blocks():
    rep = doctor.build_report(advice(), dev_rows=None, tree_nodes=None, advisor_data=None)
    assert 0 <= rep["score"] <= 100
    assert rep["actions"] == []
    assert rep["notes"], "должно быть честно сказано, чего не хватает"
    assert rep["summary"]


def test_build_report_with_actions_and_summary():
    dev_rows = [{"kind": "support", "label": "A → B", "dps": 50.0}]
    tree_nodes = [{"name": "Узел", "dps": 10.0, "ehp": 0.0}]
    advisor_data = {"advice": [{"slot": "кольцо 1", "mod": "мод",
                                "dps_gain": 5.0, "price": "1 chaos",
                                "dps_per_divine": 100.0, "trade_url": "https://x"}]}
    rep = doctor.build_report(advice(fire=71, cold=62, light=37,
                                     problems=[{"sev": "high", "title": "Молния 37% — недокап 38"}]),
                              dev_rows=dev_rows, tree_nodes=tree_nodes, advisor_data=advisor_data)
    assert rep["actions"]
    assert rep["problems"]
    assert rep["summary"].startswith("Главное:")
