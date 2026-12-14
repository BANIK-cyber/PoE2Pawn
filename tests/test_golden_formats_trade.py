"""Golden-снимки ссылок Trade: запрос, id поиска, URL и ссылки плана закупки.

Ожидаемые значения заморожены на коде 25d44f4 и лежат в
tests/fixtures/golden_formats/trade_golden.json. Тесты только читают фикстуру
и не обращаются к сети.
"""
import base64
import json
import zlib
from pathlib import Path

import pytest

from corepy import trade

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "golden_formats"


@pytest.fixture(scope="module")
def golden():
    """Замороженные входы и полные ожидаемые результаты Trade."""
    return json.loads((FIXTURES / "trade_golden.json").read_text(encoding="utf-8"))


def decode_query(search_id):
    """Раскодирует id поиска: base64url + gzip, как это делает сайт трейда."""
    blob = base64.urlsafe_b64decode(search_id + "=" * (-len(search_id) % 4))
    return zlib.decompress(blob, 31).decode("utf-8")


def test_build_query_matches_golden(golden):
    """build_query собирает запрос из категории и известных статов."""
    actual = trade.build_query(golden["build_query_row"])

    assert actual == golden["query"]
    assert json.loads(actual) == golden["query_decoded"]


def test_encode_query_matches_golden_and_decodes_to_query(golden):
    """encode_query даёт base64url(gzip), который декодируется обратно в запрос."""
    encoded = trade.encode_query(golden["query"])

    assert encoded == golden["encoded"]
    assert json.loads(decode_query(encoded)) == golden["query_decoded"]


def test_search_url_matches_golden_and_expected_format(golden):
    """search_url строит ссылку https://www.pathofexile.com/trade2/search/poe2/<league>/<id>."""
    search_id = golden["encoded"]

    explicit = trade.search_url(search_id, league=golden["league"])
    assert explicit == golden["search_url"]
    assert explicit == f"https://www.pathofexile.com/trade2/search/poe2/Test%20League/{search_id}"

    # Без явной лиги берётся лига из настроек (по умолчанию — Conquerors of Wraeclast).
    assert trade.search_url(search_id) == golden["search_url_default_league"]


def test_url_for_query_matches_golden_and_uses_encoded_query(golden):
    """url_for_query — тот же id поиска, что даёт encode_query, в формате search_url."""
    url = trade.url_for_query(golden["query"], league=golden["league"])

    assert url == golden["url_for_query"]
    assert url == trade.search_url(golden["encoded"], league=golden["league"])
    search_id = url.rsplit("/", 1)[-1]
    assert search_id == golden["encoded"]
    assert json.loads(decode_query(search_id)) == golden["query_decoded"]


def test_attach_plan_links_matches_golden(golden):
    """attach_plan_links сохраняет пункты плана и добавляет trade_url/trade_note."""
    plan = [dict(item) for item in golden["plan_input"]]

    result = trade.attach_plan_links(plan, league=golden["league"])

    assert result == golden["plan_links"]
    assert result[0]["trade_url"] is not None
    assert result[0]["trade_note"] is None
    assert result[1]["trade_url"] is None
    assert result[1]["trade_note"]
    assert result[2]["trade_url"] is None
    assert result[2]["trade_note"]


def test_plan_link_error_does_not_break_other_items(monkeypatch, golden):
    """Ошибка построения запроса у одного пункта не мешает соседним пунктам."""
    plan = [dict(item) for item in golden["plan_input"][:2]]
    real_build_query = trade.build_query

    def flaky_build_query(row, status="any"):
        if row["cat"] == "accessory.amulet":
            raise RuntimeError("справочник статов недоступен")
        return real_build_query(row, status)

    monkeypatch.setattr(trade, "build_query", flaky_build_query)

    result = trade.attach_plan_links(plan, league=golden["league"])

    assert result == golden["plan_links"][:2]
    assert result[0]["trade_url"] is not None
    assert result[0]["trade_note"] is None
    assert result[1]["trade_url"] is None
    assert result[1]["trade_note"]
