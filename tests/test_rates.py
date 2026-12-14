"""Тесты авто-курса Divine и фильтра резистов (без сети)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from corepy import economy, rates  # noqa: E402


# ---------- курс Divine ----------

@pytest.fixture(autouse=True)
def clean_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(rates, "_cache", {"rate": None, "saved": None, "source": None})
    monkeypatch.setattr(rates, "_cache_path", lambda: str(tmp_path / "rate.json"))
    monkeypatch.setattr(rates, "manual_rate", lambda: None)
    yield


def test_rate_uses_network_and_caches(monkeypatch, tmp_path):
    calls = {"n": 0}

    def fake_fetch(league=None):
        calls["n"] += 1
        return 150.0, "test"

    monkeypatch.setattr(rates, "fetch_rate", fake_fetch)
    first = rates.get_rate()
    second = rates.get_rate()
    assert first == 150.0
    assert second == 150.0
    assert calls["n"] == 1, "второй вызов должен брать курс из кэша"


def test_rate_fallback_to_zero_on_error(monkeypatch):
    def boom(league=None):
        raise RuntimeError("network down")

    monkeypatch.setattr(rates, "fetch_rate", boom)
    assert rates.get_rate(force=True) == 0.0


def test_manual_rate_wins(monkeypatch):
    monkeypatch.setattr(rates, "manual_rate", lambda: 42.0)
    monkeypatch.setattr(rates, "fetch_rate", lambda league=None: (_ for _ in ()).throw(AssertionError("не должен звать сеть")))
    assert rates.get_rate() == 42.0
    assert rates.status()["source"] == "manual"


def test_rate_parses_trade_offers(monkeypatch):
    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"result": {
                "a": {"listing": {"offers": [
                    {"exchange": {"currency": "chaos", "amount": 200},
                     "item": {"currency": "divine", "amount": 1}}]}},
                "b": {"listing": {"offers": [
                    {"exchange": {"currency": "chaos", "amount": 180},
                     "item": {"currency": "divine", "amount": 1}}]}},
            }}

    monkeypatch.setattr(rates.requests, "post", lambda *a, **k: FakeResp())
    assert rates._fetch_trade("League") == pytest.approx(190.0)


# ---------- фильтр резистов ----------

def test_resistance_filter_for_good_item():
    f = economy.resistance_filter(120.0)
    assert f is not None
    assert f["min"] == 90  # 75% от 120
    assert "Elemental Resistance" in f["text"]


def test_resistance_filter_absent_for_empty_item():
    assert economy.resistance_filter(0.0) is None
    assert economy.resistance_filter(20.0) is None


def test_slot_resists_reads_build_slots():
    slots = {"Ring 1": {"stats": {"fire": 40, "cold": 30, "light": 35}}}
    assert economy._slot_resists(slots, "кольцо 1") == pytest.approx(105.0)
    assert economy._slot_resists({}, "кольцо 1") == 0.0


def test_candidates_include_res_filter():
    rows = [{"kind": "mod", "stat": "#% increased Damage", "min": 10, "best_slot": "кольцо 1",
             "label": "кольцо 1 · +10% урона", "dps": 5.0, "ehp": 0.0}]
    slots = {"Ring 1": {"stats": {"fire": 40, "cold": 30, "light": 35}}}
    cands = economy.build_candidates(rows, slots=slots)
    assert cands[0]["res_filter"]["min"] == 79  # 75% от 105

    empty = economy.build_candidates(rows, slots={"Ring 1": {"stats": {}}})
    assert empty[0]["res_filter"] is None


def test_trade_query_contains_pseudo_resistance():
    """Фильтр резистов реально попадает в запрос трейда."""
    import json

    query = json.loads(economy.trademod.build_query({
        "cat": "accessory.ring",
        "stats": [
            {"text": "#% increased Cast Speed", "min": 15},
            {"text": "#% total Elemental Resistance", "min": 45},
        ],
    }))
    ids = [f["id"] for f in query["query"]["stats"][0]["filters"]]
    assert "pseudo.pseudo_total_elemental_resistance" in ids


def test_trade_query_without_resistance_filter():
    import json

    query = json.loads(economy.trademod.build_query({
        "cat": "accessory.ring",
        "stats": [{"text": "#% increased Cast Speed", "min": 15}],
    }))
    ids = [f["id"] for f in query["query"]["stats"][0]["filters"]]
    assert all("elemental_resistance" not in i for i in ids)
