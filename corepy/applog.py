"""Журнал приложения: пишет в userdata/poe.log, ротация на 1 МБ."""
import os
import traceback
from datetime import datetime

from . import paths

MAX_BYTES = 1024 * 1024


def _log_path():
    return os.path.join(paths.WRITABLE, "poe.log")


def log(message, level="info"):
    try:
        path = _log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > MAX_BYTES:
            try:
                os.replace(path, path + ".1")
            except Exception:  # noqa: BLE001
                pass
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{stamp} [{level}] {message}\n")
    except Exception:  # noqa: BLE001
        pass


def log_exc(where, exc):
    log(f"{where}: {type(exc).__name__}: {exc}", "error")
    try:
        with open(_log_path(), "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
    except Exception:  # noqa: BLE001
        pass


def tail(lines=200):
    path = _log_path()
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        data = f.readlines()
    return "".join(data[-lines:])
