"""Тесты экономики и советника: без сети, только чистые функции и кэш."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from corepy import economy  # noqa: E402
from corepy.store import paths  # noqa: E402


def cand(dps=10.0, ehp=0.0, median=None, currency="divine", url=None, slot="кольцо 1"):
    return {
        "slot": slot,
        "label": f"{slot} · +10% урона",
        "dps": dps,
        "ehp": ehp,
        "stat": "#% increased Damage",
        "min": 10,
        "cat": "accessory.ring",
        "price": {"text": f"{median} {currency}" if median is not None else "нет",
                  "median": median, "currency": currency, "url": url},
    }


def test_zero_price_gives_none():
    c = cand(median=0)
    economy.apply_metrics(c, rate=200)
    assert c["price_available"] is False
    assert c["price_divine"] is None
    assert c["dps_per_divine"] is None


def test_missing_price_gives_none():
    c = cand(median=None)
    c["price"] = None
    economy.apply_metrics(c, rate=200)
    assert c["price_available"] is False
    assert c["price_divine"] is None
    assert c["dps_per_divine"] is None


def test_divine_conversion_identity():
    c = cand(dps=20, median=0.8, currency="divine")
    economy.apply_metrics(c, rate=200)
    assert c["price_divine"] == pytest.approx(0.8)
    assert c["dps_per_divine"] == pytest.approx(25.0, rel=1e-3)


def test_chaos_conversion_uses_rate():
    c = cand(dps=10, median=400, currency="chaos")
    economy.apply_metrics(c, rate=200)
    assert c["price_divine"] == pytest.approx(2.0)
    assert c["dps_per_divine"] == pytest.approx(5.0)


def test_chaos_without_rate_is_unknown():
    c = cand(dps=10, median=400, currency="chaos")
    economy.apply_metrics(c, rate=0)
    assert c["price_divine"] is None
    assert c["dps_per_divine"] is None


def test_unknown_currency_is_unknown():
    c = cand(dps=10, median=5, currency="exalted")
    economy.apply_metrics(c, rate=200)
    assert c["price_divine"] is None


def test_value_ranking_prefers_efficiency():
    a = cand(dps=20, median=0.5, currency="divine")   # 40 dps/divine
    b = cand(dps=15, median=0.25, currency="divine")  # 60 dps/divine
    for c in (a, b):
        economy.apply_metrics(c, rate=200)
    ordered = economy.rank([a, b], "value")
    assert ordered[0] is b
    assert ordered[1] is a


def test_candidate_without_price_goes_last():
    priced = cand(dps=5, median=1, currency="divine")
    unpriced = cand(dps=99, median=None)
    for c in (priced, unpriced):
        economy.apply_metrics(c, rate=200)
    ordered = economy.rank([unpriced, priced], "value")
    assert ordered == [priced], "кандидат без цены не должен попадать в value-рейтинг"
    assert economy.rank([unpriced, priced], "dps")[0] is unpriced


def test_advisor_value_mode_and_budget():
    a = cand(dps=20, median=0.5, currency="divine")
    b = cand(dps=15, median=0.25, currency="divine")
    c = cand(dps=30, median=10, currency="divine")
    for x in (a, b, c):
        economy.apply_metrics(x, rate=200)
    res = economy.advisor([a, b, c], budget=1, mode="value")
    assert [x["mod"] for x in res["advice"]][0].startswith("+10%")
    assert res["advice"][0]["dps_per_divine"] == pytest.approx(60.0)
    assert res["too_expensive"] == 1  # c дороже бюджета


def test_summary_reports_missing_data():
    a = cand(dps=5, median=None)
    economy.apply_metrics(a, rate=200)
    res = economy.advisor([a], mode="value")
    assert res["summary"]["value"]["available"] is False
    assert res["summary"]["dps"]["available"] is True


def test_trade_cache_prevents_second_request(monkeypatch):
    calls = {"n": 0}
    cache = {}

    def fake_price(_query, **_kwargs):
        calls["n"] += 1
        return {"text": "1 divine", "median": 1.0, "currency": "divine",
                "url": "https://example/1", "count": 1}

    monkeypatch.setattr(economy.trademod, "load_prices", lambda: cache)
    monkeypatch.setattr(economy.trademod, "save_prices", lambda: None)
    monkeypatch.setattr(economy.trademod, "price_for_query", fake_price)
    monkeypatch.setattr(economy.trademod, "build_query", lambda _row: '{"q":1}')
    monkeypatch.setattr(economy, "divine_rate", lambda: 0)

    first = [cand(median=None)]
    economy.price_candidates(first, use_cache=True)
    assert calls["n"] == 1

    second = [cand(median=None)]
    economy.price_candidates(second, use_cache=True)
    assert calls["n"] == 1, "повторный запрос должен браться из кэша"
    assert second[0]["price_source"] == "cache"


def test_price_candidates_passes_league_to_trade(monkeypatch, tmp_path):
    """Экономика передаёт лигу из настроек в цену Trade."""
    (tmp_path / "config.json").write_text(
        json.dumps({"league": "Test League"}), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    calls = []
    price = {"text": "1 divine", "median": 1.0, "currency": "divine",
             "url": "https://example/1", "count": 1}

    def fake_price(query, league=None):
        calls.append((query, league))
        return dict(price)

    monkeypatch.setattr(economy.trademod, "load_prices", dict)
    monkeypatch.setattr(economy.trademod, "save_prices", lambda: None)
    monkeypatch.setattr(economy.trademod, "build_query", lambda _row: '{"q":1}')
    monkeypatch.setattr(economy.trademod, "price_for_query", fake_price)
    monkeypatch.setattr(economy, "divine_rate", lambda: 0)

    economy.price_candidates([cand(median=None)], use_cache=True)

    assert len(calls) == 1
    assert calls[0][1] == "Test League"


def test_divine_rate_uses_manual_rate_without_network(monkeypatch, tmp_path):
    """Ручной divineRate из настроек важнее сети и кэша."""
    from corepy.market import rates as market_rates

    (tmp_path / "config.json").write_text(
        json.dumps({"divineRate": 42.0, "league": "Test League"}), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    monkeypatch.setattr(market_rates, "_cache", {"rate": None, "saved": None, "source": None})

    def forbidden(*_args):
        raise AssertionError("сеть не должна вызываться")

    monkeypatch.setattr(market_rates, "fetch_rate", forbidden)

    assert economy.divine_rate() == 42.0


def test_divine_rate_passes_league_to_market(monkeypatch, tmp_path):
    """Экономика передаёт лигу из настроек в market.rates."""
    from corepy.market import rates as market_rates

    (tmp_path / "config.json").write_text(
        json.dumps({"league": "Test League"}), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    calls = []

    def fake_get_rate(*, manual_rate, league, force=False):
        calls.append((manual_rate, league, force))
        return 123.0

    monkeypatch.setattr(market_rates, "get_rate", fake_get_rate)

    assert economy.divine_rate() == 123.0
    assert len(calls) == 1
    assert calls[0][1] == "Test League"
    assert not calls[0][0]


def test_divine_rate_ignores_invalid_manual_rate(monkeypatch, tmp_path):
    """Нечисловой divineRate в настройках не ломает авто-курс."""
    from corepy.market import rates as market_rates

    (tmp_path / "config.json").write_text(
        json.dumps({"divineRate": "abc", "league": "Test League"}), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    calls = []

    def fake_get_rate(*, manual_rate, league, **_kwargs):
        calls.append((manual_rate, league))
        return 99.0

    monkeypatch.setattr(market_rates, "get_rate", fake_get_rate)

    assert economy.divine_rate() == 99.0
    assert calls == [(None, "Test League")]


def test_divine_rate_returns_zero_when_market_fails(monkeypatch, tmp_path):
    """Ошибка market.rates в экономике даёт прежний ноль."""
    from corepy.market import rates as market_rates

    (tmp_path / "config.json").write_text(
        json.dumps({"league": "Test League"}), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))

    def boom(*_args, **_kwargs):
        raise RuntimeError("нет курса")

    monkeypatch.setattr(market_rates, "get_rate", boom)

    assert economy.divine_rate() == 0.0


def test_price_candidates_skips_candidate_over_time_budget(monkeypatch):
    """Кандидат без времени на цену получает прежнюю пометку."""
    times = [0, 100]
    monkeypatch.setattr(economy.time, "time", lambda: times.pop(0))
    monkeypatch.setattr(economy, "divine_rate", lambda: 0)

    candidates = [cand(median=None)]
    economy.price_candidates(candidates, time_budget=25.0, use_cache=False)

    assert candidates[0]["note"] == "не успели спросить цену — лимит времени"
    assert candidates[0]["price_available"] is False
    assert candidates[0]["price_divine"] is None
    assert candidates[0]["dps_per_divine"] is None


def test_price_candidates_without_query_marks_candidate(monkeypatch):
    """Стат не найден в справочнике — кандидат без цены с прежней пометкой."""
    monkeypatch.setattr(economy, "divine_rate", lambda: 0)
    monkeypatch.setattr(economy.trademod, "build_query", lambda _row: None)

    candidate = cand(median=None)
    economy.price_candidates([candidate], use_cache=False)

    assert candidate["price"] is None
    assert candidate["note"] == "нет соответствия в справочнике трейда"
    assert candidate["price_available"] is False


def test_price_candidates_trade_error_marks_candidate(monkeypatch):
    """Ошибка Trade не роняет остальных: кандидат получает прежнюю пометку."""
    monkeypatch.setattr(economy, "divine_rate", lambda: 0)
    monkeypatch.setattr(economy.trademod, "build_query", lambda _row: '{"q":1}')

    def boom(*_args, **_kwargs):
        raise RuntimeError("трейд лёг")

    monkeypatch.setattr(economy.trademod, "price_for_query", boom)

    candidate = cand(median=None)
    economy.price_candidates([candidate], use_cache=False)

    assert candidate["price"] is None
    assert candidate["note"] == "трейд не ответил: трейд лёг"
    assert candidate["price_available"] is False
