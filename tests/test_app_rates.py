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


def test_main_transitional_divine_rate_delegates_to_rates_service(monkeypatch):
    """Переходная обёртка main._divine_rate зовёт ctx.rates, пока маршруты не перенесены."""
    from corepy import main as mainmod

    calls = []

    def fake_divine_rate(cfg=None):
        calls.append(cfg)
        return 77.0

    monkeypatch.setattr(mainmod.ctx.rates, "divine_rate", fake_divine_rate)

    assert mainmod._divine_rate({"league": "Test League"}) == 77.0
    assert mainmod._divine_rate() == 77.0
    assert calls == [{"league": "Test League"}, None]
