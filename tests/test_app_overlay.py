"""Сценарные unit-тесты app.overlay: состояние, настройки, позиция и запуск.

Без окон, реальных процессов, сети и данных оператора: каталоги состояния
временные, subprocess.Popen подменяется.
"""
import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from corepy.app import overlay
from corepy.store import config, paths

ROOT = Path(__file__).resolve().parents[1]

PAYLOAD = {
    "verdict": "yes",
    "label": "Кольцо",
    "name": "Test Ring",
    "reasons": ["+50 to maximum Life", "+40% to Cold Resistance"],
    "seconds": 12,
}


@pytest.fixture
def roots(monkeypatch, tmp_path):
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))
    return bundle, writable


@pytest.fixture
def hotkey_app():
    from corepy.desktop import hotkey_app as module

    return module


def _write_config(writable, data):
    (writable / "config.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )


def _read_config(writable):
    return json.loads((writable / "config.json").read_text(encoding="utf-8"))


def _record_popen(calls):
    def fake_popen(cmd, **kwargs):
        calls.append((cmd, kwargs))

    return fake_popen


def test_get_returns_default_overlay_state_without_config(roots):
    _bundle, _writable = roots

    assert overlay.get() == {
        "overlayEnabled": True,
        "overlayLocked": True,
        "overlayX": None,
        "overlayY": None,
    }


def test_get_reads_overlay_fields_and_coerces_flags(roots):
    _bundle, writable = roots
    _write_config(
        writable,
        {"overlayEnabled": 0, "overlayLocked": 1, "overlayX": 0, "overlayY": 0},
    )

    assert overlay.get() == {
        "overlayEnabled": False,
        "overlayLocked": True,
        "overlayX": 0,
        "overlayY": 0,
    }


def test_get_fills_missing_overlay_fields_with_defaults(roots):
    _bundle, writable = roots
    _write_config(writable, {"overlayX": 120})

    assert overlay.get() == {
        "overlayEnabled": True,
        "overlayLocked": True,
        "overlayX": 120,
        "overlayY": None,
    }


@pytest.mark.parametrize(
    ("value", "expected"),
    [(False, False), (True, True), (0, False), (1, True)],
)
def test_set_enabled_saves_flag_and_returns_state(roots, value, expected):
    _bundle, writable = roots

    result = overlay.set_enabled(value)

    assert result == {
        "overlayEnabled": expected,
        "overlayLocked": True,
        "overlayX": None,
        "overlayY": None,
    }
    assert _read_config(writable) == {"overlayEnabled": expected}


@pytest.mark.parametrize(("value", "expected"), [(False, False), (True, True)])
def test_set_locked_saves_flag_and_returns_state(roots, value, expected):
    _bundle, writable = roots

    result = overlay.set_locked(value)

    assert result == {
        "overlayEnabled": True,
        "overlayLocked": expected,
        "overlayX": None,
        "overlayY": None,
    }
    assert _read_config(writable) == {"overlayLocked": expected}


def test_save_position_stores_integers_in_config(roots):
    _bundle, writable = roots

    overlay.save_position("40", "320")

    assert overlay.get() == {
        "overlayEnabled": True,
        "overlayLocked": True,
        "overlayX": 40,
        "overlayY": 320,
    }
    assert _read_config(writable) == {"overlayX": 40, "overlayY": 320}


def test_service_state_returns_config_state(roots):
    _bundle, writable = roots
    _write_config(
        writable,
        {
            "overlayEnabled": False,
            "overlayLocked": False,
            "overlayX": 120,
            "overlayY": 340,
        },
    )
    service = overlay.OverlayService()

    assert service.state() == {
        "overlayEnabled": False,
        "overlayLocked": False,
        "overlayX": 120,
        "overlayY": 340,
    }


def test_service_update_enabled_only_saves_enabled(roots):
    _bundle, writable = roots
    service = overlay.OverlayService()

    result = service.update(enabled=False)

    assert result == {
        "overlayEnabled": False,
        "overlayLocked": True,
        "overlayX": None,
        "overlayY": None,
    }
    assert _read_config(writable) == {"overlayEnabled": False}


def test_service_update_locked_only_saves_locked(roots):
    _bundle, writable = roots
    service = overlay.OverlayService()

    result = service.update(locked=False)

    assert result == {
        "overlayEnabled": True,
        "overlayLocked": False,
        "overlayX": None,
        "overlayY": None,
    }
    assert _read_config(writable) == {"overlayLocked": False}


def test_service_update_both_changes_and_returns_combined_state(roots):
    _bundle, writable = roots
    service = overlay.OverlayService()

    disabled = service.update(enabled=False, locked=False)

    assert disabled == {
        "overlayEnabled": False,
        "overlayLocked": False,
        "overlayX": None,
        "overlayY": None,
    }
    assert _read_config(writable) == {"overlayEnabled": False, "overlayLocked": False}

    enabled = service.update(enabled=True, locked=True)

    assert enabled == {
        "overlayEnabled": True,
        "overlayLocked": True,
        "overlayX": None,
        "overlayY": None,
    }
    assert _read_config(writable) == {"overlayEnabled": True, "overlayLocked": True}


def test_service_update_without_changes_returns_state_and_does_not_save(
    roots, monkeypatch
):
    _bundle, writable = roots
    _write_config(
        writable,
        {"overlayEnabled": False, "overlayLocked": False, "overlayX": 120},
    )
    service = overlay.OverlayService()

    def fail_save(_changes):
        raise AssertionError("update без изменений не должен писать конфиг")

    monkeypatch.setattr(config, "save", fail_save)

    result = service.update()

    assert result == {
        "overlayEnabled": False,
        "overlayLocked": False,
        "overlayX": 120,
        "overlayY": None,
    }


def test_service_save_position_writes_config(roots):
    _bundle, writable = roots
    service = overlay.OverlayService()

    service.save_position("40", "320")

    assert service.state() == {
        "overlayEnabled": True,
        "overlayLocked": True,
        "overlayX": 40,
        "overlayY": 320,
    }
    assert _read_config(writable) == {"overlayX": 40, "overlayY": 320}


def test_launch_skips_when_overlay_is_disabled(roots, monkeypatch):
    _bundle, _writable = roots
    overlay.set_enabled(False)
    monkeypatch.setattr(paths, "FROZEN", False)

    def fail_popen(*_args, **_kwargs):
        raise AssertionError("выключенный оверлей не запускает процесс")

    monkeypatch.setattr(subprocess, "Popen", fail_popen)

    assert overlay.OverlayService().launch(dict(PAYLOAD)) == {
        "ok": True,
        "skipped": "оверлей выключен",
    }


def test_launch_source_uses_module_command_and_repo_root(roots, monkeypatch):
    _bundle, _writable = roots
    monkeypatch.setattr(paths, "FROZEN", False)
    launched = []
    monkeypatch.setattr(subprocess, "Popen", _record_popen(launched))

    result = overlay.OverlayService().launch(dict(PAYLOAD))

    assert result == {"ok": True}
    assert len(launched) == 1
    cmd, kwargs = launched[0]
    assert len(cmd) == 4
    assert cmd[:3] == [sys.executable, "-m", "corepy.overlay_app"]
    assert "Кольцо" in cmd[3]
    assert json.loads(cmd[3]) == {**PAYLOAD, "position": {}}
    assert os.path.normcase(os.path.abspath(kwargs["cwd"])) == os.path.normcase(
        str(ROOT)
    )
    assert kwargs["creationflags"] == 0x08000000


def test_launch_uses_explicit_root_and_overlay_position(roots, monkeypatch, tmp_path):
    _bundle, writable = roots
    _write_config(writable, {"overlayX": 120, "overlayY": 340})
    monkeypatch.setattr(paths, "FROZEN", False)
    launched = []
    monkeypatch.setattr(subprocess, "Popen", _record_popen(launched))
    root_dir = tmp_path / "overlay-root"

    result = overlay.OverlayService(root=str(root_dir)).launch(dict(PAYLOAD))

    assert result == {"ok": True}
    assert len(launched) == 1
    cmd, kwargs = launched[0]
    assert cmd[:3] == [sys.executable, "-m", "corepy.overlay_app"]
    assert json.loads(cmd[3]) == {
        **PAYLOAD,
        "position": {"x": 120, "y": 340},
    }
    assert kwargs["cwd"] == str(root_dir)
    assert kwargs["creationflags"] == 0x08000000


@pytest.mark.parametrize(
    "cfg",
    [{}, {"overlayX": 120}, {"overlayY": 340}],
)
def test_launch_sends_empty_position_unless_both_coordinates_are_set(
    roots, monkeypatch, cfg
):
    _bundle, writable = roots
    _write_config(writable, cfg)
    monkeypatch.setattr(paths, "FROZEN", False)
    launched = []
    monkeypatch.setattr(subprocess, "Popen", _record_popen(launched))

    overlay.OverlayService().launch(dict(PAYLOAD))

    cmd, _kwargs = launched[0]
    assert json.loads(cmd[3])["position"] == {}


def test_launch_sends_zero_position_when_both_coordinates_are_zero(roots, monkeypatch):
    _bundle, writable = roots
    _write_config(writable, {"overlayX": 0, "overlayY": 0})
    monkeypatch.setattr(paths, "FROZEN", False)
    launched = []
    monkeypatch.setattr(subprocess, "Popen", _record_popen(launched))

    overlay.OverlayService().launch(dict(PAYLOAD))

    cmd, _kwargs = launched[0]
    assert json.loads(cmd[3])["position"] == {"x": 0, "y": 0}


def test_launch_frozen_uses_exe_flag_and_writable_cwd(roots, monkeypatch):
    _bundle, writable = roots
    monkeypatch.setattr(paths, "FROZEN", True)
    launched = []
    monkeypatch.setattr(subprocess, "Popen", _record_popen(launched))

    result = overlay.OverlayService().launch(dict(PAYLOAD))

    assert result == {"ok": True}
    assert len(launched) == 1
    cmd, kwargs = launched[0]
    assert len(cmd) == 3
    assert cmd[:2] == [sys.executable, "--overlay"]
    assert json.loads(cmd[2]) == {**PAYLOAD, "position": {}}
    assert kwargs["cwd"] == str(writable)
    assert kwargs["creationflags"] == 0x08000000


def test_launch_returns_error_when_process_start_fails(roots, monkeypatch):
    _bundle, _writable = roots
    monkeypatch.setattr(paths, "FROZEN", False)

    def fail_popen(*_args, **_kwargs):
        raise OSError("не удалось запустить процесс")

    monkeypatch.setattr(subprocess, "Popen", fail_popen)

    assert overlay.OverlayService().launch(dict(PAYLOAD)) == {
        "ok": False,
        "error": "не удалось запустить процесс",
    }


def test_hotkey_toggles_enable_and_lock_through_app_overlay(
    roots, monkeypatch, hotkey_app
):
    _bundle, _writable = roots
    shown = []
    monkeypatch.setattr(hotkey_app, "show_overlay", shown.append)

    hotkey_app._toggle_overlay()
    hotkey_app._toggle_lock()

    assert shown == [
        {
            "verdict": "maybe",
            "label": "ОВЕРЛЕЙ ВЫКЛЮЧЕН",
            "name": "Ctrl+Shift+O — переключить",
            "reasons": [],
            "seconds": 4,
            "force": True,
        },
        {
            "verdict": "maybe",
            "label": "ОВЕРЛЕЙ МОЖНО ТАЩИТЬ МЫШЬЮ",
            "name": "Ctrl+Shift+P — закрепить/отпустить",
            "reasons": [],
            "seconds": 4,
            "force": True,
        },
    ]
    assert overlay.get() == {
        "overlayEnabled": False,
        "overlayLocked": False,
        "overlayX": None,
        "overlayY": None,
    }


@pytest.mark.parametrize(
    ("frozen", "expected_prefix"),
    [
        (False, [sys.executable, "-m", "corepy.overlay_app"]),
        (True, [sys.executable, "--overlay"]),
    ],
    ids=["source", "frozen"],
)
def test_hotkey_show_overlay_uses_runtime_command(
    roots, monkeypatch, frozen, expected_prefix, hotkey_app
):
    _bundle, _writable = roots
    monkeypatch.setattr(paths, "FROZEN", frozen)
    launched = []
    monkeypatch.setattr(subprocess, "Popen", _record_popen(launched))

    hotkey_app.show_overlay(dict(PAYLOAD))

    assert len(launched) == 1
    cmd, kwargs = launched[0]
    assert cmd[: len(expected_prefix)] == expected_prefix
    assert json.loads(cmd[-1]) == PAYLOAD
    assert "Кольцо" in cmd[-1]
    assert kwargs == {"creationflags": 0x08000000}


def test_hotkey_show_overlay_suppresses_process_start_errors(
    roots, monkeypatch, hotkey_app
):
    _bundle, _writable = roots
    monkeypatch.setattr(paths, "FROZEN", False)

    def fail_popen(*_args, **_kwargs):
        raise OSError("не удалось запустить процесс")

    monkeypatch.setattr(subprocess, "Popen", fail_popen)

    hotkey_app.show_overlay(dict(PAYLOAD))


@pytest.mark.parametrize("frozen", [False, True], ids=["source", "frozen"])
def test_api_overlay_and_hotkey_build_same_command_without_coordinates(
    roots, monkeypatch, frozen, hotkey_app
):
    _bundle, _writable = roots
    monkeypatch.setattr(paths, "FROZEN", frozen)
    payload = {**PAYLOAD, "position": {}}
    launched = []
    monkeypatch.setattr(subprocess, "Popen", _record_popen(launched))

    result = overlay.OverlayService().launch(dict(payload))
    hotkey_app.show_overlay(dict(payload))

    assert result == {"ok": True}
    assert len(launched) == 2
    api_cmd, api_kwargs = launched[0]
    hotkey_cmd, hotkey_kwargs = launched[1]
    assert api_cmd == hotkey_cmd
    assert api_kwargs["creationflags"] == 0x08000000
    assert hotkey_kwargs["creationflags"] == 0x08000000


def test_overlay_app_main_reads_state_from_app_overlay_without_window(
    roots, monkeypatch
):
    from corepy.desktop import overlay_app

    _bundle, _writable = roots
    overlay.set_enabled(False)
    monkeypatch.setattr(sys, "argv", ["overlay_app", json.dumps({"verdict": "yes"})])

    def fail_tk():
        raise AssertionError("окно оверлея не должно создаваться при выключенном оверлее")

    monkeypatch.setattr(overlay_app.tk, "Tk", fail_tk)

    overlay_app.main()


def _imported_names(path):
    package = list(path.relative_to(ROOT).with_suffix("").parts[:-1])
    names = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                up = node.level - 1
                base_parts = list(package[:-up] if up else package)
                if node.module:
                    base_parts.extend(node.module.split("."))
                base = ".".join(base_parts)
            else:
                base = node.module or ""
            if base:
                names.append(base)
            names.extend(
                f"{base}.{alias.name}" if base else alias.name
                for alias in node.names
                if alias.name != "*"
            )
    return names


def test_overlay_state_lives_in_app_and_desktop_launchers_import_it():
    assert not (ROOT / "corepy" / "overlay.py").exists()

    for relative in ("desktop/overlay_app.py", "desktop/hotkey_app.py"):
        imported = _imported_names(ROOT / "corepy" / relative)
        assert "corepy.app.overlay" in imported, relative
        assert not any(
            entry == "corepy.overlay" or entry.startswith("corepy.overlay.")
            for entry in imported
        ), relative
