"""Сессия сборки: текущий билд, эффективный билд и ключи тяжёлого кэша."""
import hashlib
import json
import os

from ..calc import applied as default_applied
from ..calc import build as default_build
from ..calc import parser as default_parser
from ..store import applied as default_applied_store
from ..store import config as default_config
from ..store import paths as default_paths


class BuildSession:
    """Единственное место загрузки текущего и эффективного билда."""

    def __init__(
        self,
        *,
        engine,
        cache,
        config=default_config,
        applied_store=default_applied_store,
        applied_xml=default_applied,
        buildmod=default_build,
        parser=default_parser,
        paths=default_paths,
    ):
        self._engine = engine
        self._cache = cache
        self._config = config
        self._applied_store = applied_store
        self._applied_xml = applied_xml
        self._buildmod = buildmod
        self._parser = parser
        self._paths = paths

    def current_path(self) -> str | None:
        return self._config.load().get("buildPath")

    def load_build(self) -> dict | None:
        path = self.current_path()
        if not path or not os.path.exists(path):
            return None
        return self._buildmod.load_build(path)

    def load_effective(self) -> tuple[dict | None, str | None, dict | None]:
        """Билд с учётом виртуально надетых предметов.

        Возвращает (build, xml_text, calc): calc посчитан PoB и нужен, чтобы
        диагностика опиралась на реальные цифры, а не на XML без предметов.
        """
        b = self.load_build()
        if not b:
            return None, None, None
        with open(b["path"], encoding="utf-8-sig") as f:
            xml = f.read()
        entries = self._applied_store.load()
        if not entries:
            return b, xml, None
        eff = self._applied_xml.effective_xml(xml, entries, self._engine.equip)
        calc = self._engine.calc_xml(eff)
        b = dict(b)
        b["stats"] = dict(b["stats"])
        b["stats"].update(self._applied_xml.stats_from_pob(calc))
        b["slots"] = dict(b["slots"])
        for entry in entries:
            slot = entry.get("slot")
            if not slot:
                continue
            parsed = self._parser.parse_item(entry.get("item") or "")
            if parsed:
                parsed["pobSlot"] = slot
                b["slots"][slot] = parsed
        return b, eff, calc

    def cache_key(self, name: str, params: tuple = ()) -> tuple | None:
        b = self.load_build()
        if not b:
            return None
        try:
            st = os.stat(b["path"])
        except OSError:
            return None
        entries = self._applied_store.load()
        digest = hashlib.sha1(
            json.dumps(entries, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        return (name, b["path"], st.st_mtime, st.st_size, digest, *params)

    def invalidate(self) -> None:
        self._cache.clear()
        self._engine.cache_clear()

    def reset_parser_cache(self) -> None:
        self._parser.clear_cache()
