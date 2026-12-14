"""Точка входа PoE2Pawn: один экземпляр, сервер, хоткей и окно интерфейса.

Работает и из исходников (`python -m corepy.launcher`), и внутри собранного
.exe. Повторный запуск не открывает новое окно — поднимает уже открытое.
"""
import ctypes
import json
import os
import subprocess
import sys
import urllib.request

PORT = 8788
BASE = f"http://127.0.0.1:{PORT}"
MUTEX = "Global\\PoE2Pawn_single_instance"
ERROR_ALREADY_EXISTS = 183


def _alive():
    try:
        with urllib.request.urlopen(f"{BASE}/api/status", timeout=2) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def _appdata():
    from corepy.store import paths
    return paths.WRITABLE


def _open_window():
    """Открывает окно приложения.

    Важно: если браузер уже запущен с тем же профилем, флаг --app игнорируется и
    ссылка открывается обычной вкладкой. Поэтому берём отдельный профиль —
    тогда стартует свой процесс браузера, и окно действительно без адресной строки.
    """
    browser = None
    for cand in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if os.path.exists(cand):
            browser = cand
            break
    if not browser:
        import webbrowser
        webbrowser.open(BASE + "/")
        return

    profile = os.path.join(_appdata(), "ui-window")
    os.makedirs(profile, exist_ok=True)
    try:
        subprocess.Popen([
            browser,
            f"--app={BASE}/",
            f"--user-data-dir={profile}",
            "--window-size=1240,860",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=msEdgeWelcomePage,msEdgeAdblockOnboarding,msImplicitSignin",
            "--disable-sync",
            "--no-service-autorun",
            "--disable-background-networking",
        ])
    except Exception:  # noqa: BLE001
        import webbrowser
        webbrowser.open(BASE + "/")


def _focus_window():
    """Поднимает уже открытое окно вместо создания нового."""
    user32 = ctypes.windll.user32
    for title in ("PoE2Pawn", "PoE2Pawn — советник"):
        hwnd = user32.FindWindowW(None, title)
        if hwnd:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            return True
    return False


def _single_instance():
    handle = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX)
    already = ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS
    return handle, not already


def _spawn_self(flag, arg=None):
    frozen = bool(getattr(sys, "frozen", False))
    if frozen:
        cmd = [sys.executable, flag]
        if arg is not None:
            cmd.append(arg)
    else:
        target = {"--overlay": "corepy.overlay_app", "--hotkey": "corepy.hotkey_app"}[flag]
        cmd = [sys.executable, "-m", target]
        if arg is not None:
            cmd.append(arg)
    subprocess.Popen(cmd, creationflags=0x08000000)


def run_server():
    import uvicorn
    from corepy.main import app  # noqa: F401
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


def _native_window():
    """Пробует нативное окно WebView2; при неудаче возвращает False."""
    if not _native_preferred():
        return False
    try:
        from corepy import native_window
    except Exception:  # noqa: BLE001
        return False
    if not _alive():
        return False
    if not native_window.run(port=PORT):
        return False
    # окно закрыли — приложение должно завершиться целиком
    os._exit(0)


def _native_preferred():
    """Нативное окно включается флагом --native или переменной PAWN_NATIVE=1."""
    return ("--native" in sys.argv) or os.environ.get("PAWN_NATIVE") == "1"


def main():
    args = sys.argv[1:]

    if args and args[0] == "--overlay":
        from corepy import overlay_app
        sys.argv = ["overlay_app", args[1]]
        overlay_app.main()
        return 0
    if args and args[0] == "--hotkey":
        from corepy import hotkey_app
        sys.argv = ["hotkey_app", args[1] if len(args) > 1 else "ctrl+shift+d"]
        return hotkey_app.main()

    handle, owner = _single_instance()

    if not owner:
        # второй запуск: сервер уже работает, просто показываем окно
        if not _focus_window():
            _open_window()
        return 0

    try:
        if _alive():
            if not _focus_window():
                if not _native_window():
                    _open_window()
            return 0
        _spawn_self("--hotkey", "ctrl+shift+d")
        if not _native_window():
            _open_window()
            run_server()
    finally:
        try:
            ctypes.windll.kernel32.ReleaseMutex(handle)
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
