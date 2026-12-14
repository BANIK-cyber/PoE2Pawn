"""Точечные тесты изменённых веток desktop-модулей, перенесённых в этапе 2.4."""
import json
import os
import sys
import types

from corepy.app import overlay as app_overlay
from corepy.desktop import launcher, native_window, overlay_app


class _FakeWidget:
    def __init__(self, *_args, **_kwargs):
        self.bindings = {}

    def pack(self, *_args, **_kwargs):
        pass

    def bind(self, sequence, callback):
        self.bindings.setdefault(sequence, []).append(callback)


class _FakeRoot(_FakeWidget):
    def __init__(self):
        super().__init__()
        self.geometry_calls = []
        self.after_calls = []

    def title(self, *_args):
        pass

    def overrideredirect(self, *_args):
        pass

    def attributes(self, *_args):
        pass

    def configure(self, *_args, **_kwargs):
        pass

    def update_idletasks(self):
        pass

    def winfo_reqwidth(self):
        return 400

    def winfo_reqheight(self):
        return 200

    def winfo_screenwidth(self):
        return 1920

    def winfo_screenheight(self):
        return 1080

    def winfo_x(self):
        return 11

    def winfo_y(self):
        return 22

    def geometry(self, value):
        self.geometry_calls.append(value)

    def after(self, ms, callback):
        self.after_calls.append((ms, callback))

    def mainloop(self):
        pass

    def destroy(self):
        pass


def test_overlay_unlocked_drag_callbacks_save_position(monkeypatch):
    """Незакреплённый оверлей: перетаскивание и сохранение позиции по отпусканию."""
    roots = []

    def make_root():
        root = _FakeRoot()
        roots.append(root)
        return root

    monkeypatch.setattr(overlay_app.tk, "Tk", make_root)
    monkeypatch.setattr(overlay_app.tk, "Frame", _FakeWidget)
    monkeypatch.setattr(overlay_app.tk, "Label", _FakeWidget)
    monkeypatch.setattr(
        app_overlay, "get",
        lambda: {"overlayEnabled": True, "overlayLocked": False},
    )
    saved = []
    monkeypatch.setattr(app_overlay, "save_position", lambda x, y: saved.append((x, y)))
    monkeypatch.setattr(
        sys, "argv",
        ["overlay_app", json.dumps({"verdict": "yes", "name": "Меч", "seconds": 1})],
    )

    overlay_app.main()

    root = roots[0]
    event = types.SimpleNamespace(x_root=5, y_root=6)
    root.bindings["<Button-1>"][0](event)
    move = types.SimpleNamespace(x_root=10, y_root=20)
    root.bindings["<B1-Motion>"][0](move)
    assert root.geometry_calls[-1] == "+16+36"
    root.bindings["<ButtonRelease-1>"][0](None)
    assert saved == [(11, 22)]


def test_launcher_main_alive_without_window_fallback_opens_window(monkeypatch):
    """Сервер жив, но окно не поднято и нативного окна нет — открываем окно браузера."""
    calls = []
    monkeypatch.setattr(launcher, "_single_instance", lambda: (123, True))
    monkeypatch.setattr(launcher, "_alive", lambda: True)
    monkeypatch.setattr(launcher, "_focus_window", lambda: False)
    monkeypatch.setattr(launcher, "_native_window", lambda: False)
    monkeypatch.setattr(launcher, "_open_window", lambda: calls.append("open"))
    monkeypatch.setattr(
        launcher.ctypes, "windll",
        types.SimpleNamespace(
            kernel32=types.SimpleNamespace(
                ReleaseMutex=lambda handle: calls.append(("release", handle))
            )
        ),
    )

    assert launcher.main() == 0
    assert calls == ["open", ("release", 123)]


def test_launcher_main_alive_with_existing_window_only_focuses(monkeypatch):
    """Сервер жив и окно найдено — только поднимаем его, новое окно не открываем."""
    calls = []
    monkeypatch.setattr(launcher, "_single_instance", lambda: (789, True))
    monkeypatch.setattr(launcher, "_alive", lambda: True)
    monkeypatch.setattr(launcher, "_focus_window", lambda: calls.append("focus") or True)
    monkeypatch.setattr(launcher, "_native_window", lambda: calls.append("native") or False)
    monkeypatch.setattr(launcher, "_open_window", lambda: calls.append("open"))
    monkeypatch.setattr(
        launcher.ctypes, "windll",
        types.SimpleNamespace(
            kernel32=types.SimpleNamespace(
                ReleaseMutex=lambda handle: calls.append(("release", handle))
            )
        ),
    )

    assert launcher.main() == 0
    assert calls == ["focus", ("release", 789)]


def test_launcher_main_first_run_without_native_opens_window_and_server(monkeypatch):
    """Первый запуск без нативного окна: хоткей, окно и сервер."""
    calls = []
    monkeypatch.setattr(launcher, "_single_instance", lambda: (456, True))
    monkeypatch.setattr(launcher, "_alive", lambda: False)
    monkeypatch.setattr(launcher, "_spawn_self", lambda *a: calls.append(("spawn", a)))
    monkeypatch.setattr(launcher, "_native_window", lambda: False)
    monkeypatch.setattr(launcher, "_open_window", lambda: calls.append("open"))
    monkeypatch.setattr(launcher, "run_server", lambda: calls.append("server"))
    monkeypatch.setattr(
        launcher.ctypes, "windll",
        types.SimpleNamespace(
            kernel32=types.SimpleNamespace(
                ReleaseMutex=lambda handle: calls.append(("release", handle))
            )
        ),
    )

    assert launcher.main() == 0
    assert calls == [
        ("spawn", ("--hotkey", "ctrl+shift+d")),
        "open",
        "server",
        ("release", 456),
    ]


def test_native_window_run_restores_cwd(monkeypatch):
    """После показа окна рабочий каталог возвращается на прежний."""
    monkeypatch.setattr(native_window, "_wait_server", lambda *_a, **_k: True)

    class FakeThread:
        def __init__(self, target=None, daemon=None):
            self.target = target
            self.daemon = daemon

        def start(self):
            pass

    monkeypatch.setattr(native_window.threading, "Thread", FakeThread)
    fake_webview = types.ModuleType("webview")
    windows = []
    fake_webview.create_window = lambda *a, **k: windows.append((a, k))
    fake_webview.start = lambda: None
    monkeypatch.setitem(sys.modules, "webview", fake_webview)

    before = os.getcwd()
    assert native_window.run(host="127.0.0.1", port=1, title="PoE2Pawn") is True
    assert os.getcwd() == before
    assert windows
