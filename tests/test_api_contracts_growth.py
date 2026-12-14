"""Контрактные тесты ручек развития и сравнения (текущий код этапа 1).

Тесты характеристические: проверяют коды, формы и ключевые значения десяти
ручек группы «развитие и сравнение». Тяжёлые расчёты (PoB, замеры, трейд)
подменяются, данные пишутся только во временные BUNDLE/WRITABLE из conftest.
"""
import base64
import hashlib
import json
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from corepy import main as mainmod
from corepy.calc import advice as advice_mod
from corepy.calc import dev as devmod
from corepy.calc import economy as economymod
from corepy.engine import pob as pobmod
from corepy.main import app
from corepy.market import rates as market_rates
from corepy.store import paths

METRICS = ("dps", "ehp", "life", "es", "fire", "cold", "light", "chaos")

from corepy.market import trade as trademod  # noqa: E402

BASE_CALC = {
    "dps": 10000.0, "dot": 0.0, "ehp": 5000.0, "life": 1500.0, "es": 500.0,
    "fire": 75.0, "cold": 75.0, "light": 75.0, "chaos": 40.0,
}

BASE_METRICS = {
    "dps": 10000.0, "ehp": 5000.0, "life": 1500.0, "es": 500.0,
    "fire": 75.0, "cold": 75.0, "light": 75.0, "chaos": 40.0,
}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def build_xml(frozen_build_path):
    return Path(frozen_build_path).read_text(encoding="utf-8-sig")


def _dev_row(label="+40% к урону молнии", dps=12.5, ehp=0.0, kind="mod",
             stat="#% increased Lightning Damage", minimum=35, cat="accessory.ring",
             best_slot="кольцо 1"):
    return {
        "label": label,
        "dps": dps,
        "ehp": ehp,
        "stat": stat,
        "min": minimum,
        "cat": cat,
        "kind": kind,
        "best_slot": best_slot,
    }


def _mod_row(name, dps, ehp=0.0, slot="кольцо 1"):
    return _dev_row(label=f"{slot} · {name}", dps=dps, ehp=ehp,
                    stat="# to maximum Life", minimum=70, best_slot=slot)


def _patch_measured_mods(monkeypatch, rows, prices, rate=100.0):
    """Подменяет замеры и цены; возвращает счётчик вызовов замера."""
    measure_calls = []

    def fake_measure(*_args, **_kwargs):
        measure_calls.append(1)
        return rows

    monkeypatch.setattr(devmod, "measure", fake_measure)
    monkeypatch.setattr(mainmod.ctx.rates, "divine_rate", lambda *_args, **_kwargs: rate)

    def fake_price_candidates(candidates, *_args, **_kwargs):
        for cand in candidates:
            mod = cand["label"].split(" · ", 1)[-1]
            price = prices.get(mod)
            if price is None:
                continue
            cand["price"] = price
            cand["price_source"] = "trade"
            economymod.apply_metrics(cand, rate=rate)
        priced = sorted(candidates, key=lambda c: -(c.get("dps_per_divine") or 0))
        for index, cand in enumerate(priced):
            cand["best"] = index == 0
        return candidates

    monkeypatch.setattr(economymod, "price_candidates", fake_price_candidates)
    return measure_calls


def _patch_real_prices(monkeypatch, rows, price, rate=100.0):
    """Подменяет замеры, курс и Trade, оставляя настоящий price_candidates."""
    calls = []

    def fake_measure(*_args, **_kwargs):
        return rows

    def fake_price(query, league=None):
        calls.append((query, league))
        return dict(price)

    monkeypatch.setattr(devmod, "measure", fake_measure)
    monkeypatch.setattr(trademod, "load_prices", dict)
    monkeypatch.setattr(trademod, "save_prices", lambda: None)
    monkeypatch.setattr(trademod, "build_query", lambda _row: '{"q":1}')
    monkeypatch.setattr(trademod, "price_for_query", fake_price)
    monkeypatch.setattr(mainmod.ctx.rates, "divine_rate", lambda *_args, **_kwargs: rate)
    return calls


def _price(text, median, currency="divine", url="https://example/price"):
    return {"text": text, "median": median, "currency": currency, "url": url}


def _encode_pob(xml_text):
    return base64.urlsafe_b64encode(zlib.compress(xml_text.encode("utf-8"))).decode("ascii")


def _advice(problems):
    return {
        "life": 1400, "es": 1200, "ehp": 5000.0,
        "fire": 75, "cold": 75, "light": 75, "chaos": 40,
        "problems": problems,
    }


def _problems(*severities):
    return [{"sev": sev, "title": f"Проблема {i}"}
            for i, sev in enumerate(severities, 1)]


# ---------- /api/dev ----------

def test_dev_contract(client, monkeypatch):
    rows = [
        _dev_row(),
        _dev_row(label="Spell Cascade → Concentrated Area", dps=3.0, ehp=1.5,
                 kind="support", stat="", minimum=None, cat=None, best_slot=None),
    ]
    monkeypatch.setattr(devmod, "measure", lambda *_args, **_kwargs: rows)
    r = client.get("/api/dev")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "rows": rows}


def test_dev_pob_error_is_ok_false(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("pob упал")

    monkeypatch.setattr(devmod, "measure", boom)
    r = client.get("/api/dev")
    assert r.status_code == 200
    assert r.json() == {"ok": False, "error": "PoB: pob упал"}


def test_dev_is_cached_for_same_build(client, monkeypatch):
    calls = []
    rows = [_dev_row()]

    def fake_measure(*_args, **_kwargs):
        calls.append(1)
        return rows

    monkeypatch.setattr(devmod, "measure", fake_measure)
    first = client.get("/api/dev").json()
    second = client.get("/api/dev").json()
    assert first == {"ok": True, "rows": rows}
    assert second == first
    assert len(calls) == 1, "повторный запрос должен брать результат из кэша"


def test_dev_cache_invalidates_when_build_changes(client, monkeypatch, tmp_path, build_xml):
    build_path = tmp_path / "build.xml"
    build_path.write_text(build_xml, encoding="utf-8")
    monkeypatch.setattr(mainmod.ctx.session, "current_path", lambda: str(build_path))
    calls = []

    def fake_measure(*_args, **_kwargs):
        calls.append(1)
        return [_dev_row(label=f"вызов {len(calls)}")]

    monkeypatch.setattr(devmod, "measure", fake_measure)
    first = client.get("/api/dev").json()
    second = client.get("/api/dev").json()
    assert first == {"ok": True, "rows": [_dev_row(label="вызов 1")]}
    assert second == first
    assert len(calls) == 1

    # файл билда изменился: старый кэш больше не должен отдаваться
    build_path.write_text(build_xml.replace('level="84"', 'level="90"') + "\n<!-- change -->",
                          encoding="utf-8")
    third = client.get("/api/dev").json()
    assert third == {"ok": True, "rows": [_dev_row(label="вызов 2")]}
    assert len(calls) == 2


# ---------- /api/tree ----------

def test_tree_contract_and_cache(client, monkeypatch, build_xml):
    calls = []
    nodes = [{"name": "Узел дерева", "dps": 5.5, "ehp": 1.0}]

    def fake_calc_tree(xml_text, depth=2, limit=40, pairs_top=6):
        calls.append({"xml": xml_text, "depth": depth, "limit": limit, "pairs_top": pairs_top})
        return nodes

    monkeypatch.setattr(pobmod, "calc_tree", fake_calc_tree)
    first = client.get("/api/tree").json()
    second = client.get("/api/tree").json()
    assert first == {"ok": True, "nodes": nodes}
    assert second == first
    assert len(calls) == 1
    assert calls[0]["xml"] == build_xml
    assert calls[0]["depth"] == 3
    assert calls[0]["limit"] == 50


def test_tree_pob_error_is_ok_false(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("дерево не посчиталось")

    monkeypatch.setattr(pobmod, "calc_tree", boom)
    r = client.get("/api/tree")
    assert r.status_code == 200
    assert r.json() == {"ok": False, "error": "PoB: дерево не посчиталось"}


# ---------- /api/economy ----------

def test_economy_contract_fields_and_sort(client, monkeypatch):
    rows = [
        _mod_row("низкая", 10.0),
        _mod_row("общая А", 30.0),
        _mod_row("общая Б", 40.0),
        _mod_row("средняя", 20.0),
    ]
    prices = {
        "низкая": _price("2 divine", 2.0, url="https://example/low"),
        "общая А": _price("1 divine", 1.0, url="https://example/a"),
        "общая Б": _price("1 divine", 1.0, url="https://example/b"),
        "средняя": _price("0,5 divine", 0.5, url="https://example/mid"),
    }
    measure_calls = _patch_measured_mods(monkeypatch, rows, prices, rate=100.0)
    first = client.get("/api/economy").json()
    second = client.get("/api/economy").json()
    assert first == second
    assert len(measure_calls) == 1
    assert first["ok"] is True
    assert first["divineRate"] == 100.0

    items = first["items"]
    assert [item["mod"] for item in items] == ["общая Б", "средняя", "общая А", "низкая"]
    assert items[0] == {
        "slot": "кольцо 1",
        "mod": "общая Б",
        "label": "кольцо 1 · общая Б",
        "dps": 40.0,
        "ehp": 0.0,
        "dps_gain": 40.0,
        "ehp_gain": 0.0,
        "price": "1 divine",
        "currency": "divine",
        "price_available": True,
        "price_value": 1.0,
        "price_divine": 1.0,
        "dps_per_divine": 40.0,
        "per_currency": 40.0,
        "best": True,
        "note": None,
        "price_source": "trade",
        "trade_url": "https://example/b",
    }
    assert items[1]["mod"] == "средняя"
    assert items[1]["dps_per_divine"] == 40.0
    assert items[1]["dps"] == 20.0
    assert items[1]["best"] is False


def test_economy_without_mods_returns_empty_items_and_note(client, monkeypatch):
    monkeypatch.setattr(devmod, "measure", lambda *_args, **_kwargs: [])
    r = client.get("/api/economy")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "items": [], "note": "нет модов на шмот для оценки"}


@pytest.mark.parametrize("endpoint", ["/api/economy", "/api/advisor"], ids=["economy", "advisor"])
def test_economy_endpoints_without_build_return_error(client, monkeypatch, endpoint):
    monkeypatch.setattr(mainmod.ctx.session, "load_effective", lambda: (None, None, None))
    monkeypatch.setattr(mainmod.ctx.rates, "divine_rate", lambda *_args, **_kwargs: 0.0)
    r = client.get(endpoint)
    assert r.status_code == 200
    assert r.json() == {"ok": False, "error": "билд не загружен"}


@pytest.mark.parametrize("endpoint", ["/api/economy", "/api/advisor"], ids=["economy", "advisor"])
def test_economy_endpoints_report_measure_error(client, monkeypatch, endpoint):
    monkeypatch.setattr(mainmod.ctx.rates, "divine_rate", lambda *_args, **_kwargs: 0.0)

    def boom(*_args, **_kwargs):
        raise RuntimeError("pob упал")

    monkeypatch.setattr(devmod, "measure", boom)
    r = client.get(endpoint)
    assert r.status_code == 200
    assert r.json() == {"ok": False, "error": "PoB: pob упал"}


# ---------- /api/advisor ----------

def test_advisor_without_mods_returns_empty_advice_and_note(client, monkeypatch):
    monkeypatch.setattr(devmod, "measure", lambda *_args, **_kwargs: [])
    r = client.get("/api/advisor")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "advice": [], "note": "нет модов на шмот для оценки"}


@pytest.mark.parametrize(("mode", "expected_mode"), [
    (None, "value"),
    ("dps", "dps"),
    ("defense", "defense"),
    ("balanced", "balanced"),
], ids=["value", "dps", "defense", "balanced"])
def test_advisor_contract_and_echo(client, monkeypatch, mode, expected_mode):
    rows = [
        _mod_row("A", 10.0, 2.0),
        _mod_row("B", 20.0, 5.0),
        _mod_row("C", 30.0, 1.0),
    ]
    prices = {
        "A": _price("1 divine", 1.0, url="https://example/a"),
        "B": _price("1 divine", 1.0, url="https://example/b"),
        "C": _price("1 divine", 1.0, url="https://example/c"),
    }
    _patch_measured_mods(monkeypatch, rows, prices, rate=100.0)
    params = {"budget": 2.0, "currency": "divine"}
    if mode is not None:
        params["mode"] = mode
    r = client.get("/api/advisor", params=params)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["budget"] == 2.0
    assert body["currency"] == "divine"
    assert body["mode"] == expected_mode
    for key in ("advice", "summary", "fits", "too_expensive", "no_price",
                "unknown", "rate", "note"):
        assert key in body
    assert set(body["summary"]) == {"dps", "value", "defense", "balanced"}
    assert len(body["advice"]) <= 3
    assert body["fits"] == 3
    assert body["too_expensive"] == 0
    assert body["no_price"] == 0
    assert body["unknown"] == 0
    assert body["rate"] == 100.0
    for item in body["advice"]:
        for key in ("place", "slot", "mod", "label", "dps_gain", "ehp_gain",
                    "price", "price_divine", "dps_per_divine", "trade_url", "url"):
            assert key in item


def test_advisor_without_divine_rate_has_note(client, monkeypatch):
    rows = [_mod_row("A", 10.0)]
    prices = {"A": _price("400 chaos", 400.0, currency="chaos", url="https://example/a")}
    _patch_measured_mods(monkeypatch, rows, prices, rate=0.0)
    r = client.get("/api/advisor", params={"budget": 2})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["mode"] == "value"
    assert body["currency"] == "divine"
    assert body["budget"] == 2.0
    assert body["rate"] == 0.0
    assert body["advice"] == []
    assert body["fits"] == 0
    assert body["no_price"] == 1
    assert body["unknown"] == 1
    assert "divineRate" in body["note"]
    assert body["summary"]["value"]["available"] is False


def test_advisor_cached_by_parameters(client, monkeypatch):
    rows = [_mod_row("A", 10.0, 1.0)]
    prices = {"A": _price("1 divine", 1.0, url="https://example/a")}
    measure_calls = _patch_measured_mods(monkeypatch, rows, prices, rate=100.0)
    first = client.get("/api/advisor", params={"mode": "dps"}).json()
    second = client.get("/api/advisor", params={"mode": "dps"}).json()
    assert first == second
    assert len(measure_calls) == 1
    client.get("/api/advisor", params={"mode": "defense"}).json()
    assert len(measure_calls) == 2, "другой режим — другой ключ кэша"


@pytest.mark.parametrize("endpoint", ["/api/economy", "/api/advisor"], ids=["economy", "advisor"])
@pytest.mark.parametrize(("league", "expected_league"), [
    ("Test League", "Test League"),
    (None, None),
], ids=["configured-league", "default-league"])
def test_real_price_candidates_receives_league_and_rate(
    client, monkeypatch, tmp_path, endpoint, league, expected_league
):
    """Лига из config.json и курс доходят до Trade при настоящем price_candidates."""
    rows = [_mod_row("A", 10.0)]
    price = _price("400 chaos", 400.0, currency="chaos", url="https://example/a")
    calls = _patch_real_prices(monkeypatch, rows, price, rate=100.0)
    (tmp_path / "config.json").write_text(json.dumps({"league": league}), encoding="utf-8")
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))

    response = client.get(endpoint)

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert len(calls) == 1
    if expected_league is None:
        expected_league = trademod.DEFAULT_LEAGUE
    assert calls[0][1] == expected_league
    rate_key = "divineRate" if endpoint == "/api/economy" else "rate"
    assert body[rate_key] == 100.0
    items = body["items"] if endpoint == "/api/economy" else body["advice"]
    assert len(items) == 1
    assert items[0]["price_divine"] == 4.0
    assert items[0]["dps_per_divine"] == 2.5


# ---------- /api/steps ----------

def test_steps_contract_and_cache(client, monkeypatch):
    support_calls = []
    calc_calls = []

    def fake_measure_supports(*_args, **_kwargs):
        support_calls.append(1)
        return [
            {"pos": 0, "old": "OldA", "new": "A", "dps": 50.0},
            {"pos": 1, "old": "OldB", "new": "B", "dps": 40.0},
            {"pos": 2, "old": "OldC", "new": "C", "dps": 30.0},
        ]

    def fake_swap(xml_text, _group, _xml_index, cand, _info):
        return xml_text + f"|swap|{cand}"

    def fake_calc(xml_text, **_kwargs):
        calc_calls.append(xml_text)
        step = xml_text.count("|swap|")
        return {"dps": 130000.0 + 13000.0 * step, "dot": 0.0,
                "ehp": 4200.0 + 420.0 * step}

    extra_rows = [
        {"kind": "mod", "label": "мод A", "dps": 9.04},
        {"kind": "gem", "label": "", "dps": 5.06},
        {"kind": "support", "label": "s", "dps": 100.0},
        {"kind": "mod", "label": "мод B", "dps": 7.01},
        {"kind": "mod", "label": "слабый", "dps": 0.2},
    ]
    monkeypatch.setattr(devmod, "measure_supports", fake_measure_supports)
    monkeypatch.setattr(devmod, "_swap_support", fake_swap)
    monkeypatch.setattr(devmod, "load_gems", lambda: {"A": {}, "B": {}, "C": {}})
    monkeypatch.setattr(devmod, "measure", lambda *_args, **_kwargs: extra_rows)
    monkeypatch.setattr(pobmod, "calc_xml", fake_calc)

    first = client.get("/api/steps").json()
    second = client.get("/api/steps").json()
    assert first == second
    assert len(support_calls) == 3
    assert len(calc_calls) == 3

    assert first["ok"] is True
    assert first["base"] == {"dps": 130000, "ehp": 4200}
    assert [step["n"] for step in first["steps"]] == [1, 2, 3]
    assert [step["text"] for step in first["steps"]] == [
        "заменить поддержку OldA → A",
        "заменить поддержку OldB → B",
        "заменить поддержку OldC → C",
    ]
    assert [step["stepPct"] for step in first["steps"]] == pytest.approx([10.0, 10.0, 10.0])
    assert [step["totalPct"] for step in first["steps"]] == pytest.approx([10.0, 20.0, 30.0])
    assert [step["ehpPct"] for step in first["steps"]] == pytest.approx([10.0, 20.0, 30.0])
    assert [step["dps"] for step in first["steps"]] == pytest.approx([143000.0, 156000.0, 169000.0])
    assert first["extras"] == [
        {"text": "взять мод: мод A", "dps": 9.0},
        {"text": "взять мод: мод B", "dps": 7.0},
        {"text": "поднять уровень основного камня на +1", "dps": 5.1},
    ]


# ---------- /api/doctor ----------

def test_doctor_fast_mode_does_not_recompute_sources(client, monkeypatch):
    called = []

    def boom(*_args, **_kwargs):
        called.append(1)
        raise AssertionError("источник не должен вызываться в быстром режиме")

    monkeypatch.setattr(mainmod.ctx.growth, "dev", boom)
    monkeypatch.setattr(mainmod.ctx.growth, "tree", boom)
    monkeypatch.setattr(mainmod.ctx.growth, "advisor", boom)
    r = client.get("/api/doctor")
    assert r.status_code == 200
    body = r.json()
    assert called == []
    assert body["ok"] is True
    assert body["deep"] is False
    for key in ("score", "color", "penalties", "problems", "actions",
                "summary", "notes", "stats"):
        assert key in body
    assert 0 <= body["score"] <= 100
    assert body["color"] in ("green", "amber", "red")
    assert body["actions"] == []
    assert body["notes"] == [
        "измерения развития недоступны",
        "дерево ещё не посчитано — открой вкладку «Развитие»",
        "цены трейда недоступны",
    ]


def test_doctor_deep_recomputes_sources_and_orders_actions(client, monkeypatch):
    calls = []

    def fake_dev():
        calls.append(("dev",))
        return {"ok": True, "rows": [{"kind": "support", "label": "A → B", "dps": 30.0}]}

    def fake_tree():
        calls.append(("tree",))
        return {"ok": True, "nodes": [{"name": "Узел", "dps": 10.0, "ehp": 0.0}]}

    def fake_advisor(*, budget=None, currency="divine", mode="value"):
        calls.append(("advisor", budget, currency, mode))
        return {"advice": [{
            "slot": "кольцо 1", "mod": "мод", "dps_gain": 5.0,
            "price": "1 divine", "dps_per_divine": 5.0,
            "trade_url": "https://example/item",
        }]}

    monkeypatch.setattr(mainmod.ctx.growth, "dev", fake_dev)
    monkeypatch.setattr(mainmod.ctx.growth, "tree", fake_tree)
    monkeypatch.setattr(mainmod.ctx.growth, "advisor", fake_advisor)
    r = client.get("/api/doctor", params={"deep": 1, "budget": 2.5})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["deep"] is True
    assert calls == [
        ("dev",),
        ("tree",),
        ("advisor", 2.5, "divine", "value"),
    ]
    assert body["notes"] == []
    assert len(body["actions"]) <= 3
    assert [action["kind"] for action in body["actions"]] == ["support", "tree", "item"]
    for action in body["actions"]:
        for key in ("kind", "title", "detail", "gain", "source", "trade_url", "extra"):
            assert key in action


def test_doctor_score_formula_and_caps(client, monkeypatch):
    advice = {
        "life": 1400, "es": 1200, "ehp": 3500.0,
        "fire": 70, "cold": 75, "light": 70, "chaos": 40,
        "problems": _problems("high", "high", "mid", "low", "high"),
    }

    def boom(*_args, **_kwargs):
        raise AssertionError("быстрый режим не должен пересчитывать источники")

    monkeypatch.setattr(advice_mod, "build_advice", lambda _build: advice)
    monkeypatch.setattr(mainmod.ctx.growth, "dev", boom)
    monkeypatch.setattr(mainmod.ctx.growth, "tree", boom)
    monkeypatch.setattr(mainmod.ctx.growth, "advisor", boom)
    r = client.get("/api/doctor", params={"deep": 0})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    # 100 - (10+10+4+1+10) - 4 за недокап резистов - 5 за EHP < 4000 = 56
    assert body["score"] == 56
    assert body["color"] == "amber"
    assert len(body["problems"]) == 4
    assert len(body["penalties"]) == 7
    kinds = [penalty["kind"] for penalty in body["penalties"]]
    assert kinds.count("high") == 3
    assert kinds.count("mid") == 1
    assert kinds.count("low") == 1
    assert kinds.count("resists") == 1
    assert kinds.count("ehp") == 1
    assert body["stats"] == {
        "life": 1400, "es": 1200, "ehp": 3500.0,
        "fire": 70, "cold": 75, "light": 70, "chaos": 40,
    }
    assert body["summary"]
    assert body["actions"] == []


@pytest.mark.parametrize(("problems", "expected_score", "expected_color"), [
    (_problems("high", "high"), 80, "green"),
    (_problems("high", "high", "high", "high", "mid", "low"), 55, "amber"),
    (_problems("high", "high", "high", "high", "mid", "low", "low"), 54, "red"),
], ids=["green", "amber", "red"])
def test_doctor_color_thresholds(client, monkeypatch, problems, expected_score, expected_color):
    monkeypatch.setattr(advice_mod, "build_advice", lambda _build: _advice(problems))
    r = client.get("/api/doctor", params={"deep": 0})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["score"] == expected_score
    assert body["color"] == expected_color


# ---------- /api/prices ----------

def test_prices_success_and_cache_saved(client, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    price = {"text": "1 divine", "amount": "1", "currency": "divine", "count": 1}
    calls = []
    leagues = []

    def fake_price(query, league=None):
        calls.append(query)
        leagues.append(league)
        return dict(price)

    monkeypatch.setattr(trademod, "price_for_query", fake_price)
    payload = {"rows": [{
        "key": "ring-life", "cat": "accessory.ring",
        "stats": [{"text": "# to maximum Life", "min": 50}],
    }]}
    first = client.post("/api/prices", json=payload)
    assert first.status_code == 200
    assert first.json() == {"ok": True, "prices": {"ring-life": price}}
    assert len(calls) == 1
    assert leagues == [trademod.DEFAULT_LEAGUE]

    cache_path = Path(paths.WRITABLE) / "data" / "prices.json"
    assert cache_path.is_file()
    saved = json.loads(cache_path.read_text(encoding="utf-8"))
    assert saved["savedAt"]
    assert saved["prices"]["ring-life"] == price

    # имитируем перезапуск: цена должна взяться с диска, а не из трейда
    trademod._prices = None
    trademod._prices_saved = None

    def forbidden(_query, **_kwargs):
        raise AssertionError("цену должны взять из кэша")

    monkeypatch.setattr(trademod, "price_for_query", forbidden)
    second = client.post("/api/prices", json=payload)
    assert second.status_code == 200
    assert second.json() == {"ok": True, "prices": {"ring-life": price}}


def test_prices_row_error_does_not_break_other_rows(client, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))

    def fake_price(query, **_kwargs):
        if "explicit.stat_3372524247" in query:
            raise RuntimeError("трейд лёг")
        return {"text": "1 divine", "amount": "1", "currency": "divine", "count": 1}

    monkeypatch.setattr(trademod, "price_for_query", fake_price)
    payload = {"rows": [
        {"key": "bad", "cat": "accessory.ring",
         "stats": [{"text": "#% to Fire Resistance", "min": 30}]},
        {"key": "good", "cat": "accessory.ring",
         "stats": [{"text": "# to maximum Life", "min": 50}]},
    ]}
    r = client.post("/api/prices", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["prices"]["bad"] == {
        "text": "ошибка", "amount": "", "currency": "", "error": "трейд лёг",
    }
    assert body["prices"]["good"] == {
        "text": "1 divine", "amount": "1", "currency": "divine", "count": 1,
    }


def test_prices_passes_league_from_config(client, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    (tmp_path / "config.json").write_text(
        json.dumps({"league": "Test League"}), encoding="utf-8"
    )
    calls = []
    price = {"text": "1 divine", "amount": "1", "currency": "divine", "count": 1}

    def fake_price(query, league=None):
        calls.append((query, league))
        return dict(price)

    monkeypatch.setattr(trademod, "price_for_query", fake_price)
    payload = {"rows": [{
        "key": "ring-life", "cat": "accessory.ring",
        "stats": [{"text": "# to maximum Life", "min": 50}],
    }]}

    response = client.post("/api/prices", json=payload)

    assert response.status_code == 200
    assert response.json() == {"ok": True, "prices": {"ring-life": price}}
    assert len(calls) == 1
    assert calls[0][1] == "Test League"


def test_prices_without_known_stats_skips_row(client, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))

    def forbidden(*_args, **_kwargs):
        raise AssertionError("для неизвестного стата Trade не вызывается")

    monkeypatch.setattr(trademod, "price_for_query", forbidden)
    payload = {"rows": [{
        "key": "unknown", "cat": "accessory.ring",
        "stats": [{"text": "#% to Unknown Modifier", "min": 10}],
    }]}

    response = client.post("/api/prices", json=payload)

    assert response.status_code == 200
    assert response.json() == {"ok": True, "prices": {}}


# ---------- /api/whatif ----------

def test_whatif_contract_and_two_calculations(client, monkeypatch, build_xml, frozen_build_path):
    original_file = Path(frozen_build_path).read_text(encoding="utf-8-sig")
    calls = []
    results = [
        dict(BASE_CALC),
        {**BASE_CALC, "dps": 12000.0, "ehp": 5200.0, "life": 1600.0},
    ]

    def fake_calc(xml_text, **_kwargs):
        calls.append(xml_text)
        return results[len(calls) - 1]

    monkeypatch.setattr(pobmod, "calc_xml", fake_calc)
    changes = [
        {"kind": "item", "slot": "Ring 1",
         "item_text": "Rarity: RARE\nTest Ring\nPrismatic Ring\n--------\n+99 to maximum Life"},
        {"kind": "mod", "slot": "Ring 1", "mod_line": "40% increased Lightning Damage"},
        {"kind": "support", "old_gem": "Spell Cascade", "new_gem": "Concentrated Area"},
    ]
    r = client.post("/api/whatif", json={"changes": changes})
    assert r.status_code == 200
    body = r.json()
    assert body == {
        "ok": True,
        "applied": [
            {"kind": "item", "slot": "Ring 1"},
            {"kind": "mod", "slot": "Ring 1", "mod": "40% increased Lightning Damage"},
            {"kind": "support", "old": "Spell Cascade", "new": "Concentrated Area"},
        ],
        "errors": [],
        "before": BASE_METRICS,
        "after": {**BASE_METRICS, "dps": 12000.0, "ehp": 5200.0, "life": 1600.0},
        "delta": {**dict.fromkeys(METRICS, 0.0), "dps": 2000.0, "ehp": 200.0, "life": 100.0},
        "delta_pct": {**dict.fromkeys(METRICS, 0.0), "dps": 20.0, "ehp": 4.0, "life": 6.67},
        "warnings": [],
    }
    assert len(calls) == 2, "ровно два пересчёта: было и стало"
    assert calls[0] == build_xml
    assert "+99 to maximum Life" in calls[1]
    assert "40% increased Lightning Damage" in calls[1]
    assert "Concentrated Area" in calls[1]
    assert "Spell Cascade" not in calls[1]
    assert calls[0] == original_file
    assert Path(frozen_build_path).read_text(encoding="utf-8-sig") == original_file


def test_whatif_unknown_change_is_reported_in_errors(client, monkeypatch):
    calls = []

    def fake_calc(xml_text, **_kwargs):
        calls.append(xml_text)
        return dict(BASE_CALC)

    monkeypatch.setattr(pobmod, "calc_xml", fake_calc)
    r = client.post("/api/whatif", json={"changes": [{"kind": "spell_swap"}]})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["applied"] == []
    assert body["errors"] == [{"index": 0, "error": "неизвестное изменение: spell_swap"}]
    assert body["before"] == BASE_METRICS
    assert body["after"] == BASE_METRICS


def test_whatif_without_applied_changes_returns_zero_delta(client, monkeypatch):
    calls = []

    def fake_calc(xml_text, **_kwargs):
        calls.append(xml_text)
        return dict(BASE_CALC)

    monkeypatch.setattr(pobmod, "calc_xml", fake_calc)
    r = client.post("/api/whatif", json={"changes": []})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["applied"] == []
    assert body["errors"] == []
    assert body["before"] == body["after"] == BASE_METRICS
    assert body["delta"] == dict.fromkeys(METRICS, 0.0)
    assert body["delta_pct"] == dict.fromkeys(METRICS, 0.0)
    assert body["warnings"] == []
    assert len(calls) == 1, "без применённых изменений пересчёт только «было»"


def test_whatif_warnings_pass_through(client, monkeypatch):
    after_calc = {**BASE_CALC, "dps": 9000.0, "ehp": 4700.0, "fire": 70.0}
    calls = []

    def fake_calc(xml_text, **_kwargs):
        calls.append(xml_text)
        return dict(BASE_CALC) if len(calls) == 1 else after_calc

    monkeypatch.setattr(pobmod, "calc_xml", fake_calc)
    r = client.post("/api/whatif", json={"changes": [
        {"kind": "mod", "slot": "Ring 1", "mod_line": "40% increased Lightning Damage"},
    ]})
    assert r.status_code == 200
    body = r.json()
    assert [w["code"] for w in body["warnings"]] == ["resist_cap", "ehp_drop", "dps_drop"]
    assert [w["metric"] for w in body["warnings"]] == ["fire", "ehp", "dps"]
    assert body["warnings"][0]["message"] == "после изменения огонь 70% — кап 75% слетел"
    assert body["warnings"][1]["message"] == "EHP упал на 6.0%"
    assert body["warnings"][2]["message"] == "урон упал на 10.0%"


# ---------- /api/compare ----------

@pytest.mark.parametrize("ref_field", ["ref_xml", "ref_code"], ids=["ref_xml", "ref_code"])
def test_compare_contract(client, monkeypatch, build_xml, frozen_build_path, ref_field):
    original_file = Path(frozen_build_path).read_text(encoding="utf-8-sig")
    ref_xml = build_xml.replace("+50 to maximum Life", "+250 to maximum Life")
    calls = []

    def fake_calc(xml_text, **_kwargs):
        calls.append(xml_text)
        if "+250 to maximum Life" in xml_text:
            return {"dps": 15000.0, "dot": 0.0, "ehp": 5500.0, "life": 2000.0, "es": 500.0,
                    "fire": 75.0, "cold": 75.0, "light": 75.0, "chaos": 40.0}
        return dict(BASE_CALC)

    monkeypatch.setattr(pobmod, "calc_xml", fake_calc)
    ref_value = ref_xml if ref_field == "ref_xml" else _encode_pob(ref_xml)
    r = client.post("/api/compare", json={"my_xml": build_xml, ref_field: ref_value})
    assert r.status_code == 200
    body = r.json()

    my = dict(BASE_METRICS)
    reference = {
        "dps": 15000.0, "ehp": 5500.0, "life": 2000.0, "es": 500.0,
        "fire": 75.0, "cold": 75.0, "light": 75.0, "chaos": 40.0,
    }
    assert body == {
        "ok": True,
        "my": my,
        "reference": reference,
        "delta": {**dict.fromkeys(METRICS, 0.0),
                  "dps": 5000.0, "ehp": 500.0, "life": 500.0},
        "delta_pct": {**dict.fromkeys(METRICS, 0.0),
                      "dps": 50.0, "ehp": 10.0, "life": 33.33},
        "isolated_breakdown": [
            {
                "key": "ring_1", "label": "Ring 1", "available": True,
                "dps": {"before": 10000.0, "after": 15000.0,
                        "delta": 5000.0, "delta_pct": 50.0},
                "ehp": {"before": 5000.0, "after": 5500.0,
                        "delta": 500.0, "delta_pct": 10.0},
            },
            {
                "key": "supports", "label": "Support Gems", "available": True,
                "dps": {"before": 10000.0, "after": 10000.0,
                        "delta": 0.0, "delta_pct": 0.0},
                "ehp": {"before": 5000.0, "after": 5000.0,
                        "delta": 0.0, "delta_pct": 0.0},
            },
        ],
        "skipped": [
            {"key": "weapon_1", "label": "Weapon 1", "available": False,
             "reason": "В эталонном билде слот отсутствует"},
            {"key": "weapon_2", "label": "Weapon 2", "available": False,
             "reason": "В эталонном билде слот отсутствует"},
            {"key": "ring_2", "label": "Ring 2", "available": False,
             "reason": "В эталонном билде слот отсутствует"},
            {"key": "amulet", "label": "Amulet", "available": False,
             "reason": "В эталонном билде слот отсутствует"},
            {"key": "body_armour", "label": "Body Armour", "available": False,
             "reason": "В эталонном билде слот отсутствует"},
            {"key": "tree", "label": "Passive Tree", "available": False,
             "reason": "в эталоне нет дерева"},
        ],
        "top_priority": {
            "key": "ring_1", "label": "Ring 1",
            "reason": "наибольший маржинальный прирост DPS при подстановке блока эталона",
            "dps_delta_pct": 50.0,
        },
        "method": "isolated",
        "note": "каждый фактор считается от исходного моего XML; проценты не складываются в 100%",
    }
    assert len(calls) == 4, "мой, эталон и два доступных фактора"
    assert calls[0] == build_xml
    assert calls[1] == ref_xml
    assert Path(frozen_build_path).read_text(encoding="utf-8-sig") == original_file


def test_compare_errors_without_my_or_ref_xml(client, monkeypatch, build_xml):
    no_ref = client.post("/api/compare", json={})
    assert no_ref.status_code == 200
    assert no_ref.json() == {"ok": False, "error": "нужен ref_xml или ref_code"}

    monkeypatch.setattr(mainmod.ctx.session, "load_effective", lambda: (None, None, None))
    no_my = client.post("/api/compare", json={"ref_xml": build_xml})
    assert no_my.status_code == 200
    assert no_my.json() == {"ok": False, "error": "нет моего XML"}


# ---------- /api/ref ----------

@pytest.mark.parametrize("source_field", ["path", "code"], ids=["path", "code"])
def test_ref_contract_saves_reference(client, build_xml, tmp_path, source_field):
    ref_xml = (build_xml
               .replace('className="Witch"', 'className="Ranger"')
               .replace('ascendClassName="Blood Mage"', 'ascendClassName="Deadeye"')
               .replace('level="84"', 'level="90"'))
    if source_field == "path":
        source = tmp_path / "reference.xml"
        source.write_text(ref_xml, encoding="utf-8")
        payload = {"path": str(source)}
    else:
        payload = {"code": _encode_pob(ref_xml)}
    r = client.post("/api/ref", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["ref"] == {"class": "Ranger", "ascendancy": "Deadeye", "level": 90}
    assert body["rows"]
    assert all(set(row) == {"t", "a", "b", "better", "note"} for row in body["rows"])

    digest = hashlib.sha1(ref_xml.encode("utf-8")).hexdigest()[:12]
    saved = Path(paths.builds_dir()) / f"ref-{digest}.xml"
    assert saved.is_file()
    assert saved.read_text(encoding="utf-8") == ref_xml
    assert saved.resolve().is_relative_to(Path(paths.WRITABLE).resolve())


def test_ref_errors_without_build_or_valid_source(client, monkeypatch, tmp_path):
    bad_code = client.post("/api/ref", json={"code": "not-a-pob-code"})
    assert bad_code.status_code == 200
    assert bad_code.json() == {"ok": False, "error": "не разобрал код или путь"}

    missing_path = client.post("/api/ref", json={"path": str(tmp_path / "missing.xml")})
    assert missing_path.status_code == 200
    assert missing_path.json() == {"ok": False, "error": "не разобрал код или путь"}

    monkeypatch.setattr(mainmod.ctx.session, "load_build", lambda: None)
    no_build = client.post("/api/ref", json={"path": str(tmp_path / "missing.xml")})
    assert no_build.status_code == 200
    assert no_build.json() == {"ok": False, "error": "текущий билд не загружен"}


# ---------- /api/rates ----------

@pytest.fixture
def rate_dirs(tmp_path, monkeypatch):
    """Временные BUNDLE/WRITABLE и пустой memory-кэш курса для /api/rates."""
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))
    monkeypatch.setattr(
        market_rates, "_cache", {"rate": None, "saved": None, "source": None}
    )
    return SimpleNamespace(
        writable=writable,
        cache_path=writable / "data" / "divine-rate.json",
    )


def _forbid_rate_network(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("GET /api/rates не должен ходить в сеть")

    monkeypatch.setattr(market_rates, "fetch_rate", forbidden)
    monkeypatch.setattr(market_rates, "get_rate", forbidden)
    monkeypatch.setattr(market_rates.requests, "get", forbidden)
    monkeypatch.setattr(market_rates.requests, "post", forbidden)


def _write_rate_config(writable, cfg):
    (writable / "config.json").write_text(json.dumps(cfg), encoding="utf-8")


def test_rates_contract_manual_rate(client, monkeypatch, rate_dirs):
    """Ручной divineRate из настроек важнее кэша и сети."""
    _write_rate_config(rate_dirs.writable, {"divineRate": 42.5})
    _forbid_rate_network(monkeypatch)

    response = client.get("/api/rates")

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "rate": 42.5,
        "source": "manual",
        "updatedAt": None,
    }
    assert not rate_dirs.cache_path.exists()


@pytest.mark.parametrize("source", ["trade-exchange", "poe2scout"])
def test_rates_contract_fresh_cache_reports_source_and_saved_at(
    client, monkeypatch, rate_dirs, source
):
    """Свежий кэш без ручного курса отдаёт source и updatedAt=savedAt."""
    saved_at = datetime.now().isoformat()
    rate_dirs.cache_path.parent.mkdir(parents=True)
    rate_dirs.cache_path.write_text(
        json.dumps({"rate": 150.0, "source": source, "savedAt": saved_at}),
        encoding="utf-8",
    )
    _write_rate_config(rate_dirs.writable, {"league": "Test League"})
    _forbid_rate_network(monkeypatch)
    before = rate_dirs.cache_path.read_text(encoding="utf-8")

    response = client.get("/api/rates")

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "rate": 150.0,
        "source": source,
        "updatedAt": saved_at,
    }
    assert rate_dirs.cache_path.read_text(encoding="utf-8") == before


@pytest.mark.parametrize(
    "cache_case",
    ["no-file", "stale", "broken-json", "without-source", "unknown-source"],
)
def test_rates_contract_unavailable(client, monkeypatch, rate_dirs, cache_case):
    """Без ручного курса и надёжного кэша — 200 с нулём и unavailable."""
    _write_rate_config(rate_dirs.writable, {"league": "Test League"})
    payload = None
    if cache_case == "stale":
        payload = {
            "rate": 150.0,
            "source": "trade-exchange",
            "savedAt": (datetime.now() - timedelta(hours=3)).isoformat(),
        }
    elif cache_case == "broken-json":
        payload = "{не json"
    elif cache_case == "without-source":
        payload = {"rate": 150.0, "savedAt": datetime.now().isoformat()}
    elif cache_case == "unknown-source":
        payload = {
            "rate": 150.0,
            "source": "unknown",
            "savedAt": datetime.now().isoformat(),
        }
    if payload is not None:
        rate_dirs.cache_path.parent.mkdir(parents=True)
        text = payload if isinstance(payload, str) else json.dumps(payload)
        rate_dirs.cache_path.write_text(text, encoding="utf-8")
    _forbid_rate_network(monkeypatch)
    before = (
        rate_dirs.cache_path.read_text(encoding="utf-8")
        if rate_dirs.cache_path.exists()
        else None
    )

    response = client.get("/api/rates")

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "rate": 0,
        "source": "unavailable",
        "updatedAt": None,
    }
    after = (
        rate_dirs.cache_path.read_text(encoding="utf-8")
        if rate_dirs.cache_path.exists()
        else None
    )
    assert after == before
