"""Точка входа PoE2Pawn: поднимает сервер, хоткей и окно интерфейса.

Работает и из исходников (`python -m corepy.launcher`), и внутри собранного
.exe (там же принимает флаги --overlay / --hotkey от основного процесса).
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 8788
BASE = f"http://127.0.0.1:{PORT}"


def _alive():
    try:
        with urllib.request.urlopen(f"{BASE}/api/status", timeout=2) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def _open_window():
    edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    if not os.path.exists(edge):
        edge = r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"
    if not os.path.exists(edge):
        edge = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    profile = os.path.join(os.environ.get("LOCALAPPDATA", "."), "PoE2Pawn", "ui-profile")
    try:
        subprocess.Popen([edge, f"--app={BASE}/", "--window-size=1240,860",
                          f"--user-data-dir={profile}", "--no-first-run"])
    except Exception:  # noqa: BLE001
        import webbrowser
        webbrowser.open(BASE + "/")


def _spawn_self(flag, arg=None):
    """Запускает вспомогательный процесс (оверлей/хоткей) правильным способом."""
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


def main():
    args = sys.argv[1:]

    # режимы, которые использует основной процесс
    if args and args[0] == "--overlay":
        from corepy import overlay_app
        sys.argv = ["overlay_app", args[1]]
        overlay_app.main()
        return 0
    if args and args[0] == "--hotkey":
        from corepy import hotkey_app
        sys.argv = ["hotkey_app", args[1] if len(args) > 1 else "ctrl+shift+d"]
        return hotkey_app.main()

    if not _alive():
        _spawn_self("--hotkey", "ctrl+shift+d")
        _open_window()
        run_server()
        return 0

    _open_window()
    return 0


if __name__ == "__main__":
    # важно для собранного .exe: без этого дочерние процессы снова стартуют exe
    import multiprocessing
    multiprocessing.freeze_support()
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
