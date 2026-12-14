"""Системные сценарии: состояние, диагностика путей, журнал и пересборка."""
import os

from ..calc import baserebuild as default_baserebuild
from ..calc import dev as default_dev
from ..calc import parser as default_parser
from ..engine import pob as default_engine
from ..store import applog as default_applog
from ..store import datasets as default_datasets
from ..store import paths as default_paths


class SystemService:
    """Служебные сценарии: диагностика окружения, журнал и пересборка данных."""

    def __init__(
        self,
        *,
        session,
        cache,
        engine=default_engine,
        applog=default_applog,
        paths=default_paths,
        datasets=default_datasets,
        baserebuild=default_baserebuild,
        parser=default_parser,
        dev=default_dev,
    ):
        self._session = session
        self._cache = cache
        self._engine = engine
        self._applog = applog
        self._paths = paths
        self._datasets = datasets
        self._baserebuild = baserebuild
        self._parser = parser
        self._dev = dev

    def status(self) -> dict:
        """Краткое состояние ядра для интерфейса."""
        return {"ok": True, "engine": "python", "parser": "ported"}

    def debug_paths(self) -> dict:
        """Пути данных и проба записи во временные каталоги.

        Пробы пишут только ``probe.txt`` и сразу его удаляют; пользовательские
        данные не затрагиваются.
        """
        paths = self._paths
        info = {
            "frozen": paths.FROZEN,
            "bundle": paths.BUNDLE,
            "writable": paths.WRITABLE,
            "pawn_tmp_env": os.environ.get("PAWN_TMP"),
            "temp_env": {k: os.environ.get(k) for k in ("TEMP", "TMP", "TMPDIR")},
        }
        probes = {}
        candidates = [
            os.environ.get("PAWN_TMP"),
            os.path.join(paths.WRITABLE, "tmp"),
            os.environ.get("TEMP"),
            os.path.join(paths.BUNDLE, "tmp"),
            os.getcwd(),
        ]
        for cand in candidates:
            if not cand:
                continue
            try:
                os.makedirs(cand, exist_ok=True)
                test = os.path.join(cand, "probe.txt")
                with open(test, "w", encoding="utf-8") as f:
                    f.write("ok")
                os.remove(test)
                probes[cand] = "ok"
            except Exception as e:  # noqa: BLE001  (ошибка пробы показывается в ответе)
                probes[cand] = f"{type(e).__name__}: {e}"
        info["probes"] = probes
        probe_dir = os.path.join(paths.WRITABLE, "tmp")
        try:
            os.makedirs(probe_dir, exist_ok=True)
            test = os.path.join(probe_dir, "probe.txt")
            with open(test, "w", encoding="utf-8") as f:
                f.write("ok")
            info["write_ok"] = True
            info["exists"] = os.path.exists(test)
            os.remove(test)
        except Exception as e:  # noqa: BLE001  (ошибка пробы показывается в ответе)
            info["write_ok"] = False
            info["write_error"] = str(e)
        try:
            info["tmp_listing"] = os.listdir(probe_dir)[:5]
        except Exception as e:  # noqa: BLE001  (ошибка пробы показывается в ответе)
            info["tmp_listing_error"] = str(e)
        return info

    def debug_pob(self) -> dict:
        """Диагностика движка PoB без загрузки Lua ради ответа."""
        return self._engine.diagnostics()

    def log(self) -> dict:
        """Хвост журнала и путь к нему."""
        text = self._applog.tail()
        return {
            "ok": True,
            "text": text or "журнал пуст — проблем пока не было",
            "path": str(self._paths.WRITABLE),
        }

    def rebuild(self) -> dict:
        """Пересобирает справочники баз и камней из Path of Building.

        Оба справочника вычисляются до записи; кэши сбрасываются только после
        успешной записи обоих файлов. При ошибке до записи файлы и кэши не
        трогаются, частичная запись не откатывается.
        """
        try:
            pob_dir = self._engine.configured_path()
        except Exception as e:  # noqa: BLE001  (ошибка пути уходит в ответ)
            return {"ok": False, "error": str(e), "code": "pob_not_found"}
        if not pob_dir:
            return {
                "ok": False,
                "error": "Path of Building не найден: проверьте путь в настройках",
                "code": "pob_not_found",
            }
        try:
            bases = self._baserebuild.parse_bases(pob_dir)
        except Exception as e:  # noqa: BLE001  (ошибка разбора уходит в ответ)
            return {"ok": False, "error": str(e), "code": "bases_missing"}
        try:
            gems = self._engine.gems()
        except Exception as e:  # noqa: BLE001  (ошибка Lua уходит в ответ)
            return {"ok": False, "error": str(e), "code": "lua_failed"}
        try:
            n_bases = self._datasets.write_bases(bases)
            n_gems = self._datasets.write_gems(gems)
        except Exception as e:  # noqa: BLE001  (ошибка записи уходит в ответ)
            return {"ok": False, "error": str(e), "code": "write_failed"}
        self._parser.clear_cache()
        self._dev.clear_cache()
        return {"ok": True, "bases": n_bases, "gems": n_gems}

    def log_startup(self) -> None:
        """Пишет строку старта; путь PoB читает без загрузки Lua."""
        self._applog.log(
            f"старт: frozen={self._paths.FROZEN}, pob={bool(self._engine.configured_path())}"
        )
