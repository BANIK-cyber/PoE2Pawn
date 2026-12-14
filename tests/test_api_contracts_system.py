"""Контрактные тесты системных ручек, оверлея, статики и реестра маршрутов.

Ожидаемые коды и формы — baseline этапа 1: тесты зелёные на текущем коде
и закрепляют HTTP-контракт перед его переносом.
"""
import inspect
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import corepy.main as mainmod
from corepy.calc import baserebuild, parser
from corepy.calc import dev as devmod
from corepy.engine import pob as pobmod
from corepy.main import app
from corepy.store import applog, paths
from corepy.store import config as settingsmod
from corepy.store import datasets as datasetsmod

ROOT = Path(__file__).resolve().parents[1]

# Служебные маршруты FastAPI не входят в реестр проекта.
SERVICE_ROUTES = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}

EXPECTED_ROUTES = {
    ("GET", "/api/status"),
    ("GET", "/api/debug-paths"),
    ("GET", "/api/debug-pob"),
    ("GET", "/api/settings"),
    ("POST", "/api/settings"),
    ("GET", "/api/log"),
    ("POST", "/api/rebuild"),
    ("POST", "/api/overlay"),
    ("GET", "/api/overlay/settings"),
    ("POST", "/api/overlay/settings"),
    ("GET", "/api/build"),
    ("GET", "/api/advice"),
    ("GET", "/api/plan"),
    ("GET", "/api/analyze"),
    ("GET", "/api/moves"),
    ("POST", "/api/import"),
    ("GET", "/api/history"),
    ("POST", "/api/switch"),
    ("POST", "/api/reload"),
    ("POST", "/api/item"),
    ("POST", "/api/is-item"),
    ("POST", "/api/compare-items"),
    ("GET", "/api/applied"),
    ("POST", "/api/apply"),
    ("POST", "/api/unapply"),
    ("GET", "/api/dev"),
    ("GET", "/api/tree"),
    ("GET", "/api/steps"),
    ("GET", "/api/economy"),
    ("GET", "/api/rates"),
    ("GET", "/api/advisor"),
    ("GET", "/api/doctor"),
    ("POST", "/api/prices"),
    ("POST", "/api/compare"),
    ("POST", "/api/whatif"),
    ("POST", "/api/ref"),
    ("GET", "/"),
    ("GET", "/app.js"),
    ("GET", "/styles.css"),
    ("GET", "/assets/currency/{name}"),
    ("GET", "/js/{name}.js"),
}

JS_MODULE_NAMES = (
    "api",
    "ui",
    "state",
    "browser",
    "tabs",
    "build",
    "analysis",
    "dev",
    "plan",
    "prices",
    "ref",
    "compare",
    "item",
    "dialogs",
    "overlay",
    "demo",
)


def _iter_routes(routes):
    """Разворачивает вложенные роутеры, в том числе ``_IncludedRouter`` FastAPI."""
    for route in routes:
        nested = getattr(route, "routes", None)
        if nested is not None and not getattr(route, "methods", None):
            yield from _iter_routes(nested)
            continue
        original_router = getattr(route, "original_router", None)
        if original_router is not None:
            yield from _iter_routes(getattr(original_router, "routes", ()))
            continue
        effective_candidates = getattr(route, "effective_candidates", None)
        if callable(effective_candidates):
            for candidate in effective_candidates():
                yield candidate.original_route
            continue
        yield route


def _project_routes():
    """Собирает пары «метод + путь» маршрутов проекта без служебных FastAPI."""
    routes = set()
    for route in _iter_routes(app.routes):
        path = getattr(route, "path", None)
        if path is None or path in SERVICE_ROUTES:
            continue
        for method in getattr(route, "methods", set()) or set():
            routes.add((method, path))
    return routes


def _write_user_config(writable, **changes):
    """Дополняет пользовательский конфиг во временном WRITABLE."""
    cfg_path = writable / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg.update(changes)
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def error_client():
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def isolated_writable(tmp_path, monkeypatch):
    """Копия пользовательского конфига во временном WRITABLE для мутирующих ручек."""
    writable = tmp_path / "writable"
    writable.mkdir()
    source = Path(paths.WRITABLE) / "config.json"
    (writable / "config.json").write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(paths, "WRITABLE", str(writable))
    return writable


def test_route_registry_has_exactly_baseline_routes():
    actual = _project_routes()
    assert actual == EXPECTED_ROUTES
    assert len(actual) == 41
    route_paths = {path for _method, path in actual}
    assert "/api/rates" in route_paths


def test_status_contract(client):
    r = client.get("/api/status")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["engine"] == "python"
    assert body["parser"] == "ported"


def test_settings_get_returns_current_settings_and_pob_diagnostics(client, frozen_build_path):
    r = client.get("/api/settings")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["pobPath"] is None
    assert body["detectedPob"] is None
    assert body["effectivePob"] is None
    assert body["league"] == "Conquerors of Wraeclast"
    assert body["divineRate"] == 0
    assert body["pobAvailable"] is True
    assert body["pobError"] is None
    assert body["buildPath"] == str(frozen_build_path)


def test_settings_post_saves_user_config(client, isolated_writable):
    r = client.post("/api/settings", json={"league": "Новая лига", "divineRate": 12.5})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["pobPath"] is None
    assert body["league"] == "Новая лига"
    assert body["restart"] is False
    assert body["effectivePob"] is None

    saved = json.loads((isolated_writable / "config.json").read_text(encoding="utf-8"))
    assert saved["league"] == "Новая лига"
    assert saved["divineRate"] == 12.5

    got = client.get("/api/settings").json()
    assert got["league"] == "Новая лига"
    assert got["divineRate"] == 12.5


def test_settings_reports_pob_error_when_engine_unavailable(client, monkeypatch):
    monkeypatch.setattr(pobmod, "available", lambda: False)
    monkeypatch.setattr(
        pobmod,
        "engine",
        SimpleNamespace(
            error="Path of Building не найден", available=lambda: False
        ),
    )

    r = client.get("/api/settings")

    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["pobAvailable"] is False
    assert body["pobError"] == "Path of Building не найден"


def test_settings_post_reports_restart_when_pob_path_changes(client, isolated_writable, tmp_path):
    new_pob = str(tmp_path / "PathOfBuilding")
    r = client.post("/api/settings", json={"pobPath": new_pob})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["pobPath"] == new_pob
    assert body["restart"] is True
    assert body["effectivePob"] is None

    saved = json.loads((isolated_writable / "config.json").read_text(encoding="utf-8"))
    assert saved["pobPath"] == new_pob


def test_settings_layered_over_defaults_and_bundled_config(client, monkeypatch, tmp_path):
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    (bundle / "config.json").write_text(
        json.dumps({"buildPath": "bundle.xml", "divineRate": 5}, ensure_ascii=False),
        encoding="utf-8",
    )
    (writable / "config.json").write_text(
        json.dumps({"league": "Лига пользователя"}, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    r = client.get("/api/settings")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["pobPath"] is None
    assert body["league"] == "Лига пользователя"
    assert body["divineRate"] == 5
    assert body["buildPath"] == "bundle.xml"


def test_settings_get_reports_pob_path_from_user_pob_dir(client, monkeypatch, tmp_path):
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    pob_dir = tmp_path / "user-pob"
    (bundle / "config.json").write_text(
        json.dumps({"buildPath": "bundle.xml"}, ensure_ascii=False),
        encoding="utf-8",
    )
    (writable / "config.json").write_text(
        json.dumps({"pobDir": str(pob_dir)}, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    r = client.get("/api/settings")

    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["pobPath"] == str(pob_dir)
    assert body["detectedPob"] is None
    assert body["effectivePob"] is None
    assert body["league"] == settingsmod.DEFAULTS["league"]
    assert body["divineRate"] == 0
    assert body["buildPath"] == "bundle.xml"
    assert set(body) == {
        "ok",
        "pobPath",
        "detectedPob",
        "effectivePob",
        "league",
        "divineRate",
        "pobAvailable",
        "pobError",
        "buildPath",
    }


def test_settings_get_reports_pob_path_from_bundled_pob_dir(client, monkeypatch, tmp_path):
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    pob_dir = tmp_path / "bundled-pob"
    (bundle / "config.json").write_text(
        json.dumps(
            {"pobDir": str(pob_dir), "buildPath": "bundle.xml"},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (writable / "config.json").write_text(
        json.dumps({"league": "Лига пользователя"}, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    r = client.get("/api/settings")

    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["pobPath"] == str(pob_dir)
    assert body["detectedPob"] is None
    assert body["effectivePob"] is None
    assert body["league"] == "Лига пользователя"
    assert body["divineRate"] == 0
    assert body["buildPath"] == "bundle.xml"
    assert set(body) == {
        "ok",
        "pobPath",
        "detectedPob",
        "effectivePob",
        "league",
        "divineRate",
        "pobAvailable",
        "pobError",
        "buildPath",
    }


@pytest.mark.parametrize(
    ("payload", "expected_league"),
    [
        ({"league": "Новая лига"}, "Новая лига"),
        ({"divineRate": 12.5}, settingsmod.DEFAULTS["league"]),
    ],
    ids=["league-only", "divine-rate-only"],
)
def test_settings_post_without_pob_path_keeps_user_pob_path(
    client, monkeypatch, tmp_path, payload, expected_league
):
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    (bundle / "config.json").write_text(
        json.dumps({"buildPath": "bundle.xml"}, ensure_ascii=False),
        encoding="utf-8",
    )
    (writable / "config.json").write_text(
        json.dumps({"pobPath": "/old"}, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    r = client.post("/api/settings", json=payload)

    assert r.status_code == 200
    assert r.json() == {
        "ok": True,
        "pobPath": "/old",
        "league": expected_league,
        "restart": False,
        "effectivePob": None,
    }
    saved = json.loads((writable / "config.json").read_text(encoding="utf-8"))
    assert saved["pobPath"] == "/old"
    for key, value in payload.items():
        assert saved[key] == value
    got = client.get("/api/settings").json()
    assert set(got) == {
        "ok",
        "pobPath",
        "detectedPob",
        "effectivePob",
        "league",
        "divineRate",
        "pobAvailable",
        "pobError",
        "buildPath",
    }
    assert got["pobPath"] == "/old"
    assert got["league"] == expected_league


@pytest.mark.parametrize(
    ("pob_path", "bundled_pob"),
    [
        (None, "/bundled/pob"),
        ("", "/bundled/pob"),
        (None, None),
        ("", None),
    ],
    ids=[
        "null-bundled",
        "empty-bundled",
        "null-without-bundled",
        "empty-without-bundled",
    ],
)
def test_settings_post_explicit_clear_removes_user_pob_path_and_pob_dir(
    client, monkeypatch, tmp_path, pob_path, bundled_pob
):
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    bundle_cfg = {"buildPath": "bundle.xml"}
    if bundled_pob is not None:
        bundle_cfg["pobPath"] = bundled_pob
    bundle_text = json.dumps(bundle_cfg, ensure_ascii=False)
    (bundle / "config.json").write_text(bundle_text, encoding="utf-8")
    (writable / "config.json").write_text(
        json.dumps(
            {
                "pobPath": "/user/pob",
                "pobDir": "/user/pob-dir",
                "league": "Лига пользователя",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    r = client.post("/api/settings", json={"pobPath": pob_path})

    assert r.status_code == 200
    assert r.json() == {
        "ok": True,
        "pobPath": bundled_pob,
        "league": "Лига пользователя",
        "restart": False,
        "effectivePob": None,
    }
    saved = json.loads((writable / "config.json").read_text(encoding="utf-8"))
    assert saved == {"league": "Лига пользователя"}
    assert (bundle / "config.json").read_text(encoding="utf-8") == bundle_text
    got = client.get("/api/settings").json()
    assert set(got) == {
        "ok",
        "pobPath",
        "detectedPob",
        "effectivePob",
        "league",
        "divineRate",
        "pobAvailable",
        "pobError",
        "buildPath",
    }
    assert got["pobPath"] == bundled_pob
    assert got["league"] == "Лига пользователя"


def test_settings_post_new_pob_path_migrates_user_pob_dir_and_restarts(
    client, monkeypatch, tmp_path
):
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    old_pob = tmp_path / "old-pob"
    old_pob.mkdir()
    (old_pob / "lua51.dll").write_text("", encoding="utf-8")
    new_pob = tmp_path / "new-pob"
    bundle_text = json.dumps({"buildPath": "bundle.xml"}, ensure_ascii=False)
    (bundle / "config.json").write_text(bundle_text, encoding="utf-8")
    (writable / "config.json").write_text(
        json.dumps({"pobDir": str(old_pob)}, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    r = client.post("/api/settings", json={"pobPath": str(new_pob)})

    assert r.status_code == 200
    assert r.json() == {
        "ok": True,
        "pobPath": str(new_pob),
        "league": settingsmod.DEFAULTS["league"],
        "restart": True,
        "effectivePob": None,
    }
    saved = json.loads((writable / "config.json").read_text(encoding="utf-8"))
    assert saved == {"pobPath": str(new_pob)}
    assert (bundle / "config.json").read_text(encoding="utf-8") == bundle_text
    got = client.get("/api/settings").json()
    assert set(got) == {
        "ok",
        "pobPath",
        "detectedPob",
        "effectivePob",
        "league",
        "divineRate",
        "pobAvailable",
        "pobError",
        "buildPath",
    }
    assert got["pobPath"] == str(new_pob)


def test_settings_post_same_pob_path_does_not_restart(client, monkeypatch, tmp_path):
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    pob = tmp_path / "pob"
    pob.mkdir()
    (pob / "lua51.dll").write_text("", encoding="utf-8")
    (bundle / "config.json").write_text(
        json.dumps({"buildPath": "bundle.xml"}, ensure_ascii=False),
        encoding="utf-8",
    )
    (writable / "config.json").write_text(
        json.dumps({"pobPath": str(pob)}, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    r = client.post("/api/settings", json={"pobPath": str(pob)})

    assert r.status_code == 200
    assert r.json() == {
        "ok": True,
        "pobPath": str(pob),
        "league": settingsmod.DEFAULTS["league"],
        "restart": False,
        "effectivePob": str(pob),
    }


def test_log_returns_tail_of_200_lines_and_data_dir(client, isolated_writable):
    lines = [f"строка {number}\n" for number in range(1, 251)]
    (isolated_writable / "poe.log").write_text("".join(lines), encoding="utf-8")

    r = client.get("/api/log")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["text"] == "".join(lines[-200:])
    assert len(body["text"].splitlines()) == 200
    assert body["path"] == str(isolated_writable)


def test_debug_paths_probes_only_temporary_candidates(client, monkeypatch, tmp_path):
    writable = tmp_path / "writable"
    bundle = tmp_path / "bundle"
    pawn_tmp = tmp_path / "pawn-tmp"
    temp = tmp_path / "temp"
    tmp = tmp_path / "tmp"
    tmpdir = tmp_path / "tmpdir"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PAWN_TMP", str(pawn_tmp))
    monkeypatch.setenv("TEMP", str(temp))
    monkeypatch.setenv("TMP", str(tmp))
    monkeypatch.setenv("TMPDIR", str(tmpdir))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))

    r = client.get("/api/debug-paths")
    assert r.status_code == 200
    body = r.json()
    assert body["frozen"] is False
    assert body["bundle"] == str(bundle)
    assert body["writable"] == str(writable)
    assert body["pawn_tmp_env"] == str(pawn_tmp)
    assert body["temp_env"] == {
        "TEMP": str(temp),
        "TMP": str(tmp),
        "TMPDIR": str(tmpdir),
    }
    expected_candidates = {
        str(pawn_tmp),
        os.path.join(str(writable), "tmp"),
        str(temp),
        os.path.join(str(bundle), "tmp"),
        os.getcwd(),
    }
    assert set(body["probes"]) == expected_candidates
    assert set(body["probes"].values()) == {"ok"}
    assert body["write_ok"] is True
    assert body["exists"] is True
    assert isinstance(body["tmp_listing"], list)


def test_debug_pob_reports_pob_dir_and_lua_error_on_fake_engine(client):
    r = client.get("/api/debug-pob")
    assert r.status_code == 200
    body = r.json()
    assert body["pob_dir"] == sys.modules["pob_calc"].POB
    assert body["cwd"] == os.getcwd()
    assert body["lua_error"]


def test_debug_pob_returns_lua_types_when_engine_answers(client, monkeypatch):
    expected = {
        "pob_dir": "/fake/PathOfBuilding",
        "cwd": os.getcwd(),
        "lua_types": "function/table/function",
    }

    monkeypatch.setattr(pobmod, "diagnostics", lambda: dict(expected))
    r = client.get("/api/debug-pob")
    assert r.status_code == 200
    assert r.json() == expected
    assert not hasattr(mainmod, "_lua_global")
    assert "pob_calc" not in inspect.getsource(mainmod)


def _plant_rebuild_data_files(writable):
    """Кладёт данные-сентинелы, чтобы проверить, что ошибка их не тронула."""
    data = writable / "data"
    data.mkdir()
    bases = data / "bases.json"
    gems = data / "gems.json"
    bases.write_text('{"sentinel": "bases"}', encoding="utf-8")
    gems.write_text('{"sentinel": "gems"}', encoding="utf-8")
    return bases, gems


def test_rebuild_returns_counts_and_resets_caches(client, monkeypatch):
    calls = []
    pob_dir = r"E:\fake\PathOfBuilding-PoE2"
    bases = {
        "Iron Ring": {
            "slot": "Ring",
            "armour": 10,
            "evasion": 20,
            "es": 30,
            "reqLevel": 12,
        }
    }
    gems = {
        "Fireball": {
            "kind": "skill",
            "gemId": "Metadata/Items/Gems/SkillGemFireball",
            "skillId": "Fireball",
            "variant": "",
            "tags": ["spell", "fire"],
        }
    }

    def fake_configured_path():
        calls.append(("configured_path",))
        return pob_dir

    def fake_parse_bases(path):
        calls.append(("parse_bases", path))
        return bases

    def fake_gems():
        calls.append(("gems",))
        return gems

    def fake_write_bases(rows):
        calls.append(("write_bases", rows))
        return 3

    def fake_write_gems(rows):
        calls.append(("write_gems", rows))
        return 5

    def fake_subprocess_run(*_args, **_kwargs):
        raise AssertionError("subprocess не должен запускаться при пересборке")

    monkeypatch.setattr(pobmod, "configured_path", fake_configured_path)
    monkeypatch.setattr(baserebuild, "parse_bases", fake_parse_bases)
    monkeypatch.setattr(pobmod, "gems", fake_gems)
    monkeypatch.setattr(datasetsmod, "write_bases", fake_write_bases)
    monkeypatch.setattr(datasetsmod, "write_gems", fake_write_gems)
    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)
    parser._db_cache = {"stale": True}
    devmod._gems = {"stale": True}
    calls.clear()

    r = client.post("/api/rebuild")

    assert r.status_code == 200
    assert r.json() == {"ok": True, "bases": 3, "gems": 5}
    names = [call[0] for call in calls]
    assert names.count("configured_path") == 1
    assert names.count("parse_bases") == 1
    assert names.count("gems") == 1
    assert names.count("write_bases") == 1
    assert names.count("write_gems") == 1
    assert names.index("configured_path") < names.index("parse_bases")
    assert names.index("parse_bases") < names.index("write_bases")
    assert names.index("parse_bases") < names.index("write_gems")
    assert names.index("gems") < names.index("write_bases")
    assert names.index("gems") < names.index("write_gems")
    assert ("parse_bases", pob_dir) in calls
    assert ("write_bases", bases) in calls
    assert ("write_gems", gems) in calls
    assert parser._db_cache is None
    assert devmod._gems is None


@pytest.mark.parametrize(
    "failure",
    [
        "configured_path_none",
        "configured_path_empty",
        "configured_path_raises",
        "parse_bases",
        "gems",
    ],
)
def test_rebuild_returns_data_error_in_json(client, monkeypatch, isolated_writable, failure):
    calls = []
    pob_dir = r"E:\fake\PathOfBuilding-PoE2"
    bases = {"Iron Ring": {"slot": "Ring", "armour": 10, "evasion": 20, "es": 30, "reqLevel": 12}}
    gems = {"Fireball": {"kind": "skill"}}
    bases_file, gems_file = _plant_rebuild_data_files(isolated_writable)
    bases_before = bases_file.read_text(encoding="utf-8")
    gems_before = gems_file.read_text(encoding="utf-8")

    def fake_configured_path():
        calls.append(("configured_path",))
        if failure == "configured_path_none":
            return None
        if failure == "configured_path_empty":
            return ""
        if failure == "configured_path_raises":
            raise RuntimeError("путь PoB недоступен")
        return pob_dir

    def fake_parse_bases(path):
        calls.append(("parse_bases", path))
        if failure == "parse_bases":
            raise FileNotFoundError(f"нет папки баз PoB: {path}/Data/Bases")
        return bases

    def fake_gems():
        calls.append(("gems",))
        if failure == "gems":
            raise RuntimeError("Lua не отдал справочник камней")
        return gems

    def fake_write_bases(rows):
        calls.append(("write_bases", rows))
        return len(rows)

    def fake_write_gems(rows):
        calls.append(("write_gems", rows))
        return len(rows)

    monkeypatch.setattr(pobmod, "configured_path", fake_configured_path)
    monkeypatch.setattr(baserebuild, "parse_bases", fake_parse_bases)
    monkeypatch.setattr(pobmod, "gems", fake_gems)
    monkeypatch.setattr(datasetsmod, "write_bases", fake_write_bases)
    monkeypatch.setattr(datasetsmod, "write_gems", fake_write_gems)
    parser_sentinel = {"stale": "parser"}
    dev_sentinel = {"stale": "dev"}
    parser._db_cache = parser_sentinel
    devmod._gems = dev_sentinel
    calls.clear()

    r = client.post("/api/rebuild")

    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    assert isinstance(body["error"], str)
    assert body["error"]
    assert set(body) == {"ok", "error", "code"}
    if failure in ("configured_path_none", "configured_path_empty"):
        assert body["code"] == "pob_not_found"
        assert body["error"] == "Path of Building не найден: проверьте путь в настройках"
    elif failure == "configured_path_raises":
        assert body["code"] == "pob_not_found"
        assert body["error"] == "путь PoB недоступен"
    elif failure == "parse_bases":
        assert body["code"] == "bases_missing"
        assert body["error"] == f"нет папки баз PoB: {pob_dir}/Data/Bases"
    elif failure == "gems":
        assert body["code"] == "lua_failed"
        assert body["error"] == "Lua не отдал справочник камней"
    names = [call[0] for call in calls]
    assert "write_bases" not in names
    assert "write_gems" not in names
    if failure in ("configured_path_none", "configured_path_empty", "configured_path_raises"):
        assert "parse_bases" not in names
        assert "gems" not in names
    assert parser._db_cache is parser_sentinel
    assert devmod._gems is dev_sentinel
    assert bases_file.read_text(encoding="utf-8") == bases_before
    assert gems_file.read_text(encoding="utf-8") == gems_before


@pytest.mark.parametrize("failing_write", ["write_bases", "write_gems"])
def test_rebuild_returns_error_and_keeps_caches_when_write_fails(
    client, monkeypatch, isolated_writable, failing_write
):
    calls = []
    pob_dir = r"E:\fake\PathOfBuilding-PoE2"
    bases = {"Iron Ring": {"slot": "Ring", "armour": 10, "evasion": 20, "es": 30, "reqLevel": 12}}
    gems = {"Fireball": {"kind": "skill"}}
    bases_file, gems_file = _plant_rebuild_data_files(isolated_writable)
    bases_before = bases_file.read_text(encoding="utf-8")
    gems_before = gems_file.read_text(encoding="utf-8")

    def fake_configured_path():
        calls.append(("configured_path",))
        return pob_dir

    def fake_parse_bases(path):
        calls.append(("parse_bases", path))
        return bases

    def fake_gems():
        calls.append(("gems",))
        return gems

    def fake_write_bases(rows):
        calls.append(("write_bases", rows))
        if failing_write == "write_bases":
            raise OSError("не удалось записать bases.json")
        return 3

    def fake_write_gems(rows):
        calls.append(("write_gems", rows))
        if failing_write == "write_gems":
            raise OSError("не удалось записать gems.json")
        return 5

    monkeypatch.setattr(pobmod, "configured_path", fake_configured_path)
    monkeypatch.setattr(baserebuild, "parse_bases", fake_parse_bases)
    monkeypatch.setattr(pobmod, "gems", fake_gems)
    monkeypatch.setattr(datasetsmod, "write_bases", fake_write_bases)
    monkeypatch.setattr(datasetsmod, "write_gems", fake_write_gems)
    parser_sentinel = {"stale": "parser"}
    dev_sentinel = {"stale": "dev"}
    parser._db_cache = parser_sentinel
    devmod._gems = dev_sentinel
    calls.clear()

    r = client.post("/api/rebuild")

    assert r.status_code == 200
    body = r.json()
    assert body == {
        "ok": False,
        "error": (
            "не удалось записать bases.json"
            if failing_write == "write_bases"
            else "не удалось записать gems.json"
        ),
        "code": "write_failed",
    }
    assert failing_write in [call[0] for call in calls]
    assert parser._db_cache is parser_sentinel
    assert devmod._gems is dev_sentinel
    assert bases_file.read_text(encoding="utf-8") == bases_before
    assert gems_file.read_text(encoding="utf-8") == gems_before


def test_rebuild_handler_does_not_use_legacy_path():
    from corepy.app import system as systemmod

    source = inspect.getsource(systemmod.SystemService.rebuild)
    for token in ("subprocess", "POB_DIR", "gen-gems", "rebuild_all"):
        assert token not in source


def test_gen_gems_script_is_removed():
    assert not (Path(__file__).resolve().parents[1] / "tools" / "gen-gems.py").exists()


def test_overlay_settings_get_returns_four_state_fields(client, isolated_writable):
    _write_user_config(
        isolated_writable,
        overlayEnabled=False,
        overlayLocked=False,
        overlayX=120,
        overlayY=340,
    )
    r = client.get("/api/overlay/settings")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["overlayEnabled"] is False
    assert body["overlayLocked"] is False
    assert body["overlayX"] == 120
    assert body["overlayY"] == 340


def test_overlay_settings_post_changes_enabled_and_locked(client, isolated_writable):
    r = client.post("/api/overlay/settings", json={"enabled": False, "locked": False})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["overlayEnabled"] is False
    assert body["overlayLocked"] is False
    saved = json.loads((isolated_writable / "config.json").read_text(encoding="utf-8"))
    assert saved["overlayEnabled"] is False
    assert saved["overlayLocked"] is False

    r = client.post("/api/overlay/settings", json={"enabled": True, "locked": True})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["overlayEnabled"] is True
    assert body["overlayLocked"] is True


def test_overlay_post_starts_process_with_payload(client, monkeypatch):
    launched = []

    def fake_popen(cmd, **kwargs):
        launched.append((cmd, kwargs))

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    monkeypatch.setattr(paths, "FROZEN", False)
    payload = {
        "verdict": "yes",
        "label": "Кольцо",
        "name": "Test Ring",
        "reasons": ["+50 to maximum Life", "+40% to Cold Resistance"],
        "seconds": 12,
    }
    r = client.post("/api/overlay", json=payload)
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert len(launched) == 1
    cmd, kwargs = launched[0]
    assert cmd[:3] == [sys.executable, "-m", "corepy.overlay_app"]
    sent = json.loads(cmd[3])
    assert sent["verdict"] == "yes"
    assert sent["label"] == "Кольцо"
    assert sent["name"] == "Test Ring"
    assert sent["reasons"] == payload["reasons"]
    assert sent["seconds"] == 12
    assert sent["position"] == {}
    assert kwargs["cwd"] == str(ROOT)
    assert kwargs["creationflags"] == 0x08000000


def test_overlay_post_uses_exe_flag_when_frozen(client, monkeypatch, isolated_writable):
    launched = []

    def fake_popen(cmd, **kwargs):
        launched.append((cmd, kwargs))

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    monkeypatch.setattr(paths, "FROZEN", True)
    r = client.post("/api/overlay", json={"verdict": "no"})
    assert r.status_code == 200
    assert r.json()["ok"] is True
    cmd, kwargs = launched[0]
    assert cmd[0] == sys.executable
    assert cmd[1] == "--overlay"
    sent = json.loads(cmd[2])
    assert sent["verdict"] == "no"
    assert kwargs["cwd"] == str(isolated_writable)
    assert kwargs["creationflags"] == 0x08000000


def test_overlay_post_skips_when_disabled(client, monkeypatch, isolated_writable):
    _write_user_config(isolated_writable, overlayEnabled=False)

    def fail_popen(*_args, **_kwargs):
        raise AssertionError("процесс оверлея не должен запускаться")

    monkeypatch.setattr(subprocess, "Popen", fail_popen)
    r = client.post("/api/overlay", json={"verdict": "yes"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["skipped"] == "оверлей выключен"


def test_overlay_post_returns_error_when_start_fails(client, monkeypatch):
    def fail_popen(*_args, **_kwargs):
        raise OSError("не удалось запустить процесс")

    monkeypatch.setattr(subprocess, "Popen", fail_popen)
    r = client.post("/api/overlay", json={"verdict": "yes"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    assert body["error"] == "не удалось запустить процесс"


def test_index_serves_html_with_seven_tabs(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/html; charset=utf-8"
    assert "PoE2Pawn" in r.text
    for tab in ("БИЛД", "РАЗБОР", "РАЗВИТИЕ", "ПЛАН ЗАКУПКИ", "ЭТАЛОН", "СРАВНЕНИЕ", "ПРЕДМЕТ"):
        assert tab in r.text


def test_app_js_and_styles_are_served(client):
    r = client.get("/app.js")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/javascript; charset=utf-8"
    assert r.content

    r = client.get("/styles.css")
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/css; charset=utf-8"
    assert r.content


def test_currency_icon_serves_existing_png(client):
    r = client.get("/assets/currency/chaos.png")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_currency_icon_returns_404_for_missing_and_without_extension(client):
    for name in ("no-such-icon.png", "chaos"):
        r = client.get(f"/assets/currency/{name}")
        assert r.status_code == 404
        assert r.json()["ok"] is False


@pytest.mark.parametrize("name", JS_MODULE_NAMES)
def test_js_module_is_served_with_javascript_media_type_and_file_content(client, name):
    expected = (Path(paths.BUNDLE) / "ui-web" / "js" / f"{name}.js").read_bytes()
    assert expected

    r = client.get(f"/js/{name}.js")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/javascript; charset=utf-8"
    assert r.content == expected


def test_js_module_returns_404_json_for_missing_file(client):
    r = client.get("/js/nope.js")
    assert r.status_code == 404
    assert r.json() == {"ok": False}


def test_js_module_returns_404_for_backslash_path_outside_ui_web_js(client):
    app_js = (Path(paths.BUNDLE) / "ui-web" / "app.js").read_bytes()

    r = client.get("/js/..%5Capp.js")
    assert r.status_code == 404
    assert r.json() == {"ok": False}
    assert r.content != app_js


def test_js_module_returns_404_for_slash_path_outside_ui_web_js(client):
    app_js = (Path(paths.BUNDLE) / "ui-web" / "app.js").read_bytes()

    r = client.get("/js/..%2Fapp.js")
    assert r.status_code == 404
    assert r.content != app_js


@pytest.mark.parametrize("path", ["/js/api.css", "/js/api"])
def test_js_route_does_not_serve_non_js_paths(client, path):
    api_js = (Path(paths.BUNDLE) / "ui-web" / "js" / "api.js").read_bytes()

    r = client.get(path)
    assert r.status_code == 404
    assert r.content != api_js


def test_unhandled_exception_returns_500_and_keeps_process_alive(error_client, monkeypatch, tmp_path):
    log_file = tmp_path / "poe.log"
    monkeypatch.setattr(applog, "_log_path", lambda: str(log_file))

    def fail_detect_pob():
        raise RuntimeError("подмена detect_pob")

    monkeypatch.setattr(settingsmod, "detect_pob", fail_detect_pob)
    r = error_client.get("/api/settings")
    assert r.status_code == 500
    body = r.json()
    assert body["ok"] is False
    assert body["error"].startswith("внутренняя ошибка: ")
    assert "подмена detect_pob" in body["error"]
    assert "RuntimeError" in log_file.read_text(encoding="utf-8")

    alive = error_client.get("/api/status")
    assert alive.status_code == 200
    assert alive.json()["ok"] is True


def test_invalid_request_body_returns_422(client):
    r = client.post("/api/settings", json={"divineRate": "не число"})
    assert r.status_code == 422
    assert "detail" in r.json()
