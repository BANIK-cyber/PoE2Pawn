"""Тесты герметичности набора: поддельный PoB, временные пути, офлайн-сеть."""
import json
import socket
import sys
from pathlib import Path

import pytest

import corepy.main as mainmod  # noqa: F401  # импорт идёт после подмены в conftest
from corepy.calc import parser
from corepy.engine import pob as pobmod
from corepy.market import trade
from corepy.store import config, paths

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"

# Импорт модулей (в том числе corepy.main) не должен прогревать Lua.
IMPORT_TIME_CALLS = list(sys.modules["pob_calc"].calls)


def test_fake_pob_calc_installed_before_main_import():
    fake = sys.modules["pob_calc"]
    assert fake.__file__ == "<tests/fake pob_calc>"
    assert IMPORT_TIME_CALLS == [], "импорт не должен вызывать ensure_ready/prepare"
    assert pobmod.available() is True
    assert ("ensure_ready",) in fake.calls, "первое обращение к движку греет Lua"
    real_tools = (ROOT / "tools" / "pob_calc.py").resolve()
    loaded_files = {
        Path(module.__file__).resolve()
        for module in sys.modules.values()
        if getattr(module, "__file__", None)
    }
    assert real_tools not in loaded_files, "настоящий pob_calc.py не должен загружаться"


def test_fake_pob_calc_answers_all_used_functions(fake_pob_result):
    fake = sys.modules["pob_calc"]
    assert fake.ensure_ready() is True
    assert fake.calc_and_capture("<PathOfBuilding2/>") == fake_pob_result
    assert fake.calc_tree("<PathOfBuilding2/>", depth=3, limit=50) == []
    assert fake.run("return 1", "проверка") is None
    xml = ('<PathOfBuilding2><Items activeItemSet="1">'
           '<ItemSet id="1"><Slot name="Ring 1" itemId="0"/></ItemSet></Items></PathOfBuilding2>')
    item_text = "Rarity: RARE\nTest Ring\nPrismatic Ring\n--------\n+1 to Life"
    equipped = fake.equip(xml, item_text, "Ring 1")
    assert "Test Ring" in equipped
    assert 'itemId="1"' in equipped


def test_paths_are_temporary_and_not_repo():
    bundle = Path(paths.BUNDLE).resolve()
    writable = Path(paths.WRITABLE).resolve()
    assert bundle.is_dir()
    assert writable.is_dir()
    assert not bundle.is_relative_to(ROOT)
    assert not writable.is_relative_to(ROOT)
    assert Path(paths.ui_file("index.html")).resolve().is_relative_to(bundle)
    assert Path(paths.asset("currency", "chaos.png")).resolve().is_relative_to(bundle)


def test_repo_data_and_operator_build_are_not_read():
    writable = Path(paths.WRITABLE).resolve()
    build_path = Path(config.load()["buildPath"]).resolve()
    assert build_path.is_relative_to(writable)
    assert build_path == (writable / "data" / "builds" / "frozen-build.xml").resolve()
    assert build_path != (FIXTURES / "build.xml").resolve()
    assert Path(config.user_path()).resolve() != (ROOT / "config.json").resolve()

    bundle = Path(paths.BUNDLE).resolve()
    bases_file = Path(paths.data_file("bases.json")).resolve()
    assert bases_file.is_relative_to(bundle)
    assert bases_file != (ROOT / "data" / "bases.json").resolve()
    expected_bases = json.loads((FIXTURES / "data" / "bases.json").read_text(encoding="utf-8-sig"))
    assert parser.load_db() == expected_bases["bases"]
    expected_stats = json.loads((FIXTURES / "data" / "trade-stats.json").read_text(encoding="utf-8-sig"))
    assert trade.stats_map() == expected_stats["stats"]


def test_network_attempt_fails_with_clear_reason():
    import requests

    with pytest.raises(RuntimeError, match="Сетевые запросы запрещены"):
        requests.get("http://127.0.0.1:1/", timeout=1)
    with pytest.raises(RuntimeError, match="Сетевые запросы запрещены"):
        socket.create_connection(("127.0.0.1", 1), timeout=1)
    import httpx

    with pytest.raises(RuntimeError, match="Сетевые запросы запрещены"), httpx.Client() as client:
        client.get("http://127.0.0.1:1/", timeout=1)
