"""Unit-тесты desktop-пакета: общая команда оверлея и точки входа."""
import importlib
import json
import multiprocessing
import runpy
import sys

import pytest

PAYLOAD = {
    "verdict": "yes",
    "label": "Кольцо",
    "name": "Test Ring",
    "reasons": ["+50 to maximum Life", "+40% to Cold Resistance"],
    "seconds": 12,
    "position": {"x": 120, "y": 340},
    "force": True,
}


@pytest.fixture
def overlay_command():
    from corepy.desktop import overlay_command as command

    return command


@pytest.mark.parametrize("frozen", [False, True], ids=["source", "frozen"])
def test_overlay_command_uses_paths_frozen_by_default(
    monkeypatch, frozen, overlay_command
):
    from corepy.store import paths

    monkeypatch.setattr(paths, "FROZEN", frozen)

    cmd = overlay_command({})

    prefix = (
        [sys.executable, "--overlay"]
        if frozen
        else [sys.executable, "-m", "corepy.overlay_app"]
    )
    assert cmd[: len(prefix)] == prefix
    assert len(cmd) == len(prefix) + 1
    assert json.loads(cmd[-1]) == {}


@pytest.mark.parametrize(
    ("paths_frozen", "frozen", "expected_prefix"),
    [
        (True, False, [sys.executable, "-m", "corepy.overlay_app"]),
        (False, True, [sys.executable, "--overlay"]),
    ],
    ids=["explicit-source", "explicit-frozen"],
)
def test_overlay_command_explicit_frozen_overrides_paths(
    monkeypatch, paths_frozen, frozen, expected_prefix, overlay_command
):
    from corepy.store import paths

    monkeypatch.setattr(paths, "FROZEN", paths_frozen)

    cmd = overlay_command(PAYLOAD, frozen=frozen)

    assert cmd[: len(expected_prefix)] == expected_prefix
    assert len(cmd) == len(expected_prefix) + 1
    assert json.loads(cmd[-1]) == PAYLOAD


def test_overlay_command_keeps_payload_whole_without_ascii_escaping(
    overlay_command,
):
    cmd = overlay_command(PAYLOAD, frozen=False)

    raw = cmd[-1]
    assert json.loads(raw) == PAYLOAD
    assert "Кольцо" in raw
    assert "\\u041a" not in raw


@pytest.mark.parametrize(
    ("wrapper_name", "desktop_name"),
    [
        ("corepy.launcher", "corepy.desktop.launcher"),
        ("corepy.overlay_app", "corepy.desktop.overlay_app"),
        ("corepy.hotkey_app", "corepy.desktop.hotkey_app"),
    ],
    ids=["launcher", "overlay", "hotkey"],
)
def test_wrapper_exports_main_from_desktop(wrapper_name, desktop_name):
    wrapper = importlib.import_module(wrapper_name)
    desktop = importlib.import_module(desktop_name)

    assert wrapper.main is desktop.main


def test_launcher_wrapper_main_exits_with_desktop_result(monkeypatch):
    desktop = importlib.import_module("corepy.desktop.launcher")
    calls = []
    monkeypatch.setattr(
        desktop, "main", lambda: calls.append("main") or 0
    )
    monkeypatch.setattr(
        multiprocessing,
        "freeze_support",
        lambda: calls.append("freeze"),
    )

    with pytest.raises(SystemExit) as exc:
        runpy.run_module("corepy.launcher", run_name="__main__")

    assert exc.value.code == 0
    assert calls == ["freeze", "main"]


def test_launcher_wrapper_keyboard_interrupt_exits_zero(monkeypatch):
    desktop = importlib.import_module("corepy.desktop.launcher")

    def interrupt():
        raise KeyboardInterrupt

    monkeypatch.setattr(desktop, "main", interrupt)
    monkeypatch.setattr(multiprocessing, "freeze_support", lambda: None)

    with pytest.raises(SystemExit) as exc:
        runpy.run_module("corepy.launcher", run_name="__main__")

    assert exc.value.code == 0


def test_hotkey_wrapper_exits_with_desktop_result(monkeypatch):
    desktop = importlib.import_module("corepy.desktop.hotkey_app")
    calls = []
    monkeypatch.setattr(
        desktop, "main", lambda: calls.append("main") or 0
    )

    with pytest.raises(SystemExit) as exc:
        runpy.run_module("corepy.hotkey_app", run_name="__main__")

    assert exc.value.code == 0
    assert calls == ["main"]


def test_overlay_wrapper_calls_desktop_main(monkeypatch):
    desktop = importlib.import_module("corepy.desktop.overlay_app")
    calls = []
    monkeypatch.setattr(desktop, "main", lambda: calls.append("main"))

    runpy.run_module("corepy.overlay_app", run_name="__main__")

    assert calls == ["main"]
