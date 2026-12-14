"""Unit-тесты RatesService: курс Divine и лига без FastAPI, сети и реального PoB."""
import json
from types import SimpleNamespace

import pytest

# Сервис курса и лиги сценарного слоя.
from corepy.app.rates import RatesService

# Модули курса, трейда и путей, существующие до сценарного слоя.
from corepy.market import rates as market_rates
from corepy.market import trade as trademod
from corepy.store import paths


class FakeConfig:
    def __init__(self, cfg):
        self.cfg = cfg
        self.load_calls = 0

    def load(self):
        self.load_calls += 1
        return dict(self.cfg)


class FakeRates:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def get_rate(self, *, manual_rate, league, force=False):
        self.calls.append((manual_rate, league, force))
        return self.result


def _service(*, config=None, rates=None, default_league="Default League"):
    return RatesService(
        config=FakeConfig({}) if config is None else config,
        rates=FakeRates(0.0) if rates is None else rates,
        trade=SimpleNamespace(DEFAULT_LEAGUE=default_league),
    )


def test_divine_rate_uses_manual_rate_without_network(monkeypatch, tmp_path):
    """Ручной divineRate из настроек важнее сети и кэша."""
    (tmp_path / "config.json").write_text(
        json.dumps({"divineRate": 42.0, "league": "Test League"}), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    monkeypatch.setattr(market_rates, "_cache", {"rate": None, "saved": None, "source": None})

    def forbidden(*_args):
        raise AssertionError("сеть не должна вызываться")

    monkeypatch.setattr(market_rates, "fetch_rate", forbidden)

    assert RatesService().divine_rate() == 42.0


def test_divine_rate_passes_league_to_market(monkeypatch, tmp_path):
    """Экономика передаёт лигу из настроек в market.rates."""
    (tmp_path / "config.json").write_text(
        json.dumps({"league": "Test League"}), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    calls = []

    def fake_get_rate(*, manual_rate, league, force=False):
        calls.append((manual_rate, league, force))
        return 123.0

    monkeypatch.setattr(market_rates, "get_rate", fake_get_rate)

    assert RatesService().divine_rate() == 123.0
    assert len(calls) == 1
    assert calls[0][1] == "Test League"
    assert not calls[0][0]


def test_divine_rate_ignores_invalid_manual_rate(monkeypatch, tmp_path):
    """Нечисловой divineRate в настройках не ломает авто-курс."""
    (tmp_path / "config.json").write_text(
        json.dumps({"divineRate": "abc", "league": "Test League"}), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    calls = []

    def fake_get_rate(*, manual_rate, league, **_kwargs):
        calls.append((manual_rate, league))
        return 99.0

    monkeypatch.setattr(market_rates, "get_rate", fake_get_rate)

    assert RatesService().divine_rate() == 99.0
    assert calls == [(None, "Test League")]


def test_divine_rate_returns_zero_when_market_fails(monkeypatch, tmp_path):
    """Ошибка market.rates в экономике даёт прежний ноль."""
    (tmp_path / "config.json").write_text(
        json.dumps({"league": "Test League"}), encoding="utf-8"
    )
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))

    def boom(*_args, **_kwargs):
        raise RuntimeError("нет курса")

    monkeypatch.setattr(market_rates, "get_rate", boom)

    assert RatesService().divine_rate() == 0.0


def test_divine_rate_zero_manual_rate_uses_market(monkeypatch):
    """Нулевой divineRate не считается ручным курсом — берётся авто-курс."""
    calls = []

    def fake_get_rate(*, manual_rate, league, **_kwargs):
        calls.append((manual_rate, league))
        return 88.0

    monkeypatch.setattr(market_rates, "get_rate", fake_get_rate)

    assert RatesService().divine_rate(cfg={"divineRate": 0, "league": "Test League"}) == 88.0
    assert calls == [(None, "Test League")]


def test_divine_rate_without_league_uses_default(monkeypatch):
    """Без лиги в конфиге авто-курс получает лигу по умолчанию."""
    calls = []

    def fake_get_rate(*, manual_rate, league, **_kwargs):
        calls.append((manual_rate, league))
        return 77.0

    monkeypatch.setattr(market_rates, "get_rate", fake_get_rate)

    assert RatesService().divine_rate(cfg={"league": None}) == 77.0
    assert calls == [(None, trademod.DEFAULT_LEAGUE)]


def test_divine_rate_uses_passed_cfg_without_loading_config():
    config = FakeConfig({"divineRate": 5.0, "league": "Config League"})
    rates = FakeRates(123.0)
    service = _service(config=config, rates=rates)

    assert service.divine_rate(cfg={"league": "Passed League"}) == 123.0
    assert config.load_calls == 0
    assert rates.calls == [(None, "Passed League", False)]


def test_league_reads_league_from_config():
    config = FakeConfig({"league": "Test League"})
    service = _service(config=config)

    assert service.league() == "Test League"
    assert config.load_calls == 1


@pytest.mark.parametrize("cfg", [{}, {"league": None}])
def test_league_uses_default_when_league_missing_or_none(cfg):
    service = _service(config=FakeConfig(cfg))

    assert service.league() == "Default League"


def test_league_uses_passed_cfg_without_loading_config():
    config = FakeConfig({"league": "Из конфига"})
    service = _service(config=config)

    assert service.league(cfg={"league": "Переданная лига"}) == "Переданная лига"
    assert config.load_calls == 0


def test_rate_and_league_reads_config_once_and_returns_manual_rate():
    config = FakeConfig({"divineRate": 42.0, "league": "Test League"})
    rates = FakeRates(99.0)
    service = _service(config=config, rates=rates)

    rate, league = service.rate_and_league()

    assert (rate, league) == (42.0, "Test League")
    assert config.load_calls == 1
    assert rates.calls == []


def test_rate_and_league_uses_market_rate_and_config_league():
    config = FakeConfig({"league": "Test League"})
    rates = FakeRates(123.0)
    service = _service(config=config, rates=rates)

    rate, league = service.rate_and_league()

    assert (rate, league) == (123.0, "Test League")
    assert config.load_calls == 1
    assert rates.calls == [(None, "Test League", False)]


def test_rate_and_league_uses_passed_cfg_without_loading_config():
    config = FakeConfig({"league": "Из конфига", "divineRate": 10.0})
    rates = FakeRates(77.0)
    service = _service(config=config, rates=rates)

    rate, league = service.rate_and_league(cfg={"league": None})

    assert (rate, league) == (77.0, "Default League")
    assert config.load_calls == 0
    assert rates.calls == [(None, "Default League", False)]


def test_main_has_no_transitional_divine_rate():
    """Курс читает RatesService; переходной обёртки main._divine_rate больше нет."""
    from corepy import main as mainmod

    assert not hasattr(mainmod, "_divine_rate")


# ---------- статус курса ----------

STATUS_RESULT = {
    "rate": 137.5,
    "source": "poe2scout",
    "updatedAt": "2026-12-14T11:30:00",
}
UNAVAILABLE_STATUS = {"rate": 0, "source": "unavailable", "updatedAt": None}


class FakeRatesStatus(FakeRates):
    """Market-курс со status: запоминает manual_rate и не ходит в сеть."""

    def __init__(self, result):
        super().__init__(0.0)
        self.status_result = result
        self.status_calls = []

    def get_rate(self, *_args, **_kwargs):
        raise AssertionError("status не должен вызывать get_rate")

    def status(self, manual_rate=None):
        self.status_calls.append(manual_rate)
        return self.status_result


def _status_service(config, result=None):
    rates = FakeRatesStatus(STATUS_RESULT if result is None else result)
    trade = SimpleNamespace(DEFAULT_LEAGUE="Default League")
    return RatesService(config=config, rates=rates, trade=trade), rates


@pytest.mark.parametrize(
    ("cfg", "expected_manual"),
    [
        pytest.param({}, None, id="missing"),
        pytest.param({"divineRate": None}, None, id="null"),
        pytest.param({"divineRate": 0}, None, id="zero"),
        pytest.param({"divineRate": -5.0}, None, id="negative"),
        pytest.param({"divineRate": "abc"}, None, id="non-numeric-string"),
        pytest.param({"divineRate": {"bad": 1}}, None, id="non-numeric-type"),
        pytest.param({"divineRate": 42}, 42.0, id="integer"),
        pytest.param({"divineRate": "42.5"}, 42.5, id="numeric-string"),
    ],
)
def test_status_passes_manual_rate_from_passed_cfg(cfg, expected_manual):
    """Ручной divineRate уходит в market.rates.status; пустое и нечисловое — None."""
    config = FakeConfig({"divineRate": 999})
    service, rates = _status_service(config)

    result = service.status(cfg=cfg)

    assert result == STATUS_RESULT
    assert config.load_calls == 0
    assert rates.status_calls == [expected_manual]


def test_status_loads_config_once_and_returns_market_status_as_is():
    """Без cfg настройки читаются один раз, словарь market.rates.status — как есть."""
    config = FakeConfig({"divineRate": 42})
    service, rates = _status_service(config)

    result = service.status()

    assert result is rates.status_result
    assert set(result) == {"rate", "source", "updatedAt"}
    assert config.load_calls == 1
    assert rates.status_calls == [42.0]


def test_status_returns_unavailable_without_manual_rate():
    """Пустой конфиг передаёт manual_rate=None и не переупаковывает unavailable."""
    service, rates = _status_service(FakeConfig({}), result=UNAVAILABLE_STATUS)

    result = service.status()

    assert result is UNAVAILABLE_STATUS
    assert rates.status_calls == [None]


def test_status_does_not_call_other_rate_methods_or_network(monkeypatch):
    """status не зовёт divine_rate/get_rate/league/rate_and_league и сеть."""
    service, rates = _status_service(FakeConfig({"divineRate": 42}))

    def forbidden(*_args, **_kwargs):
        raise AssertionError("status не должен вызывать другие методы курса и сеть")

    for name in ("divine_rate", "league", "rate_and_league"):
        monkeypatch.setattr(service, name, forbidden)
    monkeypatch.setattr(market_rates, "get_rate", forbidden)
    monkeypatch.setattr(market_rates, "fetch_rate", forbidden)
    monkeypatch.setattr(market_rates.requests, "get", forbidden)
    monkeypatch.setattr(market_rates.requests, "post", forbidden)

    result = service.status()

    assert result is rates.status_result
    assert rates.status_calls == [42.0]


def test_rates_service_constructor_accepts_config_rates_and_trade():
    """Конструктор RatesService по-прежнему принимает config, rates и trade."""
    config = FakeConfig({})
    rates = FakeRatesStatus(STATUS_RESULT)
    trade = SimpleNamespace(DEFAULT_LEAGUE="Default League")

    service = RatesService(config=config, rates=rates, trade=trade)

    assert service.league() == "Default League"
    assert config.load_calls == 1
