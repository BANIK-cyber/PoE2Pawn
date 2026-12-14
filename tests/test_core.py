"""Тесты Python-ядра (замена Pester-тестов PowerShell)."""
import os
import sys
import xml.etree.ElementTree as ET

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from corepy.calc import advice as advicemod
from corepy.calc import build as buildmod
from corepy.calc import parser, psfmt  # noqa: E402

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
def current_build(frozen_build_path):
    return buildmod.load_build(str(frozen_build_path))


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


def test_findall_searches_path_without_namespace():
    root = ET.fromstring(
        '<Root xmlns="urn:test"><Group><Leaf id="1"/><Leaf id="2"/></Group></Root>'
    )

    found = buildmod._findall(root, "Group/Leaf")

    assert [el.get("id") for el in found] == ["1", "2"]
    assert buildmod._findall(root, "Group/Missing") == []


def test_load_build_collects_trigger_sources(tmp_path):
    xml_path = tmp_path / "trigger.xml"
    xml_path.write_text(
        """<PathOfBuilding2>
  <Build className="Witch" ascendClassName="Blood Mage" level="1" mainSocketGroup="0"/>
  <Items activeItemSet="1">
    <Item id="1">Rarity: UNIQUE
Ring of the Triggered
Prismatic Ring
--------
Trigger Level 1 Test on Hit</Item>
  </Items>
</PathOfBuilding2>""",
        encoding="utf-8",
    )

    build = buildmod.load_build(str(xml_path), db={})

    assert build["triggerSources"] == ["Ring of the Triggered"]
    assert build["hasTrigger"] is True
