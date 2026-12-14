"""Unit-тесты BuildSession и create_context: без FastAPI, сети и реального PoB."""
import os

import pytest

# Сервисы и контекст сценарного слоя.
from corepy.app.cache import HeavyCache
from corepy.app.context import AppContext, create_context
from corepy.app.rates import RatesService
from corepy.app.session import BuildSession
from corepy.app.settings import SettingsService

# Модули проекта, существующие до сценарного слоя.
from corepy.calc import dev, parser
from corepy.engine import pob as pobmod
from corepy.store import applied as appliedmod
from corepy.store import config as configmod


class FakeConfig:
    def __init__(self, cfg=None):
        self.cfg = {} if cfg is None else cfg
        self.load_calls = 0

    def load(self):
        self.load_calls += 1
        return dict(self.cfg)


class FakeBuildmod:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.paths = []

    def load_build(self, path):
        self.paths.append(path)
        if self.error is not None:
            raise self.error
        if self.result is not None:
            return self.result
        return {"path": path, "stats": {}, "slots": {}}


class FakeAppliedStore:
    def __init__(self, entries=None):
        self.entries = [] if entries is None else entries
        self.load_calls = 0

    def load(self):
        self.load_calls += 1
        return self.entries


class FakeCalcApplied:
    def __init__(self, effective="<effective/>", stats=None):
        self.effective = effective
        self.stats = {"Life": 123.0} if stats is None else stats
        self.effective_calls = []
        self.stats_calls = []

    def effective_xml(self, xml_text, entries, equip):
        self.effective_calls.append((xml_text, entries, equip))
        return self.effective

    def stats_from_pob(self, calc):
        self.stats_calls.append(calc)
        return dict(self.stats)


class FakeParser:
    def __init__(self, items=None):
        self.items = {} if items is None else items
        self.calls = []
        self.clear_calls = 0

    def parse_item(self, text):
        self.calls.append(text)
        item = self.items.get(text)
        return None if item is None else dict(item)

    def clear_cache(self):
        self.clear_calls += 1


class FakeEngine:
    def __init__(self, calc=None, calc_error=None):
        self.calc = {"life": 100.0, "ehp": 500.0} if calc is None else calc
        self.calc_error = calc_error
        self.error = None
        self.available_calls = 0
        self.equip_calls = []
        self.calc_calls = []
        self.cache_clears = 0

    def equip(self, xml_text, item_text, slot_name):
        self.equip_calls.append((xml_text, item_text, slot_name))
        return f"<equipped {slot_name}/>"

    def calc_xml(self, xml_text, want_groups=True):
        self.calc_calls.append((xml_text, want_groups))
        if self.calc_error is not None:
            raise self.calc_error
        return dict(self.calc)

    def cache_clear(self):
        self.cache_clears += 1

    def available(self):
        self.available_calls += 1
        return True

    def configured_path(self):
        return None


class FakeCache:
    def __init__(self):
        self.clear_calls = 0

    def clear(self):
        self.clear_calls += 1


def _make_session(*, engine=None, cache=None, config=None, applied_store=None,
                  applied_xml=None, buildmod=None, parser=None):
    return BuildSession(
        engine=FakeEngine() if engine is None else engine,
        cache=FakeCache() if cache is None else cache,
        config=FakeConfig() if config is None else config,
        applied_store=FakeAppliedStore() if applied_store is None else applied_store,
        applied_xml=FakeCalcApplied() if applied_xml is None else applied_xml,
        buildmod=FakeBuildmod() if buildmod is None else buildmod,
        parser=FakeParser() if parser is None else parser,
    )


def test_current_path_returns_configured_build_path():
    config = FakeConfig({"buildPath": "/builds/current.xml"})
    session = _make_session(config=config)

    assert session.current_path() == "/builds/current.xml"
    assert config.load_calls == 1


def test_current_path_returns_none_without_build_path():
    session = _make_session(config=FakeConfig({}))

    assert session.current_path() is None


def test_load_build_returns_none_without_build_path():
    buildmod = FakeBuildmod()
    session = _make_session(buildmod=buildmod, config=FakeConfig({}))

    assert session.load_build() is None
    assert buildmod.paths == []


def test_load_build_returns_none_when_file_missing(tmp_path):
    buildmod = FakeBuildmod()
    path = tmp_path / "missing.xml"
    session = _make_session(
        buildmod=buildmod,
        config=FakeConfig({"buildPath": str(path)}),
    )

    assert session.load_build() is None
    assert buildmod.paths == []


def test_load_build_loads_existing_file(tmp_path):
    path = tmp_path / "current.xml"
    path.write_text("<PathOfBuilding/>", encoding="utf-8")
    result = {
        "path": str(path),
        "class": "Witch",
        "stats": {"Life": 1.0},
        "slots": {},
    }
    buildmod = FakeBuildmod(result=result)
    session = _make_session(
        buildmod=buildmod,
        config=FakeConfig({"buildPath": str(path)}),
    )

    assert session.load_build() == result
    assert buildmod.paths == [str(path)]


def test_load_build_propagates_load_error(tmp_path):
    path = tmp_path / "current.xml"
    path.write_text("<PathOfBuilding/>", encoding="utf-8")
    buildmod = FakeBuildmod(error=RuntimeError("битый XML"))
    session = _make_session(
        buildmod=buildmod,
        config=FakeConfig({"buildPath": str(path)}),
    )

    with pytest.raises(RuntimeError, match="битый XML"):
        session.load_build()


def test_load_effective_without_build_returns_none_triple():
    engine = FakeEngine()
    applied_xml = FakeCalcApplied()
    session = _make_session(
        engine=engine,
        config=FakeConfig({}),
        applied_store=FakeAppliedStore([{"slot": "Helmet", "item": "HELM"}]),
        applied_xml=applied_xml,
    )

    assert session.load_effective() == (None, None, None)
    assert engine.calc_calls == []
    assert engine.equip_calls == []
    assert applied_xml.effective_calls == []


def test_load_effective_without_applied_returns_build_and_xml(tmp_path):
    path = tmp_path / "current.xml"
    xml_text = '<PathOfBuilding><Build level="84"/></PathOfBuilding>'
    path.write_text(xml_text, encoding="utf-8")
    engine = FakeEngine()
    applied_xml = FakeCalcApplied()
    result = {
        "path": str(path),
        "class": "Witch",
        "stats": {"Life": 1.0},
        "slots": {"Helmet": {"name": "Helm"}},
    }
    session = _make_session(
        engine=engine,
        config=FakeConfig({"buildPath": str(path)}),
        applied_store=FakeAppliedStore([]),
        applied_xml=applied_xml,
        buildmod=FakeBuildmod(result=result),
    )

    build, effective_xml_text, calc = session.load_effective()

    assert build == result
    assert effective_xml_text == xml_text
    assert calc is None
    assert engine.equip_calls == []
    assert engine.calc_calls == []
    assert applied_xml.effective_calls == []


def test_load_effective_with_applied_equips_recalculates_stats_and_slots(tmp_path):
    path = tmp_path / "current.xml"
    xml_text = "<PathOfBuilding/>"
    path.write_text(xml_text, encoding="utf-8")
    engine = FakeEngine()
    applied_xml = FakeCalcApplied(
        effective="<effective/>",
        stats={"Life": 123.0, "FireResist": 75.0},
    )
    parser_fake = FakeParser({"RING": {"name": "Test Ring", "slot": "Ring"}, "HELM": None})
    result = {
        "path": str(path),
        "class": "Witch",
        "stats": {"Life": 1.0, "EnergyShield": 5.0},
        "slots": {"Ring 1": {"name": "Old Ring"}},
    }
    entries = [
        {"slot": "Ring 2", "item": "RING", "name": "Test Ring"},
        {"slot": "Helmet", "item": "HELM", "name": "Broken Helm"},
        {"item": "RING", "name": "Без слота"},
        {"slot": "Gloves"},
    ]
    buildmod = FakeBuildmod(result=result)
    session = _make_session(
        engine=engine,
        config=FakeConfig({"buildPath": str(path)}),
        applied_store=FakeAppliedStore(entries),
        applied_xml=applied_xml,
        buildmod=buildmod,
        parser=parser_fake,
    )

    build, effective_xml_text, calc = session.load_effective()

    assert effective_xml_text == "<effective/>"
    assert calc == {"life": 100.0, "ehp": 500.0}
    assert engine.calc_calls == [("<effective/>", True)]
    assert applied_xml.effective_calls == [(xml_text, entries, engine.equip)]
    assert applied_xml.stats_calls == [{"life": 100.0, "ehp": 500.0}]
    assert parser_fake.calls == ["RING", "HELM", ""]
    assert build["stats"] == {
        "Life": 123.0,
        "EnergyShield": 5.0,
        "FireResist": 75.0,
    }
    assert build["slots"] == {
        "Ring 1": {"name": "Old Ring"},
        "Ring 2": {"name": "Test Ring", "slot": "Ring", "pobSlot": "Ring 2"},
    }
    assert buildmod.result["stats"] == {"Life": 1.0, "EnergyShield": 5.0}
    assert buildmod.result["slots"] == {"Ring 1": {"name": "Old Ring"}}


def test_load_effective_propagates_calc_error(tmp_path):
    path = tmp_path / "current.xml"
    path.write_text("<PathOfBuilding/>", encoding="utf-8")
    engine = FakeEngine(calc_error=RuntimeError("PoB упал"))
    session = _make_session(
        engine=engine,
        config=FakeConfig({"buildPath": str(path)}),
        applied_store=FakeAppliedStore([{"slot": "Helmet", "item": "HELM"}]),
        applied_xml=FakeCalcApplied(),
        buildmod=FakeBuildmod(result={"path": str(path), "stats": {}, "slots": {}}),
    )

    with pytest.raises(RuntimeError, match="PoB упал"):
        session.load_effective()


def test_cache_key_is_none_without_build():
    applied_store = FakeAppliedStore([{"slot": "Ring 2", "item": "RING"}])
    session = _make_session(config=FakeConfig({}), applied_store=applied_store)

    assert session.cache_key("dev") is None


def test_cache_key_is_none_on_os_error(tmp_path, monkeypatch):
    missing = tmp_path / "missing.xml"
    session = _make_session(config=FakeConfig({"buildPath": str(missing)}))
    monkeypatch.setattr(session, "load_build", lambda: {"path": str(missing)})

    assert session.cache_key("dev") is None


def test_cache_key_is_stable_and_depends_on_name(tmp_path):
    path = tmp_path / "build.xml"
    path.write_text("<PathOfBuilding/>", encoding="utf-8")
    session = _make_session(config=FakeConfig({"buildPath": str(path)}))

    first = session.cache_key("dev")
    second = session.cache_key("dev")
    other = session.cache_key("doctor")

    assert isinstance(first, tuple)
    assert first == second
    assert other != first


def test_cache_key_changes_with_build_path(tmp_path):
    first_path = tmp_path / "first.xml"
    second_path = tmp_path / "second.xml"
    for path in (first_path, second_path):
        path.write_text("<PathOfBuilding/>", encoding="utf-8")
        os.utime(path, (1_700_000_000, 1_700_000_000))
    first = _make_session(config=FakeConfig({"buildPath": str(first_path)}))
    second = _make_session(config=FakeConfig({"buildPath": str(second_path)}))

    assert first.cache_key("dev") != second.cache_key("dev")


def test_cache_key_changes_with_mtime_and_size(tmp_path):
    path = tmp_path / "build.xml"
    path.write_text("a", encoding="utf-8")
    os.utime(path, (1_700_000_000, 1_700_000_000))
    session = _make_session(config=FakeConfig({"buildPath": str(path)}))

    baseline = session.cache_key("dev")

    path.write_text("bb", encoding="utf-8")
    os.utime(path, (1_700_000_000, 1_700_000_000))
    bigger = session.cache_key("dev")

    path.write_text("bb", encoding="utf-8")
    os.utime(path, (1_700_000_100, 1_700_000_100))
    moved = session.cache_key("dev")

    assert baseline is not None
    assert baseline != bigger
    assert bigger != moved


def test_cache_key_changes_with_applied_content(tmp_path):
    path = tmp_path / "build.xml"
    path.write_text("<PathOfBuilding/>", encoding="utf-8")
    applied_store = FakeAppliedStore([])
    session = _make_session(
        config=FakeConfig({"buildPath": str(path)}),
        applied_store=applied_store,
    )

    without = session.cache_key("dev")
    applied_store.entries = [{"slot": "Ring 2", "item": "RING"}]
    with_ring = session.cache_key("dev")
    applied_store.entries = [{"slot": "Ring 2", "item": "BETTER_RING"}]
    with_better = session.cache_key("dev")

    assert without is not None
    assert with_ring != without
    assert with_better != with_ring
    assert session.cache_key("dev") == with_better


def test_cache_key_changes_with_params(tmp_path):
    path = tmp_path / "build.xml"
    path.write_text("<PathOfBuilding/>", encoding="utf-8")
    session = _make_session(config=FakeConfig({"buildPath": str(path)}))

    without = session.cache_key("dev")
    with_one = session.cache_key("dev", ("Ring 1",))
    with_other = session.cache_key("dev", ("Ring 2",))
    with_two = session.cache_key("dev", ("Ring 1", 2))

    assert without is not None
    assert len({without, with_one, with_other, with_two}) == 4
    assert session.cache_key("dev", ("Ring 1",)) == with_one


def test_invalidate_clears_cache_and_engine_cache():
    cache = FakeCache()
    engine = FakeEngine()
    session = _make_session(engine=engine, cache=cache)

    session.invalidate()

    assert cache.clear_calls == 1
    assert engine.cache_clears == 1


def test_reset_parser_cache_calls_parser_clear_cache():
    parser_fake = FakeParser()
    session = _make_session(parser=parser_fake)

    session.reset_parser_cache()

    assert parser_fake.clear_calls == 1


def test_parser_clear_cache_resets_db_cache():
    parser._db_cache = {"stale": True}

    parser.clear_cache()

    assert parser._db_cache is None


def test_dev_clear_cache_resets_gems_cache():
    dev._gems = {"stale": True}

    dev.clear_cache()

    assert dev._gems is None


def test_create_context_builds_expected_services():
    ctx = create_context()

    assert isinstance(ctx, AppContext)
    assert ctx.engine is pobmod
    assert isinstance(ctx.cache, HeavyCache)
    assert isinstance(ctx.session, BuildSession)
    assert isinstance(ctx.rates, RatesService)
    assert isinstance(ctx.settings, SettingsService)


def test_create_context_passes_given_engine_and_cache_to_services():
    engine = FakeEngine()
    cache = FakeCache()
    ctx = create_context(engine=engine, cache=cache)

    assert ctx.engine is engine
    assert ctx.cache is cache

    ctx.session.invalidate()
    assert cache.clear_calls == 1
    assert engine.cache_clears == 1

    settings = ctx.settings.get()
    assert engine.available_calls == 1
    assert settings["ok"] is True
    assert settings["pobAvailable"] is True


def test_create_context_does_not_read_files_or_load_lua(monkeypatch):
    def fail(*_args, **_kwargs):
        raise AssertionError("создание контекста не должно читать файлы и грузить Lua")

    monkeypatch.setattr(configmod, "load", fail)
    monkeypatch.setattr(appliedmod, "load", fail)
    monkeypatch.setattr(pobmod.engine, "prepare", fail)

    ctx = create_context()

    assert isinstance(ctx, AppContext)
