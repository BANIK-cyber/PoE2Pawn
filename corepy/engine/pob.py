"""Ленивый движок Path of Building поверх tools/pob_calc.py.

Lua-мост импортируется только при первом реальном обращении к движку:
ожидание в стартовом логе и импорт приложения не должны загружать Lua.
"""
import atexit
import contextlib
import hashlib
import os
import sys
import threading
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor

from ..store import paths

_CACHE_LIMIT = 32


def _load_bridge(pob_path):
    """Готовит Lua-мост: путь PoB выставляется до его импорта."""
    if pob_path:
        os.environ["PAWN_POB"] = pob_path
    os.environ.setdefault("PAWN_TMP", paths.tmp_dir())
    if not paths.FROZEN:
        tools = os.path.join(paths.BUNDLE, "tools")
        if tools not in sys.path:
            sys.path.insert(0, tools)
    import pob_calc

    with pob_calc._LUA_LOCK:
        pob_calc.ensure_ready()
    return pob_calc


def _init_worker(pob_path):
    """Инициализирует дочерний процесс пула: путь PoB до импорта моста."""
    _load_bridge(pob_path)


def _calc_one(xml_text):
    """Расчёт в дочернем процессе; мост уже подготовлен инициализатором."""
    import pob_calc

    return pob_calc.calc_and_capture(xml_text)


class PobEngine:
    """Единственная граница к Lua-мосту PoB."""

    def __init__(self, pob_path_provider: Callable[[], str | None]):
        self._pob_path_provider = pob_path_provider
        self._cache_lock = threading.RLock()
        self._cache = OrderedDict()
        self.pool = None
        self._error = None
        self._pob_calc = None
        self._prepared = False
        self._prepare_lock = threading.RLock()
        self._resolved_path = None

    @property
    def error(self) -> str | None:
        return self._error

    def configured_path(self) -> str | None:
        """Путь PoB из настроек или автоопределения, без загрузки Lua."""
        return self._pob_path_provider()

    def prepare(self) -> None:
        """Лениво загружает Lua-мост и проверяет готовность обёртки PoB."""
        with self._prepare_lock:
            if self._prepared:
                return
            self._prepared = True
            try:
                pob_path = self._pob_path_provider()
                self._resolved_path = pob_path
                self._pob_calc = _load_bridge(pob_path)
            except Exception as exc:  # noqa: BLE001
                # Path of Building может быть не установлен — приложение живёт и без него
                self._pob_calc = None
                self._error = str(exc)
                from ..store import applog

                applog.log_exc("загрузка PoB", exc)

    def available(self) -> bool:
        self.prepare()
        return self._pob_calc is not None

    def _require(self):
        self.prepare()
        if self._pob_calc is None:
            raise RuntimeError(f"Path of Building не найден или не запускается: {self._error}")
        return self._pob_calc

    def equip(self, xml_text: str, item_text: str, slot_name: str) -> str:
        """Единственная XML-правка слота: чистая Python-функция моста, без Lua-замка."""
        return self._require().equip(xml_text, item_text, slot_name)

    def _cache_get(self, key):
        with self._cache_lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        return None

    def _cache_put(self, key, value):
        with self._cache_lock:
            self._cache[key] = value
            self._cache.move_to_end(key)
            while len(self._cache) > _CACHE_LIMIT:
                self._cache.popitem(last=False)

    def cache_clear(self) -> None:
        with self._cache_lock:
            self._cache.clear()

    def calc_xml(self, xml_text: str, want_groups: bool = True) -> dict:
        """Расчёт по тексту XML с кэшем по SHA-1 содержимого."""
        digest = hashlib.sha1(xml_text.encode("utf-8")).hexdigest()
        key = ("xml", digest, want_groups)
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        data = self._require().calc_and_capture(xml_text, want_groups=want_groups)
        self._cache_put(key, data)
        return data

    def get_base(self, xml_path: str, want_groups: bool = True) -> dict:
        """Расчёт по файлу XML с кэшем по пути, mtime и размеру."""
        st = os.stat(xml_path)
        key = (xml_path, st.st_mtime, st.st_size)
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        with open(xml_path, encoding="utf-8-sig") as f:
            xml = f.read()
        data = self._require().calc_and_capture(xml, want_groups=want_groups)
        self._cache_put(key, data)
        return data

    def calc_many(self, xml_texts: list[str], workers: int = 4) -> list[dict]:
        """Считает несколько вариантов билда: локально или параллельно по процессам."""
        if not xml_texts:
            return []
        if len(xml_texts) == 1:
            return [self._require().calc_and_capture(xml_texts[0])]
        # внутри собранного .exe пул процессов не используем: дочерний процесс
        # запускает тот же exe и это легко превращается в рекурсию
        if paths.FROZEN:
            return [self._require().calc_and_capture(x) for x in xml_texts]
        self._require()
        if self.pool is None:
            self.pool = ProcessPoolExecutor(
                max_workers=workers,
                initializer=_init_worker,
                initargs=(self._resolved_path,),
            )
        size = min(workers, len(xml_texts))
        return list(self.pool.map(_calc_one, xml_texts, chunksize=max(1, len(xml_texts) // size)))

    def calc_tree(self, xml_text: str, depth: int = 3, limit: int = 50):
        """Перебор узлов дерева; мост сам берёт Lua-замок."""
        return self._require().calc_tree(xml_text, depth=depth, limit=limit)

    def _lua_global(self, pc, name):
        """Читает Lua-глобал через временный файл; вызывающий держит _LUA_LOCK."""
        path = os.path.join(paths.tmp_dir(), f"diag_{os.getpid()}.txt")
        try:
            pc.run(
                f'''
        local f = assert(io.open([[{path.replace(chr(92), "/")}]], "w"))
        f:write(tostring({name}))
        f:close()
    ''',
                "dump",
            )
            with open(path, encoding="utf-8") as fh:
                return fh.read()
        finally:
            with contextlib.suppress(OSError):
                os.remove(path)

    def diagnostics(self) -> dict:
        """Данные для /api/debug-pob; ошибка Lua не роняет процесс."""
        out = {"cwd": os.getcwd()}
        if not self.available():
            out["pob_dir"] = self.configured_path()
            out["lua_error"] = self._error
            return out
        pc = self._pob_calc
        out["pob_dir"] = getattr(pc, "POB", None)
        try:
            with pc._LUA_LOCK:
                pc.run(
                    "__diag = type(loadBuildFromXML) .. '/' .. type(build) .. '/' .. type(runCallback)",
                    "diag",
                )
                out["lua_types"] = self._lua_global(pc, "__diag")
        except Exception as exc:  # noqa: BLE001
            out["lua_error"] = str(exc)
        return out

    def gems(self) -> dict:
        """Дамп справочника камней из Lua в прежнем формате gems.json."""
        pc = self._require()
        dump_path = os.path.join(paths.tmp_dir(), f"gems_dump_{os.getpid()}.txt")
        out_txt = dump_path.replace("\\", "/")
        script = f'''
local w = assert(io.open([[{out_txt}]], "w"))
for key, g in pairs(data.gems or {{}}) do
  local name = g.name or key
  local kind = (g.tags and g.tags.support) and "support" or "skill"
  local gemId = g.id or key
  local skillId = (g.grantedEffect and g.grantedEffect.id) or ""
  local variant = g.variantId or ""
  local tags = {{}}
  if g.tags then
    for t, on in pairs(g.tags) do
      if on == true and t ~= "support" then tags[#tags + 1] = tostring(t) end
    end
  end
  w:write(name .. "\\t" .. kind .. "\\t" .. gemId .. "\\t" .. skillId .. "\\t" .. variant .. "\\t" .. table.concat(tags, ",") .. "\\n")
end
w:close()
'''
        rows = {}
        try:
            with pc._LUA_LOCK:
                pc.run(script)
                with open(dump_path, encoding="utf-8") as f:
                    rows = self._parse_gems(f)
            return rows
        finally:
            with contextlib.suppress(OSError):
                os.remove(dump_path)

    @staticmethod
    def _parse_gems(lines):
        rows = {}
        for line in lines:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 5:
                continue
            name, kind, gem_id, skill_id, variant = parts[:5]
            if not name or name in rows:
                continue
            tags = parts[5].split(",") if len(parts) > 5 and parts[5] else []
            rows[name] = {
                "kind": kind,
                "gemId": gem_id,
                "skillId": skill_id,
                "variant": variant,
                "tags": tags,
            }
        return rows

    def _shutdown_pool(self) -> None:
        if self.pool is not None:
            with contextlib.suppress(Exception):
                self.pool.shutdown(wait=False, cancel_futures=True)
            self.pool = None


def _default_provider() -> str | None:
    """Временный мост к настройкам до появления AppContext."""
    from ..store import config

    return config.effective_pob_path()


engine = PobEngine(_default_provider)
# Прежнее имя кэша для потребителей, которым нужен доступ к самому OrderedDict.
_cache = engine._cache


def _shutdown_pool() -> None:
    engine._shutdown_pool()


atexit.register(_shutdown_pool)


def prepare() -> None:
    engine.prepare()


def available() -> bool:
    return engine.available()


def configured_path() -> str | None:
    return engine.configured_path()


def equip(xml_text: str, item_text: str, slot_name: str) -> str:
    return engine.equip(xml_text, item_text, slot_name)


def calc_xml(xml_text: str, want_groups: bool = True) -> dict:
    return engine.calc_xml(xml_text, want_groups=want_groups)


def get_base(xml_path: str, want_groups: bool = True) -> dict:
    return engine.get_base(xml_path, want_groups=want_groups)


def calc_many(xml_texts: list[str], workers: int = 4) -> list[dict]:
    return engine.calc_many(xml_texts, workers=workers)


def calc_tree(xml_text: str, depth: int = 3, limit: int = 50):
    return engine.calc_tree(xml_text, depth=depth, limit=limit)


def diagnostics() -> dict:
    return engine.diagnostics()


def gems() -> dict:
    return engine.gems()


def cache_clear() -> None:
    engine.cache_clear()
