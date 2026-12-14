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
from corepy.main import app
from corepy.store import paths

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
}


def _project_routes():
    """Собирает пары «метод + путь» маршрутов проекта без служебных FastAPI."""
    routes = set()
    for route in app.routes:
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
    assert len(actual) == 39
    route_paths = {path for _method, path in actual}
    assert "/api/rates" not in route_paths
    assert not any(path.startswith("/js/") for path in route_paths)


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
    monkeypatch.setattr(mainmod.pobmod, "available", lambda: False)
    monkeypatch.setattr(
        mainmod.pobmod,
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

    monkeypatch.setattr(mainmod.pobmod, "diagnostics", lambda: dict(expected))
    r = client.get("/api/debug-pob")
    assert r.status_code == 200
    assert r.json() == expected
    assert not hasattr(mainmod, "_lua_global")
    assert "pob_calc" not in inspect.getsource(mainmod)


def test_rebuild_returns_counts_and_resets_caches(client, monkeypatch):
    calls = []

    def fake_rebuild_all():
        calls.append("called")
        return {"bases": 3, "gems": 5}

    def fake_subprocess_run(*_args, **_kwargs):
        raise AssertionError("настоящий gen-gems.py не должен запускаться")

    monkeypatch.setattr(mainmod.baserebuild, "rebuild_all", fake_rebuild_all)
    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)
    mainmod.parser._db_cache = {"stale": True}
    mainmod.devmod._gems = {"stale": True}

    r = client.post("/api/rebuild")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["bases"] == 3
    assert body["gems"] == 5
    assert calls == ["called"]
    assert mainmod.parser._db_cache is None
    assert mainmod.devmod._gems is None


def test_rebuild_returns_data_error_in_json(client, monkeypatch):
    def fake_rebuild_all():
        raise RuntimeError("нет папки баз PoB")

    monkeypatch.setattr(mainmod.baserebuild, "rebuild_all", fake_rebuild_all)
    r = client.post("/api/rebuild")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False
    assert body["error"] == "нет папки баз PoB"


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
    assert kwargs["cwd"] == mainmod.ROOT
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


def test_unhandled_exception_returns_500_and_keeps_process_alive(error_client, monkeypatch, tmp_path):
    log_file = tmp_path / "poe.log"
    monkeypatch.setattr(mainmod.applog, "_log_path", lambda: str(log_file))

    def fail_detect_pob():
        raise RuntimeError("подмена detect_pob")

    monkeypatch.setattr(mainmod.settingsmod, "detect_pob", fail_detect_pob)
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
