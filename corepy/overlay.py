"""Настройки оверлея: включён/закреплён/позиция. Хранятся в config.json."""
from .store import config

DEFAULTS = {"overlayEnabled": True, "overlayLocked": True}


def get():
    cfg = config.load()
    out = dict(DEFAULTS)
    out["overlayEnabled"] = bool(cfg.get("overlayEnabled", True))
    out["overlayLocked"] = bool(cfg.get("overlayLocked", True))
    out["overlayX"] = cfg.get("overlayX")
    out["overlayY"] = cfg.get("overlayY")
    return out


def set_enabled(value):
    config.save({"overlayEnabled": bool(value)})
    return get()


def set_locked(value):
    config.save({"overlayLocked": bool(value)})
    return get()


def save_position(x, y):
    config.save({"overlayX": int(x), "overlayY": int(y)})
