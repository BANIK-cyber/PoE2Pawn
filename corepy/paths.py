"""Пути приложения: отдельно «что упаковано» и «куда писать».

В исходниках оба пути — корень репозитория. В собранном .exe ресурсы лежат
внутри архива (sys._MEIPASS, только чтение), а данные пользователя — в
%LOCALAPPDATA%\\PoE2Pawn.
"""
import os
import sys

FROZEN = bool(getattr(sys, "frozen", False))

BUNDLE = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

APP_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "PoE2Pawn")
WRITABLE = APP_DIR if FROZEN else BUNDLE


def res(*parts):
    """Путь к ресурсу внутри пакета (только чтение)."""
    return os.path.join(BUNDLE, *parts)


def data_file(name):
    """Файл данных: сначала пользовательская копия, потом упакованная."""
    user = os.path.join(WRITABLE, "data", name)
    if os.path.exists(user):
        return user
    return res("data", name)


def data_write(name):
    """Файл данных для записи (всегда в пользовательской папке)."""
    path = os.path.join(WRITABLE, "data", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def config_path():
    user = os.path.join(WRITABLE, "config.json")
    if os.path.exists(user):
        return user
    bundled = res("config.json")
    return bundled if os.path.exists(bundled) else user


def builds_dir():
    path = os.path.join(WRITABLE, "data", "builds")
    os.makedirs(path, exist_ok=True)
    return path


def ui_file(name):
    return res("ui-web", name)


def asset(*parts):
    return res("assets", *parts)


def _can_write(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, "wtest.tmp")
        with open(probe, "wb") as f:
            f.write(b"ok")
        os.remove(probe)
        return True
    except Exception:  # noqa: BLE001
        return False


def tmp_dir():
    """Первый каталог, куда реально можно писать.

    Порядок: пользовательский, системный TEMP, папка рядом с приложением, cwd.
    """
    candidates = [
        os.environ.get("PAWN_TMP"),
        os.path.join(WRITABLE, "tmp"),
        os.environ.get("TEMP"),
        os.environ.get("TMP"),
        os.path.join(BUNDLE, "tmp"),
        os.getcwd(),
    ]
    for cand in candidates:
        if cand and _can_write(cand):
            return cand
    return os.path.join(BUNDLE, "tmp")
