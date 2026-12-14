"""Настройки пользователя: чтение для UI и сохранение через store.config."""
from ..engine import pob as default_engine
from ..store import applog as default_applog
from ..store import config as default_config


class SettingsService:
    """Чтение и изменение настроек; запись идёт только через store.config."""

    def __init__(self, *, config=default_config, engine=default_engine, applog=default_applog):
        self._config = config
        self._engine = engine
        self._applog = applog

    def get(self) -> dict:
        cfg = self._config.load()
        return {
            "ok": True,
            "pobPath": cfg.get("pobPath"),
            "detectedPob": self._config.detect_pob(),
            "effectivePob": self._config.effective_pob_path(),
            "league": cfg.get("league"),
            "divineRate": cfg.get("divineRate") or 0,
            "pobAvailable": self._engine.available(),
            "pobError": self._pob_error(),
            "buildPath": cfg.get("buildPath"),
        }

    def _pob_error(self):
        if hasattr(self._engine, "error"):
            return self._engine.error
        return self._engine.engine.error

    def update(self, *, pob_path=None, league=None, divine_rate=None, pob_path_set=False) -> dict:
        changes = {}
        # Признак явной передачи нужен, чтобы отличить отсутствие поля pobPath
        # в запросе от явной очистки (null или пустая строка).
        if pob_path_set or pob_path is not None:
            changes["pobPath"] = pob_path or None
        if league is not None:
            changes["league"] = league
        if divine_rate is not None:
            changes["divineRate"] = divine_rate
        old_path = self._engine.configured_path()
        cfg = self._config.save(changes)
        self._applog.log(f"настройки: pobPath={cfg.get('pobPath')} league={cfg.get('league')}")
        restart = bool(pob_path and pob_path != old_path)
        return {
            "ok": True,
            "pobPath": cfg.get("pobPath"),
            "league": cfg.get("league"),
            "restart": restart,
            "effectivePob": self._config.effective_pob_path(),
        }
