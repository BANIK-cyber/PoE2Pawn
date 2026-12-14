"""Настройки оверлея и запуск его окна."""
import json
import os
import subprocess
import sys

from ..store import config, paths

DEFAULTS = {"overlayEnabled": True, "overlayLocked": True}


def _state(cfg_module) -> dict:
    cfg = cfg_module.load()
    out = dict(DEFAULTS)
    out["overlayEnabled"] = bool(cfg.get("overlayEnabled", True))
    out["overlayLocked"] = bool(cfg.get("overlayLocked", True))
    out["overlayX"] = cfg.get("overlayX")
    out["overlayY"] = cfg.get("overlayY")
    return out


def get() -> dict:
    """Текущее состояние оверлея из config.json."""
    return _state(config)


def set_enabled(value) -> dict:
    config.save({"overlayEnabled": bool(value)})
    return get()


def set_locked(value) -> dict:
    config.save({"overlayLocked": bool(value)})
    return get()


def save_position(x, y) -> None:
    config.save({"overlayX": int(x), "overlayY": int(y)})


def _repo_root() -> str:
    """Корень репозитория: файл лежит в corepy/app/overlay.py."""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class OverlayService:
    """Состояние оверлея и запуск его отдельного процесса."""

    def __init__(self, *, config=config, paths=paths, root=None):
        self._config = config
        self._paths = paths
        self._root = root if root is not None else _repo_root()

    def state(self) -> dict:
        return _state(self._config)

    def update(self, *, enabled=None, locked=None) -> dict:
        if enabled is not None:
            self._config.save({"overlayEnabled": bool(enabled)})
        if locked is not None:
            self._config.save({"overlayLocked": bool(locked)})
        return self.state()

    def save_position(self, x, y) -> None:
        self._config.save({"overlayX": int(x), "overlayY": int(y)})

    def launch(self, payload: dict) -> dict:
        """Запускает окно оверлея с переданными вердиктом и позицией."""
        settings = self.state()
        if not settings.get("overlayEnabled", True):
            return {"ok": True, "skipped": "оверлей выключен"}
        pos = {}
        if settings.get("overlayX") is not None and settings.get("overlayY") is not None:
            pos = {"x": settings["overlayX"], "y": settings["overlayY"]}
        data = {
            "verdict": payload.get("verdict", "maybe"),
            "label": payload.get("label", ""),
            "name": payload.get("name", ""),
            "reasons": payload.get("reasons", []),
            "seconds": payload.get("seconds", 9),
            "position": pos,
        }
        try:
            arg = json.dumps(data, ensure_ascii=False)
            if self._paths.FROZEN:
                # В собранном .exe запускаем сами себя с флагом.
                cmd = [sys.executable, "--overlay", arg]
                cwd = self._paths.WRITABLE
            else:
                cmd = [sys.executable, "-m", "corepy.overlay_app", arg]
                cwd = self._root
            subprocess.Popen(cmd, cwd=cwd, creationflags=0x08000000)
        except Exception as e:  # noqa: BLE001  (любая ошибка запуска уходит в ответ)
            return {"ok": False, "error": str(e)}
        return {"ok": True}
