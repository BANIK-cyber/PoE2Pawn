"""Единые настройки приложения: config.json в пользовательской папке."""
import json
import os

from . import paths

DEFAULTS = {
    "pobPath": None,
    "league": "Conquerors of Wraeclast",
    "overlayEnabled": True,
    "overlayLocked": True,
    "overlayX": None,
    "overlayY": None,
    "buildPath": None,
}


def _user_path():
    os.makedirs(paths.WRITABLE, exist_ok=True)
    return os.path.join(paths.WRITABLE, "config.json")


def _read(path):
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def load():
    """Пользовательский конфиг поверх упакованного."""
    cfg = dict(DEFAULTS)
    cfg.update(_read(paths.res("config.json")))
    cfg.update(_read(_user_path()))
    return cfg


def save(**changes):
    cfg = _read(_user_path())
    cfg.update({k: v for k, v in changes.items() if v is not None or k in cfg})
    for k, v in changes.items():
        if v is None:
            cfg.pop(k, None)
    path = _user_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return load()


def get(key, default=None):
    return load().get(key, default)


def detect_pob():
    """Ищет установленный Path of Building (PoE2)."""
    local = os.environ.get("LOCALAPPDATA", "")
    program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
    pf86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
    candidates = [
        os.environ.get("PAWN_POB"),
        os.path.join(local, "Programs", "PathOfBuilding-PoE2"),
        os.path.join(local, "Programs", "PathOfBuilding"),
        os.path.join(program_files, "PathOfBuilding-PoE2"),
        os.path.join(pf86, "PathOfBuilding-PoE2"),
        os.path.join(program_files, "Path of Building"),
        r"C:\PathOfBuilding-PoE2",
    ]
    for cand in candidates:
        if cand and os.path.exists(os.path.join(cand, "lua51.dll")):
            return cand
    return None


def effective_pob_path():
    cfg = load()
    path = cfg.get("pobPath")
    if path and os.path.exists(os.path.join(path, "lua51.dll")):
        return path
    return detect_pob()
