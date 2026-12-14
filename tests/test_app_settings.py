"""Unit-тесты SettingsService: настройки и диагностика PoB без FastAPI и сети."""
from types import SimpleNamespace

import pytest

# Сервис настроек сценарного слоя.
from corepy.app.settings import SettingsService

# Движок PoB, существующий до сценарного слоя.
from corepy.engine import pob as pobmod


class FakeConfig:
    def __init__(self, cfg=None, detected=None, effective=None):
        self.cfg = {} if cfg is None else dict(cfg)
        self.detected = detected
        self.effective = effective
        self.saved_changes = []
        self.detect_calls = 0
        self.effective_calls = 0

    def load(self):
        return dict(self.cfg)

    def detect_pob(self):
        self.detect_calls += 1
        return self.detected

    def effective_pob_path(self):
        self.effective_calls += 1
        return self.effective

    def save(self, changes):
        self.saved_changes.append(dict(changes))
        for key, value in changes.items():
            if value is None:
                self.cfg.pop(key, None)
            else:
                self.cfg[key] = value
        return dict(self.cfg)


class FakeEngine:
    def __init__(self, available=True, error=None, configured="/old/pob"):
        self.is_available = available
        self.error = error
        self.configured = configured
        self.available_calls = 0
        self.configured_calls = 0

    def available(self):
        self.available_calls += 1
        return self.is_available

    def configured_path(self):
        self.configured_calls += 1
        return self.configured


class FakeLog:
    def __init__(self):
        self.lines = []

    def log(self, message):
        self.lines.append(message)


def _service(*, config=None, engine=None, applog=None):
    return SettingsService(
        config=FakeConfig() if config is None else config,
        engine=FakeEngine() if engine is None else engine,
        applog=FakeLog() if applog is None else applog,
    )


def test_get_returns_all_settings_fields_from_config_and_engine():
    config = FakeConfig(
        cfg={
            "pobPath": "/pob",
            "league": "Test League",
            "divineRate": 12.5,
            "buildPath": "/builds/current.xml",
        },
        detected="/detected/pob",
        effective="/effective/pob",
    )
    engine = FakeEngine(available=True, error=None)
    service = _service(config=config, engine=engine)

    settings = service.get()

    assert settings == {
        "ok": True,
        "pobPath": "/pob",
        "detectedPob": "/detected/pob",
        "effectivePob": "/effective/pob",
        "league": "Test League",
        "divineRate": 12.5,
        "pobAvailable": True,
        "pobError": None,
        "buildPath": "/builds/current.xml",
    }
    assert config.detect_calls == 1
    assert config.effective_calls == 1
    assert engine.available_calls == 1


def test_get_defaults_empty_config_fields():
    config = FakeConfig(cfg={}, detected=None, effective=None)
    engine = FakeEngine(available=False, error="Path of Building не найден")
    service = _service(config=config, engine=engine)

    settings = service.get()

    assert settings == {
        "ok": True,
        "pobPath": None,
        "detectedPob": None,
        "effectivePob": None,
        "league": None,
        "divineRate": 0,
        "pobAvailable": False,
        "pobError": "Path of Building не найден",
        "buildPath": None,
    }


def test_get_reads_pob_error_from_engine_module_dependency(monkeypatch):
    monkeypatch.setattr(pobmod, "available", lambda: False)
    monkeypatch.setattr(
        pobmod,
        "engine",
        SimpleNamespace(error="Path of Building не найден", available=lambda: False),
    )
    config = FakeConfig(cfg={}, detected=None, effective=None)
    service = _service(config=config, engine=pobmod)

    settings = service.get()

    assert settings["pobAvailable"] is False
    assert settings["pobError"] == "Path of Building не найден"


def test_update_saves_given_fields_and_logs_settings():
    config = FakeConfig(
        cfg={
            "pobPath": "/old",
            "league": "Old League",
            "buildPath": "/builds/current.xml",
        },
        effective="/effective/pob",
    )
    engine = FakeEngine(configured="/old")
    log = FakeLog()
    service = _service(config=config, engine=engine, applog=log)

    result = service.update(pob_path="/new", league="New League", divine_rate=12.5)

    assert config.saved_changes == [
        {"pobPath": "/new", "league": "New League", "divineRate": 12.5}
    ]
    assert engine.configured_calls == 1
    assert log.lines == ["настройки: pobPath=/new league=New League"]
    assert result == {
        "ok": True,
        "pobPath": "/new",
        "league": "New League",
        "restart": True,
        "effectivePob": "/effective/pob",
    }


def test_update_ignores_none_fields():
    config = FakeConfig(cfg={"pobPath": "/old", "league": "Old League", "divineRate": 5.0})
    engine = FakeEngine(configured="/old")
    log = FakeLog()
    service = _service(config=config, engine=engine, applog=log)

    result = service.update(league="New League")

    assert config.saved_changes == [{"league": "New League"}]
    assert log.lines == ["настройки: pobPath=/old league=New League"]
    assert result == {
        "ok": True,
        "pobPath": "/old",
        "league": "New League",
        "restart": False,
        "effectivePob": None,
    }


def test_update_empty_pob_path_saves_none_and_does_not_restart():
    config = FakeConfig(cfg={"pobPath": "/old", "league": "Old League"})
    engine = FakeEngine(configured="/old")
    log = FakeLog()
    service = _service(config=config, engine=engine, applog=log)

    result = service.update(pob_path="")

    assert config.saved_changes == [{"pobPath": None}]
    assert config.cfg == {"league": "Old League"}
    assert log.lines == ["настройки: pobPath=None league=Old League"]
    assert result == {
        "ok": True,
        "pobPath": None,
        "league": "Old League",
        "restart": False,
        "effectivePob": None,
    }


def test_update_same_pob_path_does_not_restart():
    config = FakeConfig(cfg={"pobPath": "/same", "league": "Old League"})
    engine = FakeEngine(configured="/same")
    service = _service(config=config, engine=engine)

    result = service.update(pob_path="/same")

    assert config.saved_changes == [{"pobPath": "/same"}]
    assert result["restart"] is False
    assert result["pobPath"] == "/same"


def test_update_without_changes_saves_empty_changes_and_logs():
    config = FakeConfig(cfg={"pobPath": "/old", "league": "Old League"})
    engine = FakeEngine(configured="/old")
    log = FakeLog()
    service = _service(config=config, engine=engine, applog=log)

    result = service.update()

    assert config.saved_changes == [{}]
    assert engine.configured_calls == 1
    assert log.lines == ["настройки: pobPath=/old league=Old League"]
    assert result == {
        "ok": True,
        "pobPath": "/old",
        "league": "Old League",
        "restart": False,
        "effectivePob": None,
    }


def test_update_explicit_none_pob_path_discards_without_set_flag():
    config = FakeConfig(cfg={"pobPath": "/old", "league": "Old League"})
    engine = FakeEngine(configured="/old")
    log = FakeLog()
    service = _service(config=config, engine=engine, applog=log)

    result = service.update(pob_path=None)

    assert config.saved_changes == [{}]
    assert engine.configured_calls == 1
    assert log.lines == ["настройки: pobPath=/old league=Old League"]
    assert result == {
        "ok": True,
        "pobPath": "/old",
        "league": "Old League",
        "restart": False,
        "effectivePob": None,
    }


@pytest.mark.parametrize("pob_path", [None, ""], ids=["null", "empty"])
def test_update_pob_path_set_discards_pob_path_and_does_not_restart(pob_path):
    config = FakeConfig(cfg={"pobPath": "/old", "league": "Old League"})
    engine = FakeEngine(configured="/old")
    log = FakeLog()
    service = _service(config=config, engine=engine, applog=log)

    result = service.update(pob_path=pob_path, pob_path_set=True)

    assert config.saved_changes == [{"pobPath": None}]
    assert config.cfg == {"league": "Old League"}
    assert engine.configured_calls == 1
    assert log.lines == ["настройки: pobPath=None league=Old League"]
    assert result == {
        "ok": True,
        "pobPath": None,
        "league": "Old League",
        "restart": False,
        "effectivePob": None,
    }


def test_update_pob_path_set_saves_new_path_and_restarts():
    config = FakeConfig(cfg={"pobPath": "/old", "league": "Old League"})
    engine = FakeEngine(configured="/old")
    log = FakeLog()
    service = _service(config=config, engine=engine, applog=log)

    result = service.update(pob_path="/new", pob_path_set=True)

    assert config.saved_changes == [{"pobPath": "/new"}]
    assert config.cfg == {"pobPath": "/new", "league": "Old League"}
    assert engine.configured_calls == 1
    assert log.lines == ["настройки: pobPath=/new league=Old League"]
    assert result == {
        "ok": True,
        "pobPath": "/new",
        "league": "Old League",
        "restart": True,
        "effectivePob": None,
    }


def test_update_pob_path_set_with_league_discards_pob_path_and_saves_league():
    config = FakeConfig(
        cfg={"pobPath": "/old", "league": "Old League", "divineRate": 5.0}
    )
    engine = FakeEngine(configured="/old")
    log = FakeLog()
    service = _service(config=config, engine=engine, applog=log)

    result = service.update(league="New League", pob_path_set=True)

    assert config.saved_changes == [{"pobPath": None, "league": "New League"}]
    assert config.cfg == {"league": "New League", "divineRate": 5.0}
    assert engine.configured_calls == 1
    assert log.lines == ["настройки: pobPath=None league=New League"]
    assert result == {
        "ok": True,
        "pobPath": None,
        "league": "New League",
        "restart": False,
        "effectivePob": None,
    }
