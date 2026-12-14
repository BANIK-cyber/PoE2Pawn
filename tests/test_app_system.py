"""Сценарные unit-тесты SystemService без FastAPI, PoB, Lua и сети.

Сервис получает фейковые движок, журнал, пути, наборы данных, пересборку
баз, парсер и dev; кэш — настоящий HeavyCache. Пробные файлы debug_paths
пишутся только во временные каталоги pytest.
"""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from corepy.app import system
from corepy.app.cache import HeavyCache

POB_DIR = "/fake/PathOfBuilding-PoE2"
BASES = {
    "Iron Ring": {
        "slot": "Ring", "armour": 10, "evasion": 20, "es": 30, "reqLevel": 12,
    },
}
GEMS = {"Fireball": {"kind": "skill"}}
POB_MISSING = "Path of Building не найден: проверьте путь в настройках"
PATH_ERROR = "путь PoB недоступен"
PARSE_ERROR = f"нет папки баз PoB: {POB_DIR}/Data/Bases"
GEMS_ERROR = "Lua не отдал справочник камней"
WRITE_BASES_ERROR = "не удалось записать bases.json"
WRITE_GEMS_ERROR = "не удалось записать gems.json"


class FakeSession:
    def load_effective(self):
        return None, None, None

    def cache_key(self, name, params=()):
        return ("key", name, tuple(params))


class FakeEngine:
    def __init__(self, *, calls=None, configured=POB_DIR, configured_error=None,
                 gems=None, gems_error=None, diagnostics=None):
        self.calls = [] if calls is None else calls
        self.configured = configured
        self.configured_error = configured_error
        self.gems_rows = {} if gems is None else gems
        self.gems_error = gems_error
        self.diagnostics_data = {} if diagnostics is None else diagnostics

    def configured_path(self):
        self.calls.append("configured_path")
        if self.configured_error is not None:
            raise self.configured_error
        return self.configured

    def gems(self):
        self.calls.append("gems")
        if self.gems_error is not None:
            raise self.gems_error
        return self.gems_rows

    def diagnostics(self):
        self.calls.append("diagnostics")
        return dict(self.diagnostics_data)


class FakeBaserebuild:
    def __init__(self, calls, *, bases=None, error=None):
        self.calls = calls
        self.bases = {} if bases is None else bases
        self.error = error

    def parse_bases(self, path):
        self.calls.append(("parse_bases", path))
        if self.error is not None:
            raise self.error
        return self.bases


class FakeDatasets:
    def __init__(self, calls, *, bases_count=3, gems_count=5,
                 write_bases_error=None, write_gems_error=None):
        self.calls = calls
        self.bases_count = bases_count
        self.gems_count = gems_count
        self.write_bases_error = write_bases_error
        self.write_gems_error = write_gems_error

    def write_bases(self, rows):
        self.calls.append(("write_bases", rows))
        if self.write_bases_error is not None:
            raise self.write_bases_error
        return self.bases_count

    def write_gems(self, rows):
        self.calls.append(("write_gems", rows))
        if self.write_gems_error is not None:
            raise self.write_gems_error
        return self.gems_count


class FakeCacheClear:
    def __init__(self, calls, name):
        self.calls = calls
        self.name = name

    def clear_cache(self):
        self.calls.append(self.name)


class FakeApplog:
    def __init__(self, *, tail_text=""):
        self.tail_text = tail_text
        self.tail_calls = []
        self.log_calls = []
        self.exc_calls = []

    def tail(self, *args, **kwargs):
        self.tail_calls.append((args, kwargs))
        return self.tail_text

    def log(self, message):
        self.log_calls.append(message)

    def log_exc(self, where, exc):
        self.exc_calls.append((where, exc))


def _paths(*, writable="/writable", bundle="/bundle", frozen=False):
    return SimpleNamespace(WRITABLE=writable, BUNDLE=bundle, FROZEN=frozen)


def _service(*, session=None, cache=None, engine=None, applog=None, paths=None,
             datasets=None, baserebuild=None, parser=None, dev=None):
    return system.SystemService(
        session=FakeSession() if session is None else session,
        cache=HeavyCache() if cache is None else cache,
        engine=FakeEngine() if engine is None else engine,
        applog=FakeApplog() if applog is None else applog,
        paths=_paths() if paths is None else paths,
        datasets=FakeDatasets([]) if datasets is None else datasets,
        baserebuild=FakeBaserebuild([]) if baserebuild is None else baserebuild,
        parser=FakeCacheClear([], "parser.clear_cache") if parser is None else parser,
        dev=FakeCacheClear([], "dev.clear_cache") if dev is None else dev,
    )


def _call_name(call):
    return call if isinstance(call, str) else call[0]


def test_status_returns_previous_fields():
    service = _service()

    assert service.status() == {"ok": True, "engine": "python", "parser": "ported"}


def test_debug_pob_returns_engine_diagnostics():
    diagnostics = {
        "pob_dir": "/fake/PathOfBuilding",
        "cwd": "/cwd",
        "lua_types": "function/table/function",
    }
    engine = FakeEngine(diagnostics=diagnostics)
    service = _service(engine=engine)

    result = service.debug_pob()

    assert result == diagnostics
    assert engine.calls == ["diagnostics"]


def test_log_returns_tail_and_writable_path():
    applog = FakeApplog(tail_text="строка 1\nстрока 2\n")
    service = _service(
        applog=applog, paths=_paths(writable="/tmp/writable"),
    )

    result = service.log()

    assert result == {
        "ok": True,
        "text": "строка 1\nстрока 2\n",
        "path": "/tmp/writable",
    }
    assert len(applog.tail_calls) == 1


def test_log_with_empty_tail_returns_previous_phrase():
    applog = FakeApplog(tail_text="")
    service = _service(
        applog=applog, paths=_paths(writable="/tmp/writable"),
    )

    result = service.log()

    assert result == {
        "ok": True,
        "text": "журнал пуст — проблем пока не было",
        "path": "/tmp/writable",
    }


@pytest.mark.parametrize(("frozen", "configured", "expected"), [
    (False, POB_DIR, "старт: frozen=False, pob=True"),
    (True, None, "старт: frozen=True, pob=False"),
], ids=["pob-found", "pob-missing"])
def test_log_startup_writes_start_line_without_lua(frozen, configured, expected):
    applog = FakeApplog()
    engine = FakeEngine(configured=configured)
    service = _service(
        engine=engine, applog=applog, paths=_paths(frozen=frozen),
    )

    result = service.log_startup()

    assert result is None
    assert applog.log_calls == [expected]
    assert engine.calls == ["configured_path"]


def test_debug_paths_returns_previous_fields_and_probes(monkeypatch, tmp_path):
    writable = tmp_path / "writable"
    bundle = tmp_path / "bundle"
    pawn_tmp = tmp_path / "pawn-tmp"
    temp = tmp_path / "temp"
    tmp = tmp_path / "tmp"
    tmpdir = tmp_path / "tmpdir"
    for directory in (pawn_tmp, temp, tmp, tmpdir):
        directory.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PAWN_TMP", str(pawn_tmp))
    monkeypatch.setenv("TEMP", str(temp))
    monkeypatch.setenv("TMP", str(tmp))
    monkeypatch.setenv("TMPDIR", str(tmpdir))
    service = _service(
        paths=_paths(writable=str(writable), bundle=str(bundle)),
    )

    result = service.debug_paths()

    candidates = {
        str(pawn_tmp),
        os.path.join(str(writable), "tmp"),
        str(temp),
        os.path.join(str(bundle), "tmp"),
        os.getcwd(),
    }
    assert result == {
        "frozen": False,
        "bundle": str(bundle),
        "writable": str(writable),
        "pawn_tmp_env": str(pawn_tmp),
        "temp_env": {
            "TEMP": str(temp),
            "TMP": str(tmp),
            "TMPDIR": str(tmpdir),
        },
        "probes": dict.fromkeys(candidates, "ok"),
        "write_ok": True,
        "exists": True,
        "tmp_listing": [],
    }


def test_debug_paths_skips_missing_env_candidates(monkeypatch, tmp_path):
    monkeypatch.delenv("PAWN_TMP", raising=False)
    monkeypatch.delenv("TEMP", raising=False)
    monkeypatch.delenv("TMP", raising=False)
    monkeypatch.delenv("TMPDIR", raising=False)
    monkeypatch.chdir(tmp_path)
    service = _service(paths=_paths(
        writable=str(tmp_path / "writable"),
        bundle=str(tmp_path / "bundle"),
        frozen=True,
    ))

    result = service.debug_paths()

    candidates = {
        os.path.join(str(tmp_path / "writable"), "tmp"),
        os.path.join(str(tmp_path / "bundle"), "tmp"),
        os.getcwd(),
    }
    assert result["frozen"] is True
    assert result["pawn_tmp_env"] is None
    assert result["temp_env"] == {"TEMP": None, "TMP": None, "TMPDIR": None}
    assert set(result["probes"]) == candidates
    assert set(result["probes"].values()) == {"ok"}
    assert result["write_ok"] is True
    assert result["exists"] is True
    assert result["tmp_listing"] == []


def test_debug_paths_reports_write_and_listing_failures(monkeypatch, tmp_path):
    writable_file = tmp_path / "writable-file"
    writable_file.write_text("not a directory", encoding="utf-8")
    bundle = tmp_path / "bundle"
    pawn_tmp = tmp_path / "pawn-tmp"
    temp = tmp_path / "temp"
    pawn_tmp.mkdir()
    temp.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PAWN_TMP", str(pawn_tmp))
    monkeypatch.setenv("TEMP", str(temp))
    service = _service(paths=_paths(
        writable=str(writable_file), bundle=str(bundle), frozen=True,
    ))

    result = service.debug_paths()

    failed_candidate = os.path.join(str(writable_file), "tmp")
    assert result["frozen"] is True
    assert result["bundle"] == str(bundle)
    assert result["writable"] == str(writable_file)
    assert result["pawn_tmp_env"] == str(pawn_tmp)
    assert result["probes"][failed_candidate] != "ok"
    assert result["probes"][str(pawn_tmp)] == "ok"
    assert result["probes"][os.getcwd()] == "ok"
    assert result["write_ok"] is False
    assert result["write_error"]
    assert "exists" not in result
    assert result["tmp_listing_error"]
    assert "tmp_listing" not in result


def test_rebuild_computes_both_before_writes_clears_caches_and_returns_counts():
    calls = []
    service = _service(
        engine=FakeEngine(calls=calls, configured=POB_DIR, gems=GEMS),
        datasets=FakeDatasets(calls, bases_count=3, gems_count=5),
        baserebuild=FakeBaserebuild(calls, bases=BASES),
        parser=FakeCacheClear(calls, "parser.clear_cache"),
        dev=FakeCacheClear(calls, "dev.clear_cache"),
    )

    result = service.rebuild()

    assert result == {"ok": True, "bases": 3, "gems": 5}
    names = [_call_name(call) for call in calls]
    assert names[:5] == [
        "configured_path", "parse_bases", "gems", "write_bases", "write_gems",
    ]
    assert sorted(names[5:]) == ["dev.clear_cache", "parser.clear_cache"]
    assert ("parse_bases", POB_DIR) in calls
    assert ("write_bases", BASES) in calls
    assert ("write_gems", GEMS) in calls
    assert names.index("parse_bases") < names.index("write_bases")
    assert names.index("parse_bases") < names.index("write_gems")
    assert names.index("gems") < names.index("write_bases")
    assert names.index("gems") < names.index("write_gems")
    assert names.index("parser.clear_cache") > names.index("write_gems")
    assert names.index("dev.clear_cache") > names.index("write_gems")


@pytest.mark.parametrize(
    ("failure", "expected_code", "expected_error", "expected_steps"),
    [
        (
            "configured_path_none", "pob_not_found", POB_MISSING,
            ["configured_path"],
        ),
        (
            "configured_path_empty", "pob_not_found", POB_MISSING,
            ["configured_path"],
        ),
        (
            "configured_path_raises", "pob_not_found", PATH_ERROR,
            ["configured_path"],
        ),
        (
            "parse_bases", "bases_missing", PARSE_ERROR,
            ["configured_path", "parse_bases"],
        ),
        (
            "gems", "lua_failed", GEMS_ERROR,
            ["configured_path", "parse_bases", "gems"],
        ),
        (
            "write_bases", "write_failed", WRITE_BASES_ERROR,
            ["configured_path", "parse_bases", "gems", "write_bases"],
        ),
        (
            "write_gems", "write_failed", WRITE_GEMS_ERROR,
            ["configured_path", "parse_bases", "gems", "write_bases", "write_gems"],
        ),
    ],
    ids=[
        "configured-path-none", "configured-path-empty",
        "configured-path-raises", "parse-bases", "gems",
        "write-bases", "write-gems",
    ],
)
def test_rebuild_returns_error_code_and_skips_later_steps(
    failure, expected_code, expected_error, expected_steps,
):
    calls = []
    configured = POB_DIR
    configured_error = None
    if failure == "configured_path_none":
        configured = None
    elif failure == "configured_path_empty":
        configured = ""
    elif failure == "configured_path_raises":
        configured_error = RuntimeError(PATH_ERROR)
    parse_error = FileNotFoundError(PARSE_ERROR) if failure == "parse_bases" else None
    gems_error = RuntimeError(GEMS_ERROR) if failure == "gems" else None
    write_bases_error = (
        OSError(WRITE_BASES_ERROR) if failure == "write_bases" else None
    )
    write_gems_error = (
        OSError(WRITE_GEMS_ERROR) if failure == "write_gems" else None
    )
    service = _service(
        engine=FakeEngine(
            calls=calls, configured=configured, configured_error=configured_error,
            gems=GEMS, gems_error=gems_error,
        ),
        datasets=FakeDatasets(
            calls,
            write_bases_error=write_bases_error,
            write_gems_error=write_gems_error,
        ),
        baserebuild=FakeBaserebuild(calls, bases=BASES, error=parse_error),
        parser=FakeCacheClear(calls, "parser.clear_cache"),
        dev=FakeCacheClear(calls, "dev.clear_cache"),
    )

    result = service.rebuild()

    assert result == {
        "ok": False, "error": expected_error, "code": expected_code,
    }
    names = [_call_name(call) for call in calls]
    assert names == expected_steps
    if failure in {
        "configured_path_none", "configured_path_empty",
        "configured_path_raises", "parse_bases", "gems",
    }:
        assert "write_bases" not in names
        assert "write_gems" not in names
    assert "parser.clear_cache" not in names
    assert "dev.clear_cache" not in names


def test_system_source_has_no_legacy_pob_tokens():
    root = Path(__file__).resolve().parents[1]
    source = (root / "corepy" / "app" / "system.py").read_text(encoding="utf-8")

    for token in ("subprocess", "gen-gems", "POB_DIR", "PathOfBuilding"):
        assert token not in source
