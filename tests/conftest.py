"""Общий харнесс герметичности Python-тестов PoE2Pawn.

До первого импорта ``corepy.main``/``corepy.pob`` подменяем движок PoB и
уводим ``BUNDLE``/``WRITABLE`` во временные каталоги. Тесты не читают
``config.json`` и ``data/`` репозитория и не выходят в сеть.
"""
import atexit
import copy
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Временный корень на весь прогон: убираем его после завершения процесса.
_SESSION_ROOT = Path(tempfile.mkdtemp(prefix="poe2pawn-tests-"))
_BUNDLE = _SESSION_ROOT / "bundle"
_WRITABLE = _SESSION_ROOT / "writable"
_BUNDLE.mkdir()
_WRITABLE.mkdir()
(_WRITABLE / "data" / "builds").mkdir(parents=True)

# Ресурсы UI — файлы репозитория, а не данные оператора. Копируем их во
# временный BUNDLE, чтобы paths.ui_file/paths.asset работали без корня.
shutil.copytree(ROOT / "ui-web", _BUNDLE / "ui-web")
(_BUNDLE / "assets").mkdir()
shutil.copytree(ROOT / "assets" / "currency", _BUNDLE / "assets" / "currency")
shutil.copytree(FIXTURES / "data", _BUNDLE / "data")

# Замороженный билд кладём во временный WRITABLE и прописываем путь в config.
_FROZEN_XML = _WRITABLE / "data" / "builds" / "frozen-build.xml"
shutil.copy(FIXTURES / "build.xml", _FROZEN_XML)
_config = json.loads((FIXTURES / "config.json").read_text(encoding="utf-8-sig"))
_config["buildPath"] = str(_FROZEN_XML)
_config_text = json.dumps(_config, ensure_ascii=False, indent=2)
(_WRITABLE / "config.json").write_text(_config_text, encoding="utf-8")
(_BUNDLE / "config.json").write_text(_config_text, encoding="utf-8")

_PAWN_TMP = _WRITABLE / "tmp"
_PAWN_TMP.mkdir(parents=True, exist_ok=True)
os.environ["PAWN_TMP"] = str(_PAWN_TMP)
# Даже если на машине установлен PoB, тесты не должны его находить.
os.environ["PAWN_POB"] = str(_SESSION_ROOT / "no-pob")

from corepy.store import paths  # noqa: E402

paths.BUNDLE = str(_BUNDLE)
paths.WRITABLE = str(_WRITABLE)

from corepy.store import config  # noqa: E402


def _no_detected_pob():
    return None


# Настоящая функция поиска PoB — нужна тестам самого detect_pob.
_REAL_DETECT_POB = config.detect_pob
config.detect_pob = _no_detected_pob


@pytest.fixture
def real_detect_pob(monkeypatch):
    """Возвращает настоящий detect_pob тестам, которым нужно проверить поиск PoB."""
    monkeypatch.setattr(config, "detect_pob", _REAL_DETECT_POB)

# Поддельный pob_calc: ставим в sys.modules до импорта corepy.pob/main.
_POB_RESULT = json.loads((FIXTURES / "pob_result.json").read_text(encoding="utf-8-sig"))


def _make_fake_pob_calc():
    module = types.ModuleType("pob_calc")
    module.__file__ = "<tests/fake pob_calc>"
    module.POB = os.environ.get("PAWN_POB") or str(_SESSION_ROOT / "no-pob")
    module._LUA_LOCK = threading.RLock()
    module.calls = []

    def _tmpdir():
        return str(_PAWN_TMP)

    def ensure_ready():
        module.calls.append(("ensure_ready",))
        return True

    def calc_and_capture(xml_text, want_groups=False):
        module.calls.append(("calc_and_capture", xml_text, want_groups))
        return copy.deepcopy(_POB_RESULT)

    def calc_tree(xml_text, depth=2, limit=40, pairs_top=6):
        module.calls.append(("calc_tree", xml_text, depth, limit, pairs_top))
        return []

    def run(src, label=""):
        module.calls.append(("run", src, label))

    def equip(xml_text, item_text, slot_name):
        module.calls.append(("equip", item_text, slot_name, xml_text))
        root = ET.fromstring(xml_text)
        items = root.find("Items")
        ids = [int(i.get("id")) for i in items.findall("Item") if i.get("id", "").isdigit()]
        new_id = str(max(ids) + 1 if ids else 1)
        el = ET.Element("Item", {"id": new_id})
        el.text = "\n" + item_text.strip() + "\n"
        idx = 0
        for i, child in enumerate(list(items)):
            if child.tag == "ItemSet":
                idx = i
                break
        items.insert(idx, el)
        changed = False
        active_id = items.get("activeItemSet")
        sets = items.findall("ItemSet")
        active = next((s for s in sets if active_id and s.get("id") == active_id),
                      sets[0] if sets else None)
        if active is not None:
            for slot in active.findall("Slot"):
                if slot.get("name") == slot_name:
                    slot.set("itemId", new_id)
                    changed = True
        if not changed and active is not None:
            ET.SubElement(active, "Slot", {"name": slot_name, "itemId": new_id, "itemPbURL": ""})
            changed = True
        if not changed:
            raise RuntimeError(f"slot {slot_name} not found")
        return ET.tostring(root, encoding="unicode")

    module._tmpdir = _tmpdir
    module.ensure_ready = ensure_ready
    module.calc_and_capture = calc_and_capture
    module.calc_tree = calc_tree
    module.run = run
    module.equip = equip
    return module


_FAKE_POB_CALC = _make_fake_pob_calc()
sys.modules["pob_calc"] = _FAKE_POB_CALC


def _cleanup_session_root():
    shutil.rmtree(_SESSION_ROOT, ignore_errors=True)


atexit.register(_cleanup_session_root)


@pytest.fixture(scope="session")
def frozen_build_path():
    """Путь к временной копии замороженного XML билда."""
    return _FROZEN_XML


@pytest.fixture(scope="session")
def fake_pob_result():
    """Записанный результат поддельного PoB."""
    return copy.deepcopy(_POB_RESULT)


def _network_forbidden(*_args, **_kwargs):
    raise RuntimeError(
        "Сетевые запросы запрещены в тестах PoE2Pawn: тесты работают офлайн, "
        "внешние вызовы подменяйте моками или monkeypatch",
    )


@pytest.fixture(autouse=True)
def _hermetic_network(monkeypatch):
    """Запрещает реальные сетевые вызовы на время каждого теста."""
    monkeypatch.setattr(socket.socket, "connect", _network_forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", _network_forbidden)
    monkeypatch.setattr(socket, "create_connection", _network_forbidden)

    import requests

    monkeypatch.setattr(requests.Session, "request", _network_forbidden)

    try:
        import httpx
    except ImportError:
        httpx = None
    if httpx is not None:
        # TestClient использует свой ASGI-транспорт, а не HTTPTransport.
        monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _network_forbidden)
        monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", _network_forbidden)


def _reset_caches():
    parser = sys.modules.get("corepy.calc.parser")
    if parser is not None:
        parser._db_cache = None
    dev = sys.modules.get("corepy.calc.dev")
    if dev is not None:
        dev._gems = None
    main = sys.modules.get("corepy.main")
    if main is not None:
        ctx = getattr(main, "ctx", None)
        if ctx is not None:
            ctx.cache.clear()
    for name in ("corepy.trade", "corepy.market.trade"):
        trade = sys.modules.get(name)
        if trade is not None:
            trade._stats = None
            trade._prices = None
            trade._prices_saved = None
    for name in ("corepy.pob", "corepy.engine.pob"):
        pob = sys.modules.get(name)
        if pob is not None:
            cache_clear = getattr(pob, "cache_clear", None)
            if cache_clear is not None:
                cache_clear()


@pytest.fixture(autouse=True)
def _clean_caches():
    """Сбрасывает кэши между тестами, чтобы они не влияли друг на друга."""
    _reset_caches()
    yield
    _reset_caches()
