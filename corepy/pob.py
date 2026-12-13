"""Мост к headless-PoB внутри Python-ядра.

Переиспользует существующий tools/pob_calc.py (Lua через ctypes), чтобы не
дублировать 380 строк и не плодить второй движок.
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

from . import paths, settings

# путь к Path of Building: из настроек, иначе ищем сами
_pob_dir = settings.effective_pob_path()
if _pob_dir:
    os.environ["PAWN_POB"] = _pob_dir

os.environ.setdefault("PAWN_TMP", paths.tmp_dir())

if not paths.FROZEN:
    TOOLS = os.path.join(paths.BUNDLE, "tools")
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)

POB_ERROR = None
POB_DIR = _pob_dir

try:
    import pob_calc  # noqa: E402
    pob_calc.ensure_ready()
except Exception as exc:  # noqa: BLE001
    # Path of Building может быть не установлен — приложение должно жить и без него
    pob_calc = None
    POB_ERROR = str(exc)
    try:
        from . import applog
        applog.log_exc("загрузка PoB", exc)
    except Exception:  # noqa: BLE001
        pass


def available():
    return pob_calc is not None


def _require():
    if pob_calc is None:
        raise RuntimeError(f"Path of Building не найден или не запускается: {POB_ERROR}")
    return pob_calc

_cache = {}
_pool = None


def _calc_one(xml_text: str):
    """Работа в дочернем процессе: PoB уже загружен при импорте модуля."""
    return _require().calc_and_capture(xml_text)


def calc_many(xml_texts, workers: int = 4):
    """Считает несколько вариантов билда параллельно по процессам."""
    global _pool
    if not xml_texts:
        return []
    # внутри собранного .exe пул процессов не используем: дочерний процесс
    # запускает тот же exe и это легко превращается в рекурсию
    if paths.FROZEN:
        return [_require().calc_and_capture(x) for x in xml_texts]
    if len(xml_texts) == 1:
        return [_require().calc_and_capture(xml_texts[0])]
    if _pool is None:
        _pool = ProcessPoolExecutor(max_workers=workers)
    size = min(workers, len(xml_texts))
    return list(_pool.map(_calc_one, xml_texts, chunksize=max(1, len(xml_texts) // size)))


def get_base(xml_path: str, want_groups: bool = True):
    """Считает базовые цифры билда через PoB (с кэшем по mtime)."""
    st = os.stat(xml_path)
    key = (xml_path, st.st_mtime, st.st_size)
    if key in _cache:
        return _cache[key]
    with open(xml_path, encoding="utf-8-sig") as f:
        xml = f.read()
    _cache.clear()
    data = _require().calc_and_capture(xml, want_groups=want_groups)
    _cache[key] = data
    return data


def calc_xml(xml_text: str, want_groups: bool = True):
    """Считает билд по тексту XML (с кэшем по содержимому)."""
    import hashlib
    digest = hashlib.sha1(xml_text.encode("utf-8")).hexdigest()
    key = ("xml", digest, want_groups)
    if key in _cache:
        return _cache[key]
    data = _require().calc_and_capture(xml_text, want_groups=want_groups)
    _cache[key] = data
    return data
