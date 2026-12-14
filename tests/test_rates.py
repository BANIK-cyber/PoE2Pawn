"""Тесты авто-курса Divine и фильтра резистов (без сети)."""
import json
import os
import sys
from datetime import datetime

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from corepy.calc import economy  # noqa: E402


class _Resp:
    """Поддельный ответ requests без сети."""

    def __init__(self, payload=None, status_code=200):
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


from corepy.market import rates, trade  # noqa: E402
from corepy.store import config  # noqa: E402

# ---------- курс Divine ----------

@pytest.fixture(autouse=True)
def clean_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(rates, "_cache", {"rate": None, "saved": None, "source": None})
    monkeypatch.setattr(rates, "_cache_path", lambda: str(tmp_path / "rate.json"))
    return


def test_rate_uses_network_and_caches(monkeypatch):
    calls = {"n": 0}
    leagues = []

    def fake_fetch(league):
        calls["n"] += 1
        leagues.append(league)
        return 150.0, "test"

    monkeypatch.setattr(rates, "fetch_rate", fake_fetch)
    first = rates.get_rate(manual_rate=None, league="League")
    second = rates.get_rate(manual_rate=None, league="League")
    assert first == 150.0
    assert second == 150.0
    assert calls["n"] == 1, "второй вызов должен брать курс из кэша"
    assert leagues == ["League"]


def test_rate_fallback_to_zero_on_error(monkeypatch):
    def boom(_league):
        raise RuntimeError("network down")

    monkeypatch.setattr(rates, "fetch_rate", boom)
    assert rates.get_rate(manual_rate=None, league="League", force=True) == 0.0


def test_manual_rate_wins(monkeypatch):
    def forbidden(_league):
        raise AssertionError("не должен звать сеть")

    monkeypatch.setattr(rates, "fetch_rate", forbidden)
    assert rates.get_rate(manual_rate=42.0, league="League") == 42.0
    assert rates.status(manual_rate=42.0) == {"rate": 42.0, "source": "manual", "updatedAt": None}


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

    monkeypatch.setattr(rates.requests, "post", lambda *_args, **_kwargs: FakeResp())
    assert rates._fetch_trade("League") == pytest.approx(190.0)


def test_fetch_rate_requires_league():
    """Лига для курса обязательна."""
    with pytest.raises(TypeError):
        rates.fetch_rate()


def test_get_rate_requires_manual_rate_and_league():
    """get_rate принимает ручной курс и лигу только именованными параметрами."""
    with pytest.raises(TypeError):
        rates.get_rate()
    with pytest.raises(TypeError):
        rates.get_rate(manual_rate=None)
    with pytest.raises(TypeError):
        rates.get_rate(league="League")
    with pytest.raises(TypeError):
        rates.get_rate(None, "League")


def test_rates_legacy_config_helpers_removed():
    """Чтение лиги и ручного курса из config из market.rates убрано."""
    assert not hasattr(rates, "manual_rate")
    assert not hasattr(rates, "_league")


def test_rate_write_cache_error_still_returns_rate(monkeypatch, tmp_path):
    """Ошибка записи кэша не ломает получение курса."""
    monkeypatch.setattr(rates, "_cache_path", lambda: str(tmp_path))
    monkeypatch.setattr(rates, "fetch_rate", lambda _league: (150.0, "test"))

    assert rates.get_rate(manual_rate=None, league="League") == 150.0


# ---------- статус курса ----------

FIXED_NOW = datetime(2026, 12, 14, 12, 0, 0)
CACHE_SAVED_AT = "2026-12-14T11:30:00"
UNAVAILABLE = {"rate": 0, "source": "unavailable", "updatedAt": None}


class _FrozenDateTime(datetime):
    """datetime с замороженным now(): свежесть кэша не зависит от часа прогона."""

    @classmethod
    def now(cls):
        return FIXED_NOW


@pytest.fixture(autouse=True)
def frozen_rate_datetime(monkeypatch):
    monkeypatch.setattr(rates, "datetime", _FrozenDateTime)


def _write_rate_cache(tmp_path, payload):
    (tmp_path / "rate.json").write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.parametrize("manual_rate", [None, 0, -5.0], ids=["none", "zero", "negative"])
def test_status_nonpositive_manual_rate_uses_fresh_cache(tmp_path, manual_rate):
    """Ручной курс None, 0 или отрицательный не важнее свежего кэша."""
    _write_rate_cache(tmp_path, {
        "rate": 150.0, "source": "trade-exchange", "savedAt": CACHE_SAVED_AT,
    })

    assert rates.status(manual_rate=manual_rate) == {
        "rate": 150.0, "source": "trade-exchange", "updatedAt": CACHE_SAVED_AT,
    }


def test_status_manual_rate_overrides_cache_without_network(monkeypatch, tmp_path):
    """Ручной положительный курс важнее свежего кэша; сеть и config не читаются."""
    def forbidden(*_args, **_kwargs):
        raise AssertionError("status не должен обращаться к сети или config")

    monkeypatch.setattr(rates, "fetch_rate", forbidden)
    monkeypatch.setattr(rates.requests, "post", forbidden)
    monkeypatch.setattr(rates.requests, "get", forbidden)
    monkeypatch.setattr(config, "load", forbidden)
    monkeypatch.setattr(config, "detect_pob", forbidden)
    _write_rate_cache(tmp_path, {
        "rate": 150.0, "source": "trade-exchange", "savedAt": CACHE_SAVED_AT,
    })

    assert rates.status(manual_rate=42.0) == {
        "rate": 42.0, "source": "manual", "updatedAt": None,
    }


@pytest.mark.parametrize(("cache", "expected"), [
    pytest.param(
        {"rate": 150.0, "source": "trade-exchange", "savedAt": "2026-12-14T11:30:00"},
        {"rate": 150.0, "source": "trade-exchange", "updatedAt": "2026-12-14T11:30:00"},
        id="trade-exchange",
    ),
    pytest.param(
        {"rate": 90.0, "source": "poe2scout", "savedAt": "2026-12-14T10:00:01"},
        {"rate": 90.0, "source": "poe2scout", "updatedAt": "2026-12-14T10:00:01"},
        id="poe2scout-just-fresh",
    ),
    pytest.param(
        {"rate": 100, "source": "poe2scout", "savedAt": "2026-12-14T11:30:00"},
        {"rate": 100.0, "source": "poe2scout", "updatedAt": "2026-12-14T11:30:00"},
        id="integer-rate-returned-as-float",
    ),
])
def test_status_fresh_cache_reports_source_and_saved_at(monkeypatch, tmp_path, cache, expected):
    """Свежий кэш с известным источником даёт курс, источник и сохранённое время."""
    def forbidden(*_args, **_kwargs):
        raise AssertionError("status не должен обращаться к сети или config")

    monkeypatch.setattr(rates, "fetch_rate", forbidden)
    monkeypatch.setattr(rates.requests, "post", forbidden)
    monkeypatch.setattr(rates.requests, "get", forbidden)
    monkeypatch.setattr(config, "load", forbidden)
    monkeypatch.setattr(config, "detect_pob", forbidden)
    _write_rate_cache(tmp_path, cache)

    assert rates.status() == expected


@pytest.mark.parametrize("cache", [
    pytest.param({"rate": 100.0, "savedAt": CACHE_SAVED_AT}, id="missing"),
    pytest.param({"rate": 100.0, "source": None, "savedAt": CACHE_SAVED_AT}, id="null"),
    pytest.param({"rate": 100.0, "source": "", "savedAt": CACHE_SAVED_AT}, id="empty"),
    pytest.param({"rate": 100.0, "source": "cache", "savedAt": CACHE_SAVED_AT}, id="legacy-cache"),
    pytest.param({"rate": 100.0, "source": "unknown", "savedAt": CACHE_SAVED_AT}, id="unknown"),
])
def test_status_rejects_cache_without_known_source(tmp_path, cache):
    """Кэш без source или с неизвестным source — unavailable для status, но get_rate его берёт."""
    _write_rate_cache(tmp_path, cache)

    assert rates.get_rate(manual_rate=None, league="League") == 100.0
    assert rates.status() == UNAVAILABLE


@pytest.mark.parametrize("cache_text", [
    pytest.param(None, id="no-file"),
    pytest.param("{не json", id="broken-json"),
    pytest.param(json.dumps({
        "rate": 80.0, "source": "poe2scout", "savedAt": "2026-12-14T10:00:00",
    }), id="exactly-ttl-hours"),
    pytest.param(json.dumps({
        "rate": 80.0, "source": "poe2scout", "savedAt": "2026-12-14T09:00:00",
    }), id="older-than-ttl"),
    pytest.param(json.dumps({
        "source": "trade-exchange", "savedAt": CACHE_SAVED_AT,
    }), id="missing-rate"),
    pytest.param(json.dumps({
        "rate": 0, "source": "trade-exchange", "savedAt": CACHE_SAVED_AT,
    }), id="zero-rate"),
    pytest.param(json.dumps({
        "rate": -5.0, "source": "trade-exchange", "savedAt": CACHE_SAVED_AT,
    }), id="negative-rate"),
    pytest.param(json.dumps({
        "rate": "abc", "source": "trade-exchange", "savedAt": CACHE_SAVED_AT,
    }), id="non-numeric-rate"),
    pytest.param(json.dumps({
        "rate": None, "source": "trade-exchange", "savedAt": CACHE_SAVED_AT,
    }), id="null-rate"),
    pytest.param(json.dumps({
        "rate": 100.0, "source": "trade-exchange",
    }), id="missing-saved-at"),
    pytest.param(json.dumps({
        "rate": 100.0, "source": "trade-exchange", "savedAt": None,
    }), id="null-saved-at"),
    pytest.param(json.dumps({
        "rate": 100.0, "source": "trade-exchange", "savedAt": "не дата",
    }), id="unreadable-saved-at"),
    pytest.param(json.dumps({
        "rate": 100.0, "source": "trade-exchange", "savedAt": 123,
    }), id="non-string-saved-at"),
])
def test_status_unavailable_for_missing_or_invalid_cache(tmp_path, cache_text):
    """Нет файла, битый JSON, устаревший кэш или неполные поля — 0/unavailable/null."""
    if cache_text is not None:
        (tmp_path / "rate.json").write_text(cache_text, encoding="utf-8")

    assert rates.status() == UNAVAILABLE


@pytest.mark.parametrize("cache_text", [
    pytest.param(None, id="no-file"),
    pytest.param(json.dumps({
        "rate": 80.0, "source": "poe2scout", "savedAt": "2026-12-14T09:00:00",
    }), id="stale-file"),
    pytest.param("{не json", id="broken-file"),
])
def test_status_ignores_memory_cache_without_valid_file(monkeypatch, tmp_path, cache_text):
    """Свежий _cache в памяти не заменяет отсутствующий, устаревший или битый файл."""
    monkeypatch.setattr(rates, "_cache", {
        "rate": 150.0, "saved": FIXED_NOW, "source": "trade-exchange",
    })
    if cache_text is not None:
        (tmp_path / "rate.json").write_text(cache_text, encoding="utf-8")

    assert rates.status() == UNAVAILABLE


def test_status_prefers_fresh_file_over_memory_cache(monkeypatch, tmp_path):
    """Свежий файл важнее другого значения _cache в памяти."""
    memory = {"rate": 999.0, "saved": FIXED_NOW, "source": "poe2scout"}
    monkeypatch.setattr(rates, "_cache", memory)
    _write_rate_cache(tmp_path, {
        "rate": 150.0, "source": "trade-exchange", "savedAt": CACHE_SAVED_AT,
    })

    assert rates.status() == {
        "rate": 150.0, "source": "trade-exchange", "updatedAt": CACHE_SAVED_AT,
    }
    assert rates._cache == memory


@pytest.mark.parametrize("cache_text", [
    pytest.param(None, id="no-file"),
    pytest.param(json.dumps({
        "rate": 150.0, "source": "trade-exchange", "savedAt": CACHE_SAVED_AT,
    }), id="fresh-file"),
    pytest.param(json.dumps({
        "rate": 80.0, "source": "poe2scout", "savedAt": "2026-12-14T09:00:00",
    }), id="stale-file"),
    pytest.param("{не json", id="broken-file"),
])
def test_status_does_not_write_cache_or_change_memory(monkeypatch, tmp_path, cache_text):
    """status только читает: файл кэша и _cache в памяти остаются прежними."""
    sentinel = {"rate": None, "saved": None, "source": "sentinel"}
    monkeypatch.setattr(rates, "_cache", sentinel)
    cache_path = tmp_path / "rate.json"
    if cache_text is not None:
        cache_path.write_text(cache_text, encoding="utf-8")
    before = cache_path.read_text(encoding="utf-8") if cache_path.exists() else None

    rates.status()

    after = cache_path.read_text(encoding="utf-8") if cache_path.exists() else None
    assert after == before
    assert rates._cache == sentinel


def test_fetch_trade_fetches_listed_ids(monkeypatch):
    """Биржа может вернуть id лотов: курс считается после отдельного fetch."""
    calls = []
    search = _Resp({"id": "qid", "result": ["id1", "id2"]})
    fetch = _Resp({"result": {"a": {"listing": {"offers": [
        {"exchange": {"currency": "chaos", "amount": 100},
         "item": {"currency": "divine", "amount": 1}},
        {"exchange": {"currency": "chaos", "amount": 120},
         "item": {"currency": "divine", "amount": 1}},
    ]}}}})

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append(("POST", url, json, headers, timeout))
        return search

    def fake_get(url, headers=None, timeout=None):
        calls.append(("GET", url, headers, timeout))
        return fetch

    monkeypatch.setattr(rates.requests, "post", fake_post)
    monkeypatch.setattr(rates.requests, "get", fake_get)

    assert rates._fetch_trade("Test League") == pytest.approx(110.0)
    assert calls[0][1] == f"{rates.TRADE_BASE}/exchange/Test%20League"
    assert calls[0][2]["query"]["have"] == ["chaos"]
    assert calls[0][4] == rates.TIMEOUT
    assert calls[1][1] == f"{rates.TRADE_BASE}/fetch/id1,id2?query=qid"
    assert calls[1][3] == rates.TIMEOUT


def test_fetch_trade_ignores_failed_fetch_and_bad_entries(monkeypatch):
    """Неудачный fetch и строки вместо лотов дают None."""
    search = _Resp({"id": "qid", "result": ["id1"]})
    fetch = _Resp({"result": {}}, status_code=500)
    monkeypatch.setattr(rates.requests, "post", lambda *_args, **_kwargs: search)
    monkeypatch.setattr(rates.requests, "get", lambda *_args, **_kwargs: fetch)

    assert rates._fetch_trade("League") is None


def test_fetch_trade_ignores_bad_offers(monkeypatch):
    """Лоты с чужой валютой, нулевым количеством или плохой ценой пропускаются."""
    response = _Resp({"result": {
        "bad": "not-a-dict",
        "a": {"listing": {"offers": [
            {"exchange": {"currency": "exalted", "amount": 10},
             "item": {"currency": "divine", "amount": 1}},
            {"exchange": {"currency": "chaos", "amount": 10},
             "item": {"currency": "exalted", "amount": 1}},
            {"exchange": {"currency": "chaos", "amount": 10},
             "item": {"currency": "divine", "amount": 0}},
            {"exchange": {"currency": "chaos", "amount": "oops"},
             "item": {"currency": "divine", "amount": 1}},
            {"exchange": {"currency": "chaos", "amount": 100},
             "item": {"currency": "divine", "amount": 2}},
        ]}},
    }})
    monkeypatch.setattr(rates.requests, "post", lambda *_args, **_kwargs: response)

    assert rates._fetch_trade("League") == pytest.approx(50.0)


def test_fetch_scout_parses_list_of_items(monkeypatch):
    """poe2scout: список монет, курс хаоса за Divine из двух цен."""
    calls = {}
    payload = [
        {"name": "Divine Orb", "currentPrice": 10},
        {"name": "Chaos Orb", "currentPrice": 500},
    ]

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.update(url=url, params=params, headers=headers, timeout=timeout)
        return _Resp(payload)

    monkeypatch.setattr(rates.requests, "get", fake_get)

    assert rates._fetch_scout("Test League") == pytest.approx(50.0)
    assert calls == {
        "url": f"{rates.SCOUT_BASE}/items/currency",
        "params": {"league": "Test League"},
        "headers": {"User-Agent": rates.UA},
        "timeout": rates.TIMEOUT,
    }


def test_fetch_scout_uses_dict_items_and_price_fallbacks(monkeypatch):
    """poe2scout: items словарём, имя apiId, цена из запасных полей."""
    payload = {"items": [
        {"apiId": "Divine Orb", "chaosEquivalent": 4},
        {"name": "Chaos", "price": 2},
        {"name": "Other", "currentPrice": 5},
        {"name": "Other", "currentPrice": "abc"},
        {"name": "No Price", "chaosEquivalent": None},
    ]}
    monkeypatch.setattr(rates.requests, "get", lambda *_args, **_kwargs: _Resp(payload))

    assert rates._fetch_scout("League") == pytest.approx(0.5)


@pytest.mark.parametrize(("price", "expected"), [
    (2, 2.0),
    (1, None),
], ids=["above-one", "not-above-one"])
def test_fetch_scout_returns_divine_only_without_chaos(monkeypatch, price, expected):
    """Без пары chaos/divine poe2scout отдаёт Divine только больше единицы."""
    payload = [{"name": "Divine Orb", "currentPrice": price}]
    monkeypatch.setattr(rates.requests, "get", lambda *_args, **_kwargs: _Resp(payload))

    assert rates._fetch_scout("League") == expected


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
    query = json.loads(trade.build_query({
        "cat": "accessory.ring",
        "stats": [
            {"text": "#% increased Cast Speed", "min": 15},
            {"text": "#% total Elemental Resistance", "min": 45},
        ],
    }))
    ids = [f["id"] for f in query["query"]["stats"][0]["filters"]]
    assert "pseudo.pseudo_total_elemental_resistance" in ids


def test_trade_query_without_resistance_filter():
    query = json.loads(trade.build_query({
        "cat": "accessory.ring",
        "stats": [{"text": "#% increased Cast Speed", "min": 15}],
    }))
    ids = [f["id"] for f in query["query"]["stats"][0]["filters"]]
    assert all("elemental_resistance" not in i for i in ids)
