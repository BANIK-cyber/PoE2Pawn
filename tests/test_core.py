"""Тесты Python-ядра (замена Pester-тестов PowerShell)."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from corepy import parser, build as buildmod, advice as advicemod, psfmt  # noqa: E402

RING = """Rarity: RARE
Test Ring
Prismatic Ring
--------
+50 to maximum Life
+40% to Fire Resistance
"""

HELM = """Rarity: RARE
Test Helm
Expert Vaal Mask
--------
Armour: 120
Energy Shield: 45
--------
+60 to maximum Life
30% reduced Attribute Requirements
+30% to Cold Resistance
15% increased Energy Shield
"""


def test_parse_ring():
    item = parser.parse_item(RING)
    assert item["slot"] == "Ring"
    assert item["stats"]["life"] == 50
    assert item["stats"]["fire"] == 40


def test_not_an_item():
    assert parser.is_item_text("просто текст") is False
    assert parser.is_item_text(RING) is True


def test_russian_client():
    assert parser.is_russian_item("Редкость: Редкий") is True
    assert parser.is_russian_item(RING) is False


def test_helm_stats():
    item = parser.parse_item(HELM)
    assert item["slot"] == "Helmet"
    assert item["stats"]["es"] == 45
    assert item["stats"]["cold"] == 30


def test_ps_int_rounding():
    # PowerShell [int] округляет к ближайшему, а не отбрасывает
    assert psfmt.ps_int(-214.94) == -215
    assert psfmt.ps_int(2.5) == 2
    assert psfmt.ps_int(3.5) == 4


def test_ps_num_format():
    assert psfmt.ps_num(3339) == "3\u00a0339"
    assert psfmt.ps_num(1.25, 1) == "1,2"


@pytest.fixture(scope="module")
def current_build():
    cfg_path = os.path.join(ROOT, "config.json")
    with open(cfg_path, encoding="utf-8-sig") as f:
        cfg = json.load(f)
    path = cfg.get("buildPath")
    if not path or not os.path.exists(path):
        pytest.skip("нет загруженного билда")
    return buildmod.load_build(path)


def test_build_loaded(current_build):
    b = current_build
    assert b["class"]
    assert b["level"] > 0
    assert b["slots"]
    assert b["stats"]["Life"] > 0


def test_advice_caps(current_build):
    a = advicemod.build_advice(current_build)
    assert a["pool"] > 0
    assert 0 <= a["fire"] <= 200
    assert a["verdict"] in ("high", "mid", "ok")


def test_compare_item(current_build):
    item = parser.parse_item(RING)
    res = buildmod.compare_item(current_build, item)
    assert res is not None
    assert res["verdict"] in ("yes", "no", "maybe")
    assert isinstance(res["reasons"], list)
