"""Golden-снимки ссылок Trade: запрос, id поиска, URL и ссылки плана закупки.

Ожидаемые значения заморожены на коде 25d44f4 и лежат в
tests/fixtures/golden_formats/trade_golden.json. Тесты только читают фикстуру
и не обращаются к сети.
"""
import ast
import base64
import importlib.util
import json
import zlib
from datetime import datetime
from pathlib import Path

import pytest

from corepy.store import config, paths

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "golden_formats"
FIXED_NOW = datetime(2026, 12, 14, 12, 0, 0)

from corepy.market import trade  # noqa: E402


class _FrozenDateTime(datetime):
    """datetime с замороженным now() для проверки срока кэша цен."""

    @classmethod
    def now(cls):
        return FIXED_NOW


class _FakeResponse:
    """Поддельный ответ requests без сети."""

    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


@pytest.fixture(scope="module")
def golden():
    """Замороженные входы и полные ожидаемые результаты Trade."""
    return json.loads((FIXTURES / "trade_golden.json").read_text(encoding="utf-8"))


def decode_query(search_id):
    """Раскодирует id поиска: base64url + gzip, как это делает сайт трейда."""
    blob = base64.urlsafe_b64decode(search_id + "=" * (-len(search_id) % 4))
    return zlib.decompress(blob, 31).decode("utf-8")


def test_build_query_matches_golden(golden):
    """build_query собирает запрос из категории и известных статов."""
    actual = trade.build_query(golden["build_query_row"])

    assert actual == golden["query"]
    assert json.loads(actual) == golden["query_decoded"]


def test_encode_query_matches_golden_and_decodes_to_query(golden):
    """encode_query даёт base64url(gzip), который декодируется обратно в запрос."""
    encoded = trade.encode_query(golden["query"])

    assert encoded == golden["encoded"]
    assert json.loads(decode_query(encoded)) == golden["query_decoded"]


def test_search_url_matches_golden_and_expected_format(golden):
    """search_url строит ссылку https://www.pathofexile.com/trade2/search/poe2/<league>/<id>."""
    search_id = golden["encoded"]

    explicit = trade.search_url(search_id, league=golden["league"])
    assert explicit == golden["search_url"]
    assert explicit == f"https://www.pathofexile.com/trade2/search/poe2/Test%20League/{search_id}"

    # Лига обязательна: лига из настроек больше не подставляется.
    with pytest.raises(TypeError):
        trade.search_url(search_id)


def test_url_for_query_matches_golden_and_uses_encoded_query(golden):
    """url_for_query — тот же id поиска, что даёт encode_query, в формате search_url."""
    url = trade.url_for_query(golden["query"], league=golden["league"])

    assert url == golden["url_for_query"]
    assert url == trade.search_url(golden["encoded"], league=golden["league"])
    search_id = url.rsplit("/", 1)[-1]
    assert search_id == golden["encoded"]
    assert json.loads(decode_query(search_id)) == golden["query_decoded"]


def test_attach_plan_links_matches_golden(golden):
    """attach_plan_links сохраняет пункты плана и добавляет trade_url/trade_note."""
    plan = [dict(item) for item in golden["plan_input"]]

    result = trade.attach_plan_links(plan, league=golden["league"])

    assert result == golden["plan_links"]
    assert result[0]["trade_url"] is not None
    assert result[0]["trade_note"] is None
    assert result[1]["trade_url"] is None
    assert result[1]["trade_note"]
    assert result[2]["trade_url"] is None
    assert result[2]["trade_note"]


def test_plan_link_error_does_not_break_other_items(monkeypatch, golden):
    """Ошибка построения запроса у одного пункта не мешает соседним пунктам."""
    plan = [dict(item) for item in golden["plan_input"][:2]]
    real_build_query = trade.build_query

    def flaky_build_query(row, status="any"):
        if row["cat"] == "accessory.amulet":
            raise RuntimeError("справочник статов недоступен")
        return real_build_query(row, status)

    monkeypatch.setattr(trade, "build_query", flaky_build_query)

    result = trade.attach_plan_links(plan, league=golden["league"])

    assert result == golden["plan_links"][:2]
    assert result[0]["trade_url"] is not None
    assert result[0]["trade_note"] is None
    assert result[1]["trade_url"] is None
    assert result[1]["trade_note"]


@pytest.mark.parametrize("call", [
    lambda: trade.search_url("search-id"),
    lambda: trade.url_for_query("{}"),
    lambda: trade.price_for_query("{}"),
    lambda: trade.attach_plan_links([]),
], ids=["search_url", "url_for_query", "price_for_query", "attach_plan_links"])
def test_trade_functions_require_league(call):
    """Лигу передают все функции Trade, которые её используют."""
    with pytest.raises(TypeError):
        call()


def test_trade_functions_do_not_read_config(monkeypatch, golden):
    """Ссылки Trade строятся по переданной лиге и не читают config."""
    def forbidden(*_args, **_kwargs):
        raise AssertionError("market не должен читать config")

    monkeypatch.setattr(config, "load", forbidden)
    monkeypatch.setattr(config, "detect_pob", forbidden)
    plan = [dict(item) for item in golden["plan_input"]]

    assert trade.search_url(golden["encoded"], league=golden["league"]) == golden["search_url"]
    assert trade.url_for_query(golden["query"], league=golden["league"]) == golden["url_for_query"]
    assert trade.attach_plan_links(plan, league=golden["league"]) == golden["plan_links"]


def test_market_does_not_import_config():
    """Пакет market не импортирует store.config."""
    market = Path(__file__).resolve().parents[1] / "corepy" / "market"
    files = sorted(market.glob("*.py"))
    assert files, "пакет market должен существовать"
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                modules = [module] + [
                    f"{module}.{alias.name}" if module else alias.name
                    for alias in node.names
                ]
            else:
                continue
            for module in modules:
                assert not module.endswith("store.config"), f"{path.name}: импорт {module}"


def test_only_market_trade_builds_trade_urls():
    """Второго генератора Trade URL вне market/trade.py нет."""
    root = Path(__file__).resolve().parents[1]
    trade_file = root / "corepy" / "market" / "trade.py"
    builders = {"encode_query", "search_url", "url_for_query", "attach_plan_links"}
    offenders = []
    for folder in ("corepy", "tools"):
        for path in sorted((root / folder).rglob("*.py")):
            if path == trade_file:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in builders:
                    offenders.append(f"{path.relative_to(root)}: {node.name}")
                if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                        and "trade2/search/poe2" in node.value):
                    offenders.append(f"{path.relative_to(root)}: Trade URL")
    assert offenders == []


def test_build_query_without_stats_or_category_returns_none():
    """Без известных статов или категории запрос трейда не строится."""
    assert trade.build_query({"cat": "accessory.ring", "stats": []}) is None
    assert trade.build_query({
        "cat": None,
        "stats": [{"text": "# to maximum Life", "min": 10}],
    }) is None


def test_attach_plan_links_accepts_empty_plan():
    """Пустой план остаётся пустым и не требует данных пунктов."""
    assert trade.attach_plan_links([], league="Test League") == []


@pytest.mark.parametrize(("content", "expected"), [
    (None, {}),
    ("{не json", {}),
    (json.dumps({
        "savedAt": "2026-12-14T10:00:00",
        "prices": {"old": {"text": "1 divine"}},
    }), {}),
], ids=["missing", "broken", "stale"])
def test_load_prices_handles_missing_stale_and_broken_cache(monkeypatch, tmp_path, content, expected):
    """Нет файла, битый JSON или кэш старше часа — цены пустые."""
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    monkeypatch.setattr(trade, "_prices", None)
    monkeypatch.setattr(trade, "_prices_saved", None)
    monkeypatch.setattr(trade, "datetime", _FrozenDateTime)
    if content is not None:
        cache_path = tmp_path / "data" / "prices.json"
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(content, encoding="utf-8")

    assert trade.load_prices() == expected


def test_load_prices_reuses_memory_cache(monkeypatch, tmp_path):
    """Свежий prices.json читается один раз и дальше берётся из памяти."""
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    monkeypatch.setattr(trade, "_prices", None)
    monkeypatch.setattr(trade, "_prices_saved", None)
    monkeypatch.setattr(trade, "datetime", _FrozenDateTime)
    cache_path = tmp_path / "data" / "prices.json"
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps({
        "savedAt": "2026-12-14T11:30:00",
        "prices": {"ring": {"text": "1 divine"}},
    }), encoding="utf-8")

    first = trade.load_prices()
    cache_path.unlink()
    second = trade.load_prices()

    assert first == second == {"ring": {"text": "1 divine"}}


def test_save_prices_without_loaded_prices_does_nothing(monkeypatch, tmp_path):
    """save_prices без загруженных цен не создаёт файл."""
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    monkeypatch.setattr(trade, "_prices", None)

    trade.save_prices()

    assert not (tmp_path / "data" / "prices.json").exists()


def test_stats_map_is_cached():
    """Справочник статов читается из файла один раз."""
    first = trade.stats_map()
    second = trade.stats_map()

    assert first is second


def test_request_returns_json_and_uses_timeout(monkeypatch):
    """POST и GET возвращают JSON и передают таймаут и заголовки."""
    calls = []
    response = _FakeResponse(payload={"ok": True})

    def fake_post(url, data=None, headers=None, timeout=None):
        calls.append(("POST", url, data, headers, timeout))
        return response

    def fake_get(url, headers=None, timeout=None):
        calls.append(("GET", url, None, headers, timeout))
        return response

    monkeypatch.setattr(trade.requests, "post", fake_post)
    monkeypatch.setattr(trade.requests, "get", fake_get)

    assert trade._request("POST", "https://example/search", body='{"q":1}') == {"ok": True}
    assert trade._request("GET", "https://example/fetch") == {"ok": True}
    assert [call[0] for call in calls] == ["POST", "GET"]
    assert all(call[4] == 30 for call in calls)
    assert calls[0][3] == {"Content-Type": "application/json", "User-Agent": trade.UA}
    assert calls[1][3] == {"User-Agent": trade.UA}


def test_request_retries_429_with_short_retry_after(monkeypatch):
    """429 с коротким Retry-After ждёт указанное время и повторяет запрос."""
    responses = [
        _FakeResponse(status_code=429, headers={"Retry-After": "5"}),
        _FakeResponse(payload={"ok": True}),
    ]
    posted = []
    sleeps = []

    def fake_post(*_args, **_kwargs):
        posted.append(1)
        return responses[len(posted) - 1]

    monkeypatch.setattr(trade.requests, "post", fake_post)
    monkeypatch.setattr(trade.time, "sleep", sleeps.append)

    assert trade._request("POST", "https://example", body="{}") == {"ok": True}
    assert len(posted) == 2
    assert sleeps == [5]


def test_request_reports_429_limit_without_long_wait(monkeypatch):
    """Долгий Retry-After не ждётся: ошибка с понятным сообщением."""
    responses = [
        _FakeResponse(status_code=429, headers={"Retry-After": "60"}),
        _FakeResponse(status_code=429, headers={"Retry-After": "60"}),
    ]
    posted = []
    sleeps = []

    def fake_post(*_args, **_kwargs):
        posted.append(1)
        return responses[len(posted) - 1]

    monkeypatch.setattr(trade.requests, "post", fake_post)
    monkeypatch.setattr(trade.time, "sleep", sleeps.append)

    with pytest.raises(RuntimeError, match="подожди 60 с"):
        trade._request("POST", "https://example", body="{}")
    assert len(posted) == 2
    assert sleeps == [2]


def test_request_retries_after_network_error(monkeypatch):
    """Ошибка первой попытки не мешает второй."""
    attempts = []
    sleeps = []
    response = _FakeResponse(payload={"ok": True})

    def fake_get(*_args, **_kwargs):
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError("network down")
        return response

    monkeypatch.setattr(trade.requests, "get", fake_get)
    monkeypatch.setattr(trade.time, "sleep", sleeps.append)

    assert trade._request("GET", "https://example") == {"ok": True}
    assert len(attempts) == 2
    assert sleeps == [2]


def test_request_raises_after_two_network_errors(monkeypatch):
    """Ошибка обеих попыток пробрасывается наружу."""
    sleeps = []

    def fail(*_args, **_kwargs):
        raise OSError("network down")

    monkeypatch.setattr(trade.requests, "get", fail)
    monkeypatch.setattr(trade.time, "sleep", sleeps.append)

    with pytest.raises(OSError, match="network down"):
        trade._request("GET", "https://example")
    assert sleeps == [2]


def test_request_retries_after_http_error(monkeypatch):
    """Ошибка HTTP-статуса на первой попытке повторяется."""
    responses = [
        _FakeResponse(status_code=500),
        _FakeResponse(payload={"ok": True}),
    ]
    sleeps = []

    def fake_get(*_args, **_kwargs):
        return responses.pop(0)

    monkeypatch.setattr(trade.requests, "get", fake_get)
    monkeypatch.setattr(trade.time, "sleep", sleeps.append)

    assert trade._request("GET", "https://example") == {"ok": True}
    assert sleeps == [2]


def test_price_for_query_reports_no_offers(monkeypatch):
    """Пустой поиск Trade даёт прежний ответ «нет предложений»."""
    calls = []

    def fake_request(method, url, body=None):
        calls.append((method, url, body))
        return {}

    monkeypatch.setattr(trade, "_request", fake_request)

    result = trade.price_for_query('{"q":1}', league="Test League")

    assert result == {"text": "нет предложений", "amount": "", "currency": "", "count": 0}
    assert calls == [("POST", f"{trade.BASE}/search/Test%20League", '{"q":1}')]


def test_price_for_query_returns_hidden_when_fetch_empty(monkeypatch):
    """Без ответа fetch цена скрыта."""
    calls = []
    responses = [{"id": "sid", "result": ["a", "b"]}, None]

    def fake_request(method, url, body=None):
        calls.append((method, url, body))
        return responses.pop(0)

    monkeypatch.setattr(trade, "_request", fake_request)
    monkeypatch.setattr(trade.time, "sleep", lambda _seconds: None)

    result = trade.price_for_query('{"q":1}', league="Test League")

    assert result == {"text": "цена скрыта", "amount": "", "currency": "", "count": 0}
    assert calls[1] == ("GET", f"{trade.BASE}/fetch/a,b?query=sid", None)


def test_price_for_query_returns_hidden_when_no_prices(monkeypatch):
    """Лоты без цены или валюты не считаются предложениями."""
    responses = [
        {"id": "sid", "result": ["a"]},
        {"result": [
            {"listing": {}},
            {"listing": {"price": {"amount": 10}}},
        ]},
    ]

    monkeypatch.setattr(trade, "_request", lambda *_args: responses.pop(0))
    monkeypatch.setattr(trade.time, "sleep", lambda _seconds: None)

    result = trade.price_for_query('{"q":1}', league="Test League")

    assert result == {"text": "цена скрыта", "amount": "", "currency": "", "count": 0}


def _price_listing(amount, currency, online):
    return {"listing": {
        "price": {"amount": amount, "currency": currency},
        "account": {"online": online},
    }}


def test_price_for_query_reports_online_median(monkeypatch):
    """Цена с онлайн-лота берётся из онлайновой медианы, count — все лоты."""
    responses = [
        {"id": "sid", "result": ["a", "b", "c"]},
        {"result": [
            _price_listing(10, "chaos", online=True),
            _price_listing(12, "chaos", online=True),
            _price_listing(14, "chaos", online=False),
        ]},
    ]

    monkeypatch.setattr(trade, "_request", lambda *_args: responses.pop(0))
    monkeypatch.setattr(trade.time, "sleep", lambda _seconds: None)

    result = trade.price_for_query('{"q":1}', league="Test League")

    assert result == {
        "text": "10 chaos",
        "amount": "10",
        "amount2": "",
        "currency": "chaos",
        "count": 3,
        "median": 12.0,
        "min": 10.0,
        "onlineMedian": 10.0,
        "url": trade.search_url("sid", league="Test League"),
        "searchId": "sid",
    }


def test_price_for_query_reports_min_when_spread_is_wide(monkeypatch):
    """Без онлайновых лотов и при разбросе от трёх раз цена — «от минимума»."""
    responses = [
        {"id": "sid", "result": ["a", "b", "c"]},
        {"result": [
            _price_listing(5, "chaos", online=False),
            _price_listing(20, "chaos", online=False),
            _price_listing(21, "chaos", online=False),
        ]},
    ]

    monkeypatch.setattr(trade, "_request", lambda *_args: responses.pop(0))
    monkeypatch.setattr(trade.time, "sleep", lambda _seconds: None)

    result = trade.price_for_query('{"q":1}', league="Test League")

    assert result["text"] == "от 5 chaos"
    assert result["amount"] == "от 5"
    assert result["amount2"] == ""
    assert result["median"] == 20.0
    assert result["min"] == 5.0
    assert result["onlineMedian"] is None


def test_price_for_query_reports_single_price(monkeypatch):
    """Один офлайн-лот без разброса даёт одну цену."""
    responses = [
        {"id": "sid", "result": ["a"]},
        {"result": [_price_listing(7, "chaos", online=False)]},
    ]

    monkeypatch.setattr(trade, "_request", lambda *_args: responses.pop(0))
    monkeypatch.setattr(trade.time, "sleep", lambda _seconds: None)

    result = trade.price_for_query('{"q":1}', league="Test League")

    assert result["text"] == "7 chaos"
    assert result["amount"] == "7"
    assert result["amount2"] == ""
    assert result["median"] == 7.0
    assert result["min"] == 7.0
    assert result["onlineMedian"] is None


def test_price_for_query_reports_range_when_spread_is_small(monkeypatch):
    """Без онлайновых лотов и при малом разбросе цена — диапазоном."""
    responses = [
        {"id": "sid", "result": ["a", "b"]},
        {"result": [
            _price_listing(10, "chaos", online=False),
            _price_listing(12, "chaos", online=False),
        ]},
    ]

    monkeypatch.setattr(trade, "_request", lambda *_args: responses.pop(0))
    monkeypatch.setattr(trade.time, "sleep", lambda _seconds: None)

    result = trade.price_for_query('{"q":1}', league="Test League")

    assert result["text"] == "10–12 chaos"
    assert result["amount"] == "10–12"
    assert result["amount2"] == ""
    assert result["median"] == 12.0
    assert result["min"] == 10.0
    assert result["onlineMedian"] is None


def test_price_for_query_reports_second_price_from_min(monkeypatch):
    """Минимум заметно ниже онлайновой медианы — он идёт второй ценой."""
    responses = [
        {"id": "sid", "result": ["a", "b", "c"]},
        {"result": [
            _price_listing(5, "chaos", online=False),
            _price_listing(10, "chaos", online=True),
            _price_listing(10, "chaos", online=True),
        ]},
    ]

    monkeypatch.setattr(trade, "_request", lambda *_args: responses.pop(0))
    monkeypatch.setattr(trade.time, "sleep", lambda _seconds: None)

    result = trade.price_for_query('{"q":1}', league="Test League")

    assert result["text"] == "10 chaos"
    assert result["amount"] == "10"
    assert result["amount2"] == "5"
    assert result["median"] == 10.0
    assert result["min"] == 5.0
    assert result["onlineMedian"] == 10.0


def test_price_for_query_chooses_most_common_currency(monkeypatch):
    """Валюта с наибольшим числом лотов определяет цену."""
    responses = [
        {"id": "sid", "result": ["a", "b", "c"]},
        {"result": [
            _price_listing(1, "divine", online=False),
            _price_listing(2, "divine", online=False),
            _price_listing(100, "chaos", online=False),
        ]},
    ]

    monkeypatch.setattr(trade, "_request", lambda *_args: responses.pop(0))
    monkeypatch.setattr(trade.time, "sleep", lambda _seconds: None)

    result = trade.price_for_query('{"q":1}', league="Test League")

    assert result["currency"] == "divine"
    assert result["text"] == "1–2 divine"
    assert result["count"] == 3


def test_price_for_query_does_not_read_config(monkeypatch):
    """Цена Trade не читает config: лига приходит параметром."""
    def forbidden(*_args, **_kwargs):
        raise AssertionError("market не должен читать config")

    monkeypatch.setattr(config, "load", forbidden)
    monkeypatch.setattr(config, "detect_pob", forbidden)
    monkeypatch.setattr(trade, "_request", lambda *_args: {})

    result = trade.price_for_query('{"q":1}', league="Test League")

    assert result == {"text": "нет предложений", "amount": "", "currency": "", "count": 0}


def test_trade_current_league_removed():
    """Лигу из настроек Trade больше не вычисляет."""
    assert not hasattr(trade, "current_league")


def test_legacy_trade_and_rates_modules_are_gone():
    """Старые corepy.trade и corepy.rates удалены."""
    assert importlib.util.find_spec("corepy.trade") is None
    assert importlib.util.find_spec("corepy.rates") is None
