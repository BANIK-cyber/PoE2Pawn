"""Единый владелец config.json: чтение слоями и безопасная запись пользователю."""
import contextlib
import json
import msvcrt
import os
import tempfile
import threading

from . import paths

# Сериализует сохранения внутри процесса; между процессами действует config.lock.
_SAVE_LOCK = threading.RLock()

DEFAULTS = {
    "pobPath": None,
    "league": "Conquerors of Wraeclast",
    "overlayEnabled": True,
    "overlayLocked": True,
    "overlayX": None,
    "overlayY": None,
    "buildPath": None,
}


def _read(path):
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


class ConfigStore:
    """Чтение и запись пользовательского конфига поверх упакованного."""

    def user_path(self):
        os.makedirs(paths.WRITABLE, exist_ok=True)
        return os.path.join(paths.WRITABLE, "config.json")

    def bundled_path(self):
        return paths.res("config.json")

    def load(self):
        bundled = _read(self.bundled_path())
        user = _read(self.user_path())
        cfg = dict(DEFAULTS)
        cfg.update(bundled)
        cfg.update(user)
        cfg["pobPath"] = self._layer_pob_path(user) or self._layer_pob_path(bundled)
        return cfg

    @staticmethod
    def _layer_pob_path(layer):
        """Путь PoB одного слоя: непустой pobPath важнее непустого pobDir."""
        return layer.get("pobPath") or layer.get("pobDir")

    def save(self, changes: dict):
        """Применяет изменения к пользовательскому JSON и заменяет его атомарно.

        Значение None удаляет ключ, остальные ключи файла сохраняются. Старый
        pobDir переносится в pobPath и удаляется; явные None или пустой pobPath
        очищают сохранённый пользователем путь. Исходный файл не меняется,
        пока временный файл не записан целиком.
        """
        with _SAVE_LOCK:
            path = self.user_path()
            lock_path = os.path.join(paths.WRITABLE, "config.lock")
            with open(lock_path, "a+b") as lock_file:
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    cfg = _read(path)
                    self._apply_changes(cfg, changes)
                    self._migrate_pob_dir(cfg, changes)
                    self._write_atomic(path, cfg)
                finally:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        return self.load()

    @staticmethod
    def _apply_changes(cfg, changes):
        for key, value in changes.items():
            if value is None:
                cfg.pop(key, None)
            else:
                cfg[key] = value

    @staticmethod
    def _migrate_pob_dir(cfg, changes):
        """Переносит унаследованный pobDir в pobPath и убирает старый ключ."""
        if "pobPath" in changes and changes["pobPath"] in (None, ""):
            cfg.pop("pobPath", None)
            cfg.pop("pobDir", None)
            return
        if "pobDir" not in cfg:
            return
        pob_dir = cfg.pop("pobDir")
        if not cfg.get("pobPath") and pob_dir:
            cfg["pobPath"] = pob_dir

    @staticmethod
    def _write_atomic(path, cfg):
        tmp_path = None
        try:
            fd, tmp_path = tempfile.mkstemp(
                dir=os.path.dirname(path), prefix="config-", suffix=".tmp"
            )
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, path)
            tmp_path = None
        finally:
            if tmp_path is not None:
                with contextlib.suppress(OSError):
                    os.remove(tmp_path)


_STORE = ConfigStore()


def user_path():
    return _STORE.user_path()


def bundled_path():
    return _STORE.bundled_path()


def load():
    """Пользовательский конфиг поверх упакованного и значений по умолчанию."""
    return _STORE.load()


def save(changes: dict):
    return _STORE.save(changes)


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
