"""Unit-тесты ленивого движка PoB (corepy.engine.pob) на поддельном pob_calc.

Настоящий tools/pob_calc.py, Lua, сеть и Path of Building не используются:
все обращения идут к поддельному модулю из conftest.py, а временные файлы —
во временные каталоги.
"""
import ast
import importlib
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from corepy.store import applog, paths

# Пакета corepy.engine ещё нет до сведения с П10; importlib не зависит от
# того, считает ли Ruff новый пакет сторонним до его появления.
pobmod = importlib.import_module("corepy.engine.pob")
ROOT = Path(__file__).resolve().parents[1]

# Импорт модулей (в том числе corepy.main) не должен прогревать Lua.
IMPORT_TIME_CALLS = list(sys.modules["pob_calc"].calls)


@pytest.fixture
def fake_pob(monkeypatch):
    """Поддельный pob_calc из conftest с чистым журналом вызовов."""
    fake = sys.modules["pob_calc"]
    calls = []
    monkeypatch.setattr(fake, "calls", calls)
    return fake, calls


@pytest.fixture
def engine_tmp(monkeypatch, tmp_path):
    """Временный каталог, который движок получает через paths.tmp_dir()."""
    directory = tmp_path / "engine-tmp-7f3a"
    directory.mkdir()
    monkeypatch.setattr(paths, "tmp_dir", lambda: str(directory))
    return directory


class _LockSpy:
    """Замок, запоминающий глубину удержания во время вызова."""

    def __init__(self):
        self._lock = threading.RLock()
        self.depth = 0
        self.entries = 0
        self.exits = 0

    def __enter__(self):
        self._lock.acquire()
        self.depth += 1
        self.entries += 1
        return self

    def __exit__(self, *_exc):
        self.depth -= 1
        self.exits += 1
        self._lock.release()
        return False

    def acquire(self, *args, **kwargs):
        acquired = self._lock.acquire(*args, **kwargs)
        if acquired:
            self.depth += 1
            self.entries += 1
        return acquired

    def release(self):
        self.depth -= 1
        self.exits += 1
        self._lock.release()


def _lua_file_path(src, marker):
    """Находит в Lua-скрипте путь к временному файлу по метке каталога."""
    candidates = re.findall(r"\[\[(.*?)\]\]", src, flags=re.DOTALL)
    candidates += re.findall(r'"((?:[^"\\]|\\.)*)"', src)
    candidates += re.findall(r"'([^']*)'", src)
    for candidate in candidates:
        if marker not in candidate:
            continue
        path = candidate.replace("\\\\", "\\")
        if "\n" in path or "io.open" in path:
            match = re.search(
                r"([^\s\"'\[\]]*" + re.escape(marker) + r"[^\s\"'\[\]]*)", path
            )
            if match:
                path = match.group(1)
        return path
    return None


def test_configured_path_calls_provider_without_loading_lua(fake_pob):
    _fake, calls = fake_pob
    provider_calls = []

    def provider():
        provider_calls.append("provider")
        return "/fake/PathOfBuilding"

    engine = pobmod.PobEngine(provider)

    assert engine.configured_path() == "/fake/PathOfBuilding"
    assert provider_calls == ["provider"]
    assert calls == []
    assert engine.error is None


def test_available_prepares_once_and_does_not_reload_lua(fake_pob):
    _fake, calls = fake_pob
    engine = pobmod.PobEngine(lambda: None)

    assert engine.available() is True
    assert engine.error is None
    assert calls.count(("ensure_ready",)) == 1

    engine.prepare()
    assert engine.available() is True
    assert calls.count(("ensure_ready",)) == 1


def test_module_wrappers_delegate_to_engine(monkeypatch):
    calls = []

    class FakeEngine:
        def prepare(self):
            calls.append(("prepare",))

        def available(self):
            calls.append(("available",))
            return True

        def configured_path(self):
            calls.append(("configured_path",))
            return "/fake/PathOfBuilding"

        def equip(self, xml_text, item_text, slot_name):
            calls.append(("equip", xml_text, item_text, slot_name))
            return "equipped"

        def calc_xml(self, xml_text, want_groups=True):
            calls.append(("calc_xml", xml_text, want_groups))
            return {"ok": 1}

        def get_base(self, xml_path, want_groups=True):
            calls.append(("get_base", xml_path, want_groups))
            return {"ok": 2}

        def calc_many(self, xml_texts, workers=4):
            calls.append(("calc_many", xml_texts, workers))
            return []

        def calc_tree(self, xml_text, depth=3, limit=50):
            calls.append(("calc_tree", xml_text, depth, limit))
            return []

        def diagnostics(self):
            calls.append(("diagnostics",))
            return {}

        def gems(self):
            calls.append(("gems",))
            return {}

        def cache_clear(self):
            calls.append(("cache_clear",))

    monkeypatch.setattr(pobmod, "engine", FakeEngine())

    assert pobmod.prepare() is None
    assert pobmod.available() is True
    assert pobmod.configured_path() == "/fake/PathOfBuilding"
    assert pobmod.equip("<x/>", "item", "Ring 1") == "equipped"
    assert pobmod.calc_xml("<x/>") == {"ok": 1}
    assert pobmod.calc_xml("<x/>", want_groups=False) == {"ok": 1}
    assert pobmod.get_base("path.xml") == {"ok": 2}
    assert pobmod.get_base("path.xml", want_groups=False) == {"ok": 2}
    assert pobmod.calc_many(["<x/>"], workers=2) == []
    assert pobmod.calc_tree("<x/>") == []
    assert pobmod.calc_tree("<x/>", depth=2, limit=7) == []
    assert pobmod.diagnostics() == {}
    assert pobmod.gems() == {}
    assert pobmod.cache_clear() is None
    assert calls == [
        ("prepare",),
        ("available",),
        ("configured_path",),
        ("equip", "<x/>", "item", "Ring 1"),
        ("calc_xml", "<x/>", True),
        ("calc_xml", "<x/>", False),
        ("get_base", "path.xml", True),
        ("get_base", "path.xml", False),
        ("calc_many", ["<x/>"], 2),
        ("calc_tree", "<x/>", 3, 50),
        ("calc_tree", "<x/>", 2, 7),
        ("diagnostics",),
        ("gems",),
        ("cache_clear",),
    ]


def test_prepare_sets_pawn_pob_before_import_and_calls_provider_first(fake_pob, tmp_path, monkeypatch):
    fake, _calls = fake_pob
    pob_dir = tmp_path / "PathOfBuilding"
    pob_dir.mkdir()
    events = []
    observed = {}

    class _Finder:
        def find_spec(self, fullname, _path=None, _target=None):
            if fullname != "pob_calc":
                return None
            observed["pawn_pob_at_import"] = os.environ.get("PAWN_POB")
            import importlib.util

            return importlib.util.spec_from_loader(fullname, loader=self)

        def create_module(self, _spec):
            return fake

        def exec_module(self, _module):
            pass

    def provider():
        events.append("provider")
        return str(pob_dir)

    def ensure_ready():
        events.append("ensure_ready")
        observed["pawn_pob_at_ready"] = os.environ.get("PAWN_POB")
        return True

    monkeypatch.setenv("PAWN_POB", os.environ.get("PAWN_POB", ""))
    monkeypatch.setattr(fake, "ensure_ready", ensure_ready)
    monkeypatch.delitem(sys.modules, "pob_calc")
    monkeypatch.setattr(sys, "meta_path", [_Finder(), *sys.meta_path])

    engine = pobmod.PobEngine(provider)
    engine.prepare()

    assert events == ["provider", "ensure_ready"]
    assert observed["pawn_pob_at_import"] == str(pob_dir)
    assert observed["pawn_pob_at_ready"] == str(pob_dir)
    assert os.environ["PAWN_POB"] == str(pob_dir)


def test_prepare_adds_tools_to_sys_path_when_not_frozen(tmp_path, monkeypatch):
    bundle = tmp_path / "bundle"
    tools = bundle / "tools"
    tools.mkdir(parents=True)
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "FROZEN", False)
    monkeypatch.setattr(sys, "path", list(sys.path))

    engine = pobmod.PobEngine(lambda: None)
    engine.prepare()

    assert str(tools) in sys.path


def test_prepare_does_not_add_tools_to_sys_path_when_frozen(tmp_path, monkeypatch):
    bundle = tmp_path / "bundle"
    tools = bundle / "tools"
    tools.mkdir(parents=True)
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "FROZEN", True)
    monkeypatch.setattr(sys, "path", list(sys.path))

    engine = pobmod.PobEngine(lambda: None)
    engine.prepare()

    assert str(tools) not in sys.path


def test_ensure_ready_error_keeps_app_alive_and_is_not_retried(fake_pob, monkeypatch):
    fake, _calls = fake_pob
    attempts = []

    def broken():
        attempts.append(1)
        raise RuntimeError("PoB не запускается")

    monkeypatch.setattr(fake, "ensure_ready", broken)
    engine = pobmod.PobEngine(lambda: None)

    assert engine.available() is False
    assert engine.error
    assert "PoB не запускается" in engine.error
    assert attempts == [1]
    assert "загрузка PoB" in applog.tail()

    assert engine.available() is False
    assert attempts == [1]


def test_import_error_marks_engine_unavailable_without_retry(fake_pob, monkeypatch):
    fake, _calls = fake_pob
    monkeypatch.setitem(sys.modules, "pob_calc", None)
    engine = pobmod.PobEngine(lambda: None)

    assert engine.available() is False
    error = engine.error
    assert error
    assert "pob_calc" in error

    sys.modules["pob_calc"] = fake
    assert engine.available() is False
    assert engine.error == error


def test_engine_methods_without_pob_raise_readable_error(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "pob_calc", None)
    xml_path = tmp_path / "build.xml"
    xml_path.write_text("<PathOfBuilding2/>", encoding="utf-8")
    engine = pobmod.PobEngine(lambda: None)

    calls = [
        lambda: engine.equip("<PathOfBuilding2/>", "item", "Ring 1"),
        lambda: engine.calc_xml("<PathOfBuilding2/>"),
        lambda: engine.get_base(str(xml_path)),
        lambda: engine.calc_tree("<PathOfBuilding2/>"),
    ]
    for call in calls:
        with pytest.raises(RuntimeError, match="Path of Building не найден или не запускается"):
            call()

    assert engine.error


def test_equip_warms_engine_and_passes_arguments(fake_pob):
    _fake, calls = fake_pob
    xml = (
        '<PathOfBuilding2><Items activeItemSet="1">'
        '<ItemSet id="1"><Slot name="Ring 1" itemId="0"/></ItemSet>'
        "</Items></PathOfBuilding2>"
    )
    item = "Rarity: RARE\nTest Ring\nPrismatic Ring\n--------\n+1 to Life"
    engine = pobmod.PobEngine(lambda: None)

    result = engine.equip(xml, item, "Ring 1")

    assert "Test Ring" in result
    assert calls == [("ensure_ready",), ("equip", item, "Ring 1", xml)]


def test_calc_xml_caches_by_xml_and_want_groups_and_cache_clear(fake_pob, monkeypatch):
    fake, _calls = fake_pob
    calc_calls = []

    def fake_calc(xml_text, want_groups=False):
        calc_calls.append((xml_text, want_groups))
        return {"xml": xml_text, "want_groups": want_groups}

    monkeypatch.setattr(fake, "calc_and_capture", fake_calc)
    engine = pobmod.PobEngine(lambda: None)

    first = engine.calc_xml("<a/>")
    assert first == {"xml": "<a/>", "want_groups": True}
    assert engine.calc_xml("<a/>") == first
    assert calc_calls == [("<a/>", True)]

    other = engine.calc_xml("<a/>", want_groups=False)
    assert other == {"xml": "<a/>", "want_groups": False}
    assert calc_calls == [("<a/>", True), ("<a/>", False)]

    engine.calc_xml("<b/>")
    assert calc_calls[-1] == ("<b/>", True)
    assert len(calc_calls) == 3

    engine.cache_clear()
    assert engine.calc_xml("<a/>") == {"xml": "<a/>", "want_groups": True}
    assert len(calc_calls) == 4


def test_calc_xml_cache_keeps_lru_limit_32(fake_pob, monkeypatch):
    fake, _calls = fake_pob
    calc_calls = []

    def fake_calc(xml_text, want_groups=False):
        calc_calls.append((xml_text, want_groups))
        return {"xml": xml_text}

    monkeypatch.setattr(fake, "calc_and_capture", fake_calc)
    engine = pobmod.PobEngine(lambda: None)

    for index in range(32):
        engine.calc_xml(f"<x{index}/>")
    assert len(calc_calls) == 32

    assert engine.calc_xml("<x0/>") == {"xml": "<x0/>"}
    assert len(calc_calls) == 32

    engine.calc_xml("<x32/>")
    assert len(calc_calls) == 33

    engine.calc_xml("<x0/>")
    assert len(calc_calls) == 33

    engine.calc_xml("<x1/>")
    assert len(calc_calls) == 34


def test_get_base_caches_by_path_mtime_size_and_reads_utf8sig(fake_pob, tmp_path, monkeypatch):
    fake, _calls = fake_pob
    calc_calls = []

    def fake_calc(xml_text, want_groups=False):
        calc_calls.append((xml_text, want_groups))
        return {"xml": xml_text}

    monkeypatch.setattr(fake, "calc_and_capture", fake_calc)
    engine = pobmod.PobEngine(lambda: None)
    path = tmp_path / "build.xml"
    path.write_text("<PathOfBuilding2/>", encoding="utf-8-sig")

    first = engine.get_base(str(path))
    assert first == {"xml": "<PathOfBuilding2/>"}
    assert calc_calls == [("<PathOfBuilding2/>", True)]

    assert engine.get_base(str(path)) == first
    assert len(calc_calls) == 1

    path.write_text("<PathOfBuilding2><x/></PathOfBuilding2>", encoding="utf-8-sig")
    assert engine.get_base(str(path)) == {"xml": "<PathOfBuilding2><x/></PathOfBuilding2>"}
    assert len(calc_calls) == 2

    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000))
    engine.get_base(str(path))
    assert len(calc_calls) == 3

    other = tmp_path / "other.xml"
    other.write_text("<PathOfBuilding2><x/></PathOfBuilding2>", encoding="utf-8-sig")
    engine.get_base(str(other))
    assert len(calc_calls) == 4

    third = tmp_path / "third.xml"
    third.write_text("<PathOfBuilding2/>", encoding="utf-8-sig")
    engine.get_base(str(third), want_groups=False)
    assert calc_calls[-1] == ("<PathOfBuilding2/>", False)
    assert len(calc_calls) == 5

    engine.cache_clear()
    engine.get_base(str(path))
    assert len(calc_calls) == 6


def test_calc_many_empty_returns_empty_without_calculation(fake_pob, monkeypatch):
    _fake, calls = fake_pob

    def fail_pool(*_args, **_kwargs):
        raise AssertionError("пул не нужен для пустого списка")

    monkeypatch.setattr(pobmod, "ProcessPoolExecutor", fail_pool)
    engine = pobmod.PobEngine(lambda: None)

    assert engine.calc_many([]) == []
    assert not any(call[0] == "calc_and_capture" for call in calls)


def test_calc_many_one_uses_local_calculation_without_pool(fake_pob, monkeypatch):
    fake, calls = fake_pob

    def fake_calc(xml_text, want_groups=False):
        calls.append(("calc_and_capture", xml_text, want_groups))
        return {"xml": xml_text}

    def fail_pool(*_args, **_kwargs):
        raise AssertionError("пул не нужен для одного билда")

    monkeypatch.setattr(fake, "calc_and_capture", fake_calc)
    monkeypatch.setattr(pobmod, "ProcessPoolExecutor", fail_pool)
    engine = pobmod.PobEngine(lambda: None)

    assert engine.calc_many(["<a/>"]) == [{"xml": "<a/>"}]
    assert ("calc_and_capture", "<a/>", False) in calls


def test_calc_many_frozen_uses_local_calculations_without_pool(fake_pob, monkeypatch):
    fake, calls = fake_pob

    def fake_calc(xml_text, want_groups=False):
        calls.append(("calc_and_capture", xml_text, want_groups))
        return {"xml": xml_text}

    def fail_pool(*_args, **_kwargs):
        raise AssertionError("в frozen пул процессов запрещён")

    monkeypatch.setattr(fake, "calc_and_capture", fake_calc)
    monkeypatch.setattr(pobmod, "ProcessPoolExecutor", fail_pool)
    monkeypatch.setattr(paths, "FROZEN", True)
    engine = pobmod.PobEngine(lambda: None)

    assert engine.calc_many(["<a/>", "<b/>"]) == [{"xml": "<a/>"}, {"xml": "<b/>"}]
    assert ("calc_and_capture", "<a/>", False) in calls
    assert ("calc_and_capture", "<b/>", False) in calls


def test_calc_many_pool_passes_path_and_uses_top_level_worker(fake_pob, monkeypatch, tmp_path):
    fake, _calls = fake_pob
    monkeypatch.setenv("PAWN_POB", os.environ.get("PAWN_POB", ""))
    pob_dir = tmp_path / "PathOfBuilding"
    pob_dir.mkdir()
    instances = []

    class FakeExecutor:
        def __init__(self, max_workers=None, initializer=None, initargs=()):
            self.max_workers = max_workers
            self.initializer = initializer
            self.initargs = initargs
            self.maps = []
            instances.append(self)

        def map(self, fn, items, chunksize=1):
            self.maps.append((fn, list(items), chunksize))
            return [{"pool": item} for item in items]

    monkeypatch.setattr(pobmod, "ProcessPoolExecutor", FakeExecutor)
    monkeypatch.setattr(paths, "FROZEN", False)
    engine = pobmod.PobEngine(lambda: str(pob_dir))

    result = engine.calc_many(["<a/>", "<b/>", "<c/>", "<d/>", "<e/>"], workers=2)

    assert result == [{"pool": item} for item in ["<a/>", "<b/>", "<c/>", "<d/>", "<e/>"]]
    assert len(instances) == 1
    executor = instances[0]
    assert executor.max_workers == 2
    assert executor.initializer is not None
    assert executor.initializer.__qualname__ == executor.initializer.__name__ != "<lambda>"
    assert str(pob_dir) in [str(arg) for arg in executor.initargs]
    worker, items, chunksize = executor.maps[0]
    assert items == ["<a/>", "<b/>", "<c/>", "<d/>", "<e/>"]
    assert chunksize == 2
    assert worker.__qualname__ == worker.__name__ != "<lambda>"
    executor.initializer(*executor.initargs)
    assert os.environ["PAWN_POB"] == str(pob_dir)
    worker_calls = []

    def fake_calc(xml_text, want_groups=False):
        worker_calls.append((xml_text, want_groups))
        return {"worker": xml_text}

    monkeypatch.setattr(fake, "calc_and_capture", fake_calc)
    assert worker("<worker-test/>") == {"worker": "<worker-test/>"}
    assert worker_calls
    assert worker_calls[0][0] == "<worker-test/>"

    assert engine.calc_many(["<a/>", "<b/>"], workers=2) == [{"pool": "<a/>"}, {"pool": "<b/>"}]
    assert len(instances) == 1
    assert len(executor.maps) == 2
    assert executor.maps[1][2] == 1


def test_calc_tree_passes_depth_and_limit_to_fake(fake_pob):
    _fake, calls = fake_pob
    engine = pobmod.PobEngine(lambda: None)

    assert engine.calc_tree("<a/>") == []
    assert calls == [("ensure_ready",), ("calc_tree", "<a/>", 3, 50, 6)]

    calls.clear()
    assert engine.calc_tree("<b/>", depth=2, limit=7) == []
    assert calls == [("calc_tree", "<b/>", 2, 7, 6)]


def test_diagnostics_reports_lua_types_under_lock_and_cleans_temp(fake_pob, engine_tmp, monkeypatch):
    fake, _calls = fake_pob
    lock = _LockSpy()
    monkeypatch.setattr(fake, "_LUA_LOCK", lock)
    run_calls = []
    observed_depths = []

    def fake_run(src, label=""):
        run_calls.append((src, label))
        observed_depths.append(lock.depth)
        path = _lua_file_path(src, engine_tmp.name)
        if path:
            Path(path).write_text("function/table/function", encoding="utf-8")

    monkeypatch.setattr(fake, "run", fake_run)
    engine = pobmod.PobEngine(lambda: None)

    body = engine.diagnostics()

    assert body["pob_dir"] == fake.POB
    assert body["cwd"] == os.getcwd()
    assert body["lua_types"] == "function/table/function"
    assert run_calls, "диагностика должна вызвать run"
    assert all(depth >= 1 for depth in observed_depths), "run должен идти под _LUA_LOCK"
    assert any(engine_tmp.name in src for src, _label in run_calls)
    assert lock.depth == 0
    assert list(engine_tmp.iterdir()) == []


def test_diagnostics_without_written_file_returns_lua_error(fake_pob, engine_tmp):
    fake, _calls = fake_pob
    engine = pobmod.PobEngine(lambda: None)

    body = engine.diagnostics()

    assert body["pob_dir"] == fake.POB
    assert body["cwd"] == os.getcwd()
    assert body.get("lua_error")
    assert list(engine_tmp.iterdir()) == []


def test_diagnostics_lua_error_returns_error_without_raising(fake_pob, engine_tmp, monkeypatch):
    fake, _calls = fake_pob

    def boom(_src, _label=""):
        raise RuntimeError("lua сломался")

    monkeypatch.setattr(fake, "run", boom)
    engine = pobmod.PobEngine(lambda: None)

    body = engine.diagnostics()

    assert body["pob_dir"] == fake.POB
    assert body["cwd"] == os.getcwd()
    assert "lua сломался" in body.get("lua_error", "")
    assert list(engine_tmp.iterdir()) == []


def test_diagnostics_without_pob_returns_error_fields(fake_pob, tmp_path, monkeypatch):
    _fake, _calls = fake_pob
    monkeypatch.setenv("PAWN_POB", os.environ.get("PAWN_POB", ""))
    pob_dir = str(tmp_path / "PathOfBuilding")
    monkeypatch.setitem(sys.modules, "pob_calc", None)
    engine = pobmod.PobEngine(lambda: pob_dir)

    body = engine.diagnostics()

    assert body["pob_dir"] == pob_dir
    assert body["cwd"] == os.getcwd()
    assert body.get("lua_error")
    assert engine.error


def test_gems_runs_under_lock_parses_format_and_removes_temp(fake_pob, engine_tmp, monkeypatch):
    fake, calls = fake_pob
    lock = _LockSpy()
    monkeypatch.setattr(fake, "_LUA_LOCK", lock)
    run_calls = []
    observed_depths = []
    dump = "\n".join(
        [
            "Fireball\tskill\tGemId1\tSkillId1\tvariant1\tfire,projectile",
            "Short\tline",
            "\tskill\tEmptyName\tSkillId2\tvariant2\t",
            "Fireball\tskill\tGemId2\tSkillId2\tvariant2\tcold",
            "Aura\tskill\tGemId3\tSkillId3\tvariant3",
            "EmptyTags\tskill\tGemId4\tSkillId4\tvariant4\t",
            "OneTag\tskill\tGemId5\tSkillId5\tvariant5\tfire",
        ]
    )

    def fake_run(src, _label=""):
        run_calls.append(src)
        observed_depths.append(lock.depth)
        path = _lua_file_path(src, engine_tmp.name)
        assert path is not None, "скрипт должен писать дамп в paths.tmp_dir()"
        Path(path).write_text(dump, encoding="utf-8")

    monkeypatch.setattr(fake, "run", fake_run)
    engine = pobmod.PobEngine(lambda: None)

    rows = engine.gems()

    assert rows == {
        "Fireball": {
            "kind": "skill",
            "gemId": "GemId1",
            "skillId": "SkillId1",
            "variant": "variant1",
            "tags": ["fire", "projectile"],
        },
        "Aura": {
            "kind": "skill",
            "gemId": "GemId3",
            "skillId": "SkillId3",
            "variant": "variant3",
            "tags": [],
        },
        "EmptyTags": {
            "kind": "skill",
            "gemId": "GemId4",
            "skillId": "SkillId4",
            "variant": "variant4",
            "tags": [],
        },
        "OneTag": {
            "kind": "skill",
            "gemId": "GemId5",
            "skillId": "SkillId5",
            "variant": "variant5",
            "tags": ["fire"],
        },
    }
    assert ("ensure_ready",) in calls
    assert len(run_calls) == 1
    assert observed_depths, "run должен идти под _LUA_LOCK"
    assert observed_depths[0] >= 1, "run должен идти под _LUA_LOCK"
    assert engine_tmp.name in run_calls[0]
    assert list(engine_tmp.iterdir()) == []
    assert lock.depth == 0


def test_gems_removes_temp_and_propagates_lua_error(fake_pob, engine_tmp, monkeypatch):
    fake, _calls = fake_pob
    lock = _LockSpy()
    monkeypatch.setattr(fake, "_LUA_LOCK", lock)
    observed_depths = []

    def failing_run(src, _label=""):
        observed_depths.append(lock.depth)
        path = _lua_file_path(src, engine_tmp.name)
        assert path is not None
        Path(path).write_text("partial data", encoding="utf-8")
        raise RuntimeError("gems lua сломался")

    monkeypatch.setattr(fake, "run", failing_run)
    engine = pobmod.PobEngine(lambda: None)

    with pytest.raises(RuntimeError, match="gems lua сломался"):
        engine.gems()

    assert observed_depths
    assert observed_depths[0] >= 1
    assert list(engine_tmp.iterdir()) == []
    assert lock.depth == 0


def test_import_does_not_touch_lua_and_first_available_does():
    assert IMPORT_TIME_CALLS == [], "импорт модулей не должен вызывать ensure_ready/prepare"


CLEAN_PROCESS_SCRIPT = r'''
import json
import os
import shutil
import sys
import tempfile
import threading
import types
from pathlib import Path

root = Path(sys.argv[1]).resolve()
tmp = Path(tempfile.mkdtemp(prefix="poe2pawn-engine-"))
bundle = tmp / "bundle"
tmp_dir = tmp / "tmp"
for directory in (bundle, tmp_dir, bundle / "data"):
    directory.mkdir(parents=True, exist_ok=True)
os.environ["PAWN_TMP"] = str(tmp_dir)
os.environ["PAWN_POB"] = str(tmp / "no-pob")
for name in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)"):
    value = tmp / name.lower()
    (value / "Programs" / "PathOfBuilding-PoE2").mkdir(parents=True, exist_ok=True)
    os.environ[name] = str(value)
sys._MEIPASS = str(bundle)
sys.path.insert(0, str(root))

state = {"imported": 0, "ensure_ready": 0}


class Finder:
    def find_spec(self, fullname, path=None, target=None):
        if fullname != "pob_calc":
            return None
        state["imported"] += 1
        import importlib.util
        return importlib.util.spec_from_loader(fullname, loader=self)

    def create_module(self, spec):
        module = types.ModuleType("pob_calc")
        module.__file__ = "<clean fake pob_calc>"
        module.POB = os.environ.get("PAWN_POB")
        module._LUA_LOCK = threading.RLock()
        module.calls = []

        def ensure_ready():
            state["ensure_ready"] += 1
            module.calls.append(("ensure_ready", os.environ.get("PAWN_POB")))
            return True

        def calc_and_capture(xml_text, want_groups=False):
            module.calls.append(("calc_and_capture", xml_text, want_groups))
            return {}

        def calc_tree(xml_text, depth=2, limit=40, pairs_top=6):
            module.calls.append(("calc_tree", xml_text, depth, limit, pairs_top))
            return []

        def run(src, label=""):
            module.calls.append(("run", label))

        def equip(xml_text, item_text, slot_name):
            module.calls.append(("equip", item_text, slot_name, xml_text))
            return xml_text

        module._tmpdir = lambda: os.environ["PAWN_TMP"]
        module.ensure_ready = ensure_ready
        module.calc_and_capture = calc_and_capture
        module.calc_tree = calc_tree
        module.run = run
        module.equip = equip
        return module

    def exec_module(self, module):
        pass


sys.meta_path.insert(0, Finder())
import corepy.engine.pob as engine_mod
assert "corepy.store.config" not in sys.modules, "провайдер настроек не должен импортироваться заранее"
import corepy.main as main_mod
from fastapi.testclient import TestClient

assert state == {"imported": 0, "ensure_ready": 0}, f"импорт прогрел Lua: {state}"
with TestClient(main_mod.app) as client:
    assert state == {"imported": 0, "ensure_ready": 0}, f"старт прогрел Lua: {state}"
    status = client.get("/api/status")
    assert status.status_code == 200
    assert state == {"imported": 0, "ensure_ready": 0}, f"/api/status прогрел Lua: {state}"
    settings = client.get("/api/settings")
    assert settings.status_code == 200
    assert state == {"imported": 1, "ensure_ready": 1}, state
    body = settings.json()
    assert body["pobAvailable"] is True, body
    assert body["pobError"] is None, body
shutil.rmtree(tmp, ignore_errors=True)
print(json.dumps(state, sort_keys=True))
'''


def test_import_and_startup_do_not_load_lua_until_engine_call():
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        [sys.executable, "-c", CLEAN_PROCESS_SCRIPT, str(ROOT)],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )

    assert result.returncode == 0, f"stdout: {result.stdout}\nstderr: {result.stderr}"
    assert json.loads(result.stdout.strip().splitlines()[-1]) == {
        "imported": 1,
        "ensure_ready": 1,
    }


def test_pob_calc_is_imported_only_by_engine_pob():
    importers = []
    for path in sorted((ROOT / "corepy").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                names = [module] + [alias.name for alias in node.names]
            else:
                continue
            if any(name == "pob_calc" or name.endswith(".pob_calc") for name in names):
                importers.append(path.relative_to(ROOT).as_posix())
                break
    assert importers == ["corepy/engine/pob.py"]


@pytest.mark.parametrize(
    "relative",
    [
        "corepy/main.py",
        "corepy/calc/compare.py",
        "corepy/calc/dev.py",
        "corepy/calc/itemcompare.py",
        "corepy/calc/whatif.py",
        "corepy/store/applied.py",
    ],
)
def test_changed_consumers_do_not_mention_pob_calc(relative):
    source = (ROOT / relative).read_text(encoding="utf-8")
    assert "pob_calc" not in source


def test_main_has_no_legacy_pob_api():
    source = (ROOT / "corepy" / "main.py").read_text(encoding="utf-8")
    for name in ("pob_calc", "_lua_global", "POB_DIR", "POB_ERROR"):
        assert name not in source

def test_shutdown_pool_calls_shutdown_and_clears():
    """_shutdown_pool закрывает пул процессов и обнуляет ссылку."""
    instance = pobmod.PobEngine(lambda: None)
    calls = []

    class FakePool:
        def shutdown(self, wait=True, cancel_futures=False):
            calls.append((wait, cancel_futures))

    instance.pool = FakePool()
    instance._shutdown_pool()
    assert calls == [(False, True)]
    assert instance.pool is None


def test_shutdown_pool_swallows_shutdown_errors():
    """Ошибка shutdown не мешает обнулить пул."""
    instance = pobmod.PobEngine(lambda: None)

    class BadPool:
        def shutdown(self, wait=True, cancel_futures=False):
            _ = (wait, cancel_futures)
            raise RuntimeError("пул не закрылся")

    instance.pool = BadPool()
    instance._shutdown_pool()
    assert instance.pool is None


def test_shutdown_pool_without_pool_is_noop():
    """Если пул ещё не создан, _shutdown_pool ничего не делает."""
    instance = pobmod.PobEngine(lambda: None)
    assert instance.pool is None
    instance._shutdown_pool()
    assert instance.pool is None


def test_module_shutdown_pool_delegates_to_engine(monkeypatch):
    """Модульная _shutdown_pool (atexit) закрывает пул движка по умолчанию."""
    calls = []

    class FakePool:
        def shutdown(self, wait=True, cancel_futures=False):
            _ = (wait, cancel_futures)
            calls.append(True)

    monkeypatch.setattr(pobmod.engine, "pool", FakePool())
    pobmod._shutdown_pool()
    assert calls == [True]
    assert pobmod.engine.pool is None
