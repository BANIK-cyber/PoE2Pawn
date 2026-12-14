"""Golden-снимки курса Divine: ручной → кэш 2 ч → сеть → 0 и status().

Время заморожено через подмену datetime в модуле rates; файлы кэша
пишутся во временный WRITABLE, сеть подменяется на месте.
Ожидаемые результаты и полные файлы лежат в
tests/fixtures/golden_formats/rates_golden.json и divine-rate.json.
"""
import json
from datetime import datetime
from pathlib import Path

import pytest

from corepy.store import config, paths

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "golden_formats"
FIXED_NOW = datetime(2026, 12, 14, 12, 0, 0)

from corepy.market import rates  # noqa: E402


class _FrozenDateTime(datetime):
    """datetime с замороженным now(), чтобы savedAt кэша совпадал со снимком."""

    @classmethod
    def now(cls):
        return FIXED_NOW


def _golden():
    return json.loads((FIXTURES / "rates_golden.json").read_text(encoding="utf-8"))


def _network_forbidden(*_args, **_kwargs):
    raise AssertionError("сеть не должна вызываться")


@pytest.fixture(autouse=True)
def _frozen_rate_time(monkeypatch):
    """Курс читает настоящее время только для срока кэша — фиксируем его."""
    monkeypatch.setattr(rates, "datetime", _FrozenDateTime)


@pytest.fixture
def writable(monkeypatch, tmp_path):
    """Временный WRITABLE: кэш и config.json не трогают data/ оператора."""
    target = tmp_path / "writable"
    (target / "data").mkdir(parents=True)
    monkeypatch.setattr(paths, "WRITABLE", str(target))
    monkeypatch.setattr(rates, "_cache", {"rate": None, "saved": None, "source": None})
    return target


def test_manual_rate_wins_over_cache_and_network(monkeypatch, writable):
    """Ручной курс, переданный параметром, важнее свежего кэша и сети."""
    golden = _golden()
    (writable / "data" / "divine-rate.json").write_text(
        (FIXTURES / "divine-rate.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setattr(rates, "fetch_rate", _network_forbidden)

    assert rates.get_rate(manual_rate=golden["manual_rate"], league="Test League") == golden["get_rate_manual"]
    assert rates.status(manual_rate=golden["manual_rate"]) == golden["status_manual"]


def test_fresh_cache_is_used_without_network(monkeypatch, writable):
    """Свежий кэш divine-rate.json отдаёт курс и источник без запросов в сеть."""
    golden = _golden()
    (writable / "data" / "divine-rate.json").write_text(
        (FIXTURES / "divine-rate.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setattr(rates, "fetch_rate", _network_forbidden)

    assert rates.get_rate(manual_rate=None, league="Test League") == golden["get_rate_cache"]
    assert rates.status() == golden["status_cache"]


def test_cache_without_source_status_is_unavailable(monkeypatch, writable):
    """Если в старом кэше нет source, get_rate по-прежнему берёт курс, а status — unavailable."""
    golden = _golden()
    (writable / "data" / "divine-rate.json").write_text(
        json.dumps(golden["cache_without_source"]), encoding="utf-8"
    )
    monkeypatch.setattr(rates, "fetch_rate", _network_forbidden)

    assert rates.get_rate(manual_rate=None, league="Test League") == golden["get_rate_cache_without_source"]
    assert rates.status() == golden["status_cache_without_source"]


def test_stale_cache_is_fetched_and_rewritten(monkeypatch, writable):
    """Кэш старше 2 часов не используется: курс берётся из сети и пишется в файл."""
    golden = _golden()
    cache_path = writable / "data" / "divine-rate.json"
    cache_path.write_text(json.dumps(golden["stale_cache"]), encoding="utf-8")

    def fake_fetch(*_args):
        return golden["stale_fetch"]["rate"], golden["stale_fetch"]["source"]

    monkeypatch.setattr(rates, "fetch_rate", fake_fetch)

    assert rates.get_rate(manual_rate=None, league="Test League") == golden["stale_fetch"]["rate"]
    assert cache_path.read_text(encoding="utf-8") == json.dumps(golden["stale_rewritten"])
    assert rates.status() == golden["status_after_stale_refresh"]


def test_broken_cache_is_fetched_and_rewritten(monkeypatch, writable):
    """Битый divine-rate.json игнорируется, курс снова добывается и сохраняется."""
    golden = _golden()
    cache_path = writable / "data" / "divine-rate.json"
    cache_path.write_text(golden["broken_cache_text"], encoding="utf-8")

    def fake_fetch(*_args):
        return golden["broken_fetch"]["rate"], golden["broken_fetch"]["source"]

    monkeypatch.setattr(rates, "fetch_rate", fake_fetch)

    assert rates.get_rate(manual_rate=None, league="Test League") == golden["broken_fetch"]["rate"]
    assert cache_path.read_text(encoding="utf-8") == json.dumps(golden["broken_rewritten"])
    assert rates.status() == golden["status_after_broken_refresh"]


def test_network_error_gives_zero_and_unavailable_status(monkeypatch, writable):
    """Ошибка сети без кэша даёт честный 0, status — unavailable."""
    golden = _golden()
    assert not (writable / "data" / "divine-rate.json").exists()

    def failing_fetch(*_args):
        raise RuntimeError("сеть недоступна")

    monkeypatch.setattr(rates, "fetch_rate", failing_fetch)

    assert rates.get_rate(manual_rate=None, league="Test League") == golden["get_rate_unavailable"]
    assert rates.status() == golden["status_unavailable"]


def test_no_source_found_gives_zero(monkeypatch, writable):
    """Источники не нашли курс — get_rate возвращает 0."""
    golden = _golden()

    def no_rate(*_args):
        return golden["fetch_rate_none"]["rate"], golden["fetch_rate_none"]["source"]

    monkeypatch.setattr(rates, "fetch_rate", no_rate)

    assert rates.get_rate(manual_rate=None, league="Test League") == golden["get_rate_unavailable"]
    assert not (writable / "data" / "divine-rate.json").exists()


def test_stale_cache_with_network_error_gives_zero(monkeypatch, writable):
    """Устаревший кэш не спасает от ошибки сети: честный 0."""
    golden = _golden()
    (writable / "data" / "divine-rate.json").write_text(
        json.dumps(golden["stale_cache"]), encoding="utf-8"
    )

    def failing_fetch(*_args):
        raise RuntimeError("сеть недоступна")

    monkeypatch.setattr(rates, "fetch_rate", failing_fetch)

    assert rates.get_rate(manual_rate=None, league="Test League") == golden["get_rate_unavailable"]
    assert rates.status() == golden["status_unavailable"]


def test_status_never_calls_network(monkeypatch, writable):
    """status() читает только кэш и не обращается к сети."""
    golden = _golden()
    monkeypatch.setattr(rates, "fetch_rate", _network_forbidden)

    assert rates.status() == golden["status_unavailable"]  # кэша нет

    cache_path = writable / "data" / "divine-rate.json"
    cache_path.write_text(json.dumps(golden["stale_cache"]), encoding="utf-8")
    assert rates.status() == golden["status_unavailable"]  # кэш устарел

    cache_path.write_text(golden["broken_cache_text"], encoding="utf-8")
    assert rates.status() == golden["status_unavailable"]  # кэш битый


def test_rates_do_not_read_config(monkeypatch, writable):
    """Курс берёт ручной курс и лигу параметрами и не читает config."""
    golden = _golden()

    def forbidden(*_args, **_kwargs):
        raise AssertionError("market не должен читать config")

    monkeypatch.setattr(config, "load", forbidden)
    monkeypatch.setattr(config, "detect_pob", forbidden)
    monkeypatch.setattr(rates, "fetch_rate", _network_forbidden)

    assert rates.get_rate(manual_rate=golden["manual_rate"], league="Test League") == golden["get_rate_manual"]
    assert rates.status(manual_rate=golden["manual_rate"]) == golden["status_manual"]
    assert rates.status(manual_rate=None) == golden["status_unavailable"]
    assert not (writable / "data" / "divine-rate.json").exists()


def test_fetch_rate_prefers_trade_exchange(monkeypatch):
    """Первый источник — биржа Trade; при успехе poe2scout не спрашивается."""
    golden = _golden()
    calls = []

    def fake_trade(*_args):
        calls.append("trade")
        return golden["fetch_rate_trade"]["rate"]

    def fake_scout(*_args):
        calls.append("scout")
        return golden["fetch_rate_scout"]["rate"]

    monkeypatch.setattr(rates, "_fetch_trade", fake_trade)
    monkeypatch.setattr(rates, "_fetch_scout", fake_scout)

    assert rates.fetch_rate("Test League") == (
        golden["fetch_rate_trade"]["rate"],
        golden["fetch_rate_trade"]["source"],
    )
    assert calls == ["trade"]


def test_fetch_rate_falls_back_to_scout_after_trade_error(monkeypatch):
    """Ошибка Trade Exchange не мешает запасному источнику poe2scout."""
    golden = _golden()

    def failing_trade(*_args):
        raise RuntimeError("trade недоступен")

    def fake_scout(*_args):
        return golden["fetch_rate_scout"]["rate"]

    monkeypatch.setattr(rates, "_fetch_trade", failing_trade)
    monkeypatch.setattr(rates, "_fetch_scout", fake_scout)

    assert rates.fetch_rate("Test League") == (
        golden["fetch_rate_scout"]["rate"],
        golden["fetch_rate_scout"]["source"],
    )


def test_fetch_rate_skips_zero_trade_rate(monkeypatch):
    """Нулевой курс Trade не считается успехом, берётся poe2scout."""
    golden = _golden()

    def zero_trade(*_args):
        return 0

    def fake_scout(*_args):
        return golden["fetch_rate_scout"]["rate"]

    monkeypatch.setattr(rates, "_fetch_trade", zero_trade)
    monkeypatch.setattr(rates, "_fetch_scout", fake_scout)

    assert rates.fetch_rate("Test League") == (
        golden["fetch_rate_scout"]["rate"],
        golden["fetch_rate_scout"]["source"],
    )


def test_fetch_rate_returns_none_when_all_sources_fail(monkeypatch):
    """Если оба источника упали, fetch_rate возвращает (None, None)."""
    golden = _golden()

    def failing(*_args):
        raise RuntimeError("сеть недоступна")

    monkeypatch.setattr(rates, "_fetch_trade", failing)
    monkeypatch.setattr(rates, "_fetch_scout", failing)

    assert rates.fetch_rate("Test League") == (
        golden["fetch_rate_none"]["rate"],
        golden["fetch_rate_none"]["source"],
    )
