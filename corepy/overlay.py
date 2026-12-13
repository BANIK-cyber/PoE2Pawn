"""Настройки оверлея: включён/закреплён/позиция. Хранятся в config.json."""
import json
import os

from . import paths

DEFAULTS = {"overlayEnabled": True, "overlayLocked": True}


def _read_cfg():
    path = paths.config_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {}


def _write_cfg(cfg):
    path = paths.config_path()
    if not os.path.exists(path):
        path = os.path.join(paths.WRITABLE, "config.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def get():
    cfg = _read_cfg()
    out = dict(DEFAULTS)
    out["overlayEnabled"] = bool(cfg.get("overlayEnabled", True))
    out["overlayLocked"] = bool(cfg.get("overlayLocked", True))
    out["overlayX"] = cfg.get("overlayX")
    out["overlayY"] = cfg.get("overlayY")
    return out


def set_enabled(value):
    cfg = _read_cfg()
    cfg["overlayEnabled"] = bool(value)
    _write_cfg(cfg)
    return get()


def set_locked(value):
    cfg = _read_cfg()
    cfg["overlayLocked"] = bool(value)
    _write_cfg(cfg)
    return get()


def save_position(x, y):
    cfg = _read_cfg()
    cfg["overlayX"] = int(x)
    cfg["overlayY"] = int(y)
    _write_cfg(cfg)
