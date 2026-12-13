"""Мост к headless-PoB внутри Python-ядра.

Переиспользует существующий tools/pob_calc.py (Lua через ctypes), чтобы не
дублировать 380 строк и не плодить второй движок.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import pob_calc  # noqa: E402

_cache = {}


def get_base(xml_path: str, want_groups: bool = True):
    """Считает базовые цифры билда через PoB (с кэшем по mtime)."""
    st = os.stat(xml_path)
    key = (xml_path, st.st_mtime, st.st_size)
    if key in _cache:
        return _cache[key]
    with open(xml_path, encoding="utf-8-sig") as f:
        xml = f.read()
    _cache.clear()
    data = pob_calc.calc_and_capture(xml, want_groups=want_groups)
    _cache[key] = data
    return data
