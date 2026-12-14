"""Офлайн-тесты: trade_url у пунктов плана закупки."""
import base64
import json
import os
import sys
import zlib

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from corepy.market import trade  # noqa: E402


def decode_id(url):
    sid = url.rsplit("/", 1)[-1]
    blob = base64.urlsafe_b64decode(sid + "=" * (-len(sid) % 4))
    return zlib.decompress(blob, 31).decode("utf-8")


def fake_plan():
    return [
        {"n": 1, "slot": "кольцо 1", "target": "нужно: молния 38% и жизнь",
         "cat": "accessory.ring",
         "stats": [{"text": "# to maximum Life", "min": 55},
                   {"text": "#% to Lightning Resistance", "min": 35}]},
        {"n": 2, "slot": "тело", "target": "доспех с жизнью или ES",
         "cat": "armour.chest", "stats": [{"text": "# to maximum Life", "min": 80}]},
        {"n": 3, "slot": "—", "target": "ничего не менять",
         "cat": None, "stats": []},
    ]


def test_url_for_query_encodes_query_roundtrip():
    query = trade.build_query({"cat": "accessory.ring",
                               "stats": [{"text": "# to maximum Life", "min": 55}]})
    url = trade.url_for_query(query, league="Test League")
    assert url.startswith("https://www.pathofexile.com/trade2/search/poe2/Test%20League/")
    assert json.loads(decode_id(url)) == json.loads(query)


def test_plan_items_get_trade_url():
    plan = trade.attach_plan_links(fake_plan(), league="Test League")
    ring, body, empty = plan
    assert ring["trade_url"] and ring["trade_note"] is None
    assert body["trade_url"] and body["trade_note"] is None
    # в ссылке действительно нужные статы
    decoded = json.loads(decode_id(ring["trade_url"]))
    ids = [f["id"] for f in decoded["query"]["stats"][0]["filters"]]
    assert any("Lightning" in i or "stat_" in i for i in ids)
    assert decoded["query"]["filters"]["type_filters"]["filters"]["category"]["option"] == "accessory.ring"


def test_plan_item_without_data_has_null_url_and_reason():
    plan = trade.attach_plan_links(fake_plan(), league="Test League")
    empty = plan[-1]
    assert empty["trade_url"] is None
    assert "недостаточно данных" in empty["trade_note"]


def test_plan_item_without_known_stats_has_null_url(monkeypatch):
    monkeypatch.setattr(trade, "build_query", lambda row, status="any": None)
    plan = trade.attach_plan_links(fake_plan(), league="Test League")
    assert plan[0]["trade_url"] is None
    assert "справочник" in plan[0]["trade_note"]


def test_plan_links_are_unique_per_item():
    plan = trade.attach_plan_links(fake_plan(), league="Test League")
    urls = [p["trade_url"] for p in plan if p["trade_url"]]
    assert len(urls) == len(set(urls))
