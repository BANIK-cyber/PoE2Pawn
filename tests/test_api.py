"""Тесты HTTP-слоя: эндпоинты отвечают и отдают ожидаемую форму."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from corepy import main as mainmod  # noqa: E402
from corepy.calc import dev as devmod  # noqa: E402
from corepy.main import app  # noqa: E402
from corepy.market import trade as trademod  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_status(client):
    r = client.get("/api/status")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["engine"] == "python"


def test_build(client):
    r = client.get("/api/build")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["level"] > 0
    assert isinstance(body["slots"], list)


def test_advice(client):
    r = client.get("/api/advice")
    body = r.json()
    assert body["ok"] is True
    assert body["pool"] > 0
    assert body["verdict"] in ("high", "mid", "ok")


def test_plan(client):
    r = client.get("/api/plan")
    body = r.json()
    assert body["ok"] is True
    assert isinstance(body["plan"], list)
    assert body["plan"], "план не должен быть пустым"


def test_item_verdict(client):
    text = """Rarity: RARE
Test Ring
Prismatic Ring
--------
+50 to maximum Life
+40% to Lightning Resistance
"""
    r = client.post("/api/item", json={"text": text})
    body = r.json()
    assert body["ok"] is True
    assert body["item"]["slot"] == "Ring"
    assert body["result"]["verdict"] in ("yes", "no", "maybe")


def test_item_garbage(client):
    r = client.post("/api/item", json={"text": "просто текст"})
    assert r.json()["ok"] is False


def test_history(client):
    r = client.get("/api/history")
    body = r.json()
    assert body["ok"] is True
    assert isinstance(body["items"], list)


def test_ui_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "PoE2Pawn" in r.text


def test_currency_icon(client):
    r = client.get("/assets/currency/chaos.png")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"


def test_dev_does_not_depend_on_trade(client, monkeypatch):
    """Падение трейда не должно ломать расчёты развития."""
    monkeypatch.setattr(devmod, "measure", lambda *_args, **_kwargs: [])

    def boom(_query, *_args, **_kwargs):
        raise RuntimeError("trade is down")

    monkeypatch.setattr(trademod, "price_for_query", boom)
    r = client.get("/api/dev")
    body = r.json()
    assert body["ok"] is True
    assert body["rows"] == []


def test_doctor_survives_broken_sources(client, monkeypatch):
    """Трейд, дерево и dev могут падать — doctor отдаёт то, что есть."""
    def boom(*_args, **_kwargs):
        raise RuntimeError("source is down")

    monkeypatch.setattr(mainmod.ctx.growth, "dev", boom)
    monkeypatch.setattr(mainmod.ctx.growth, "advisor", boom)
    monkeypatch.setattr(mainmod.ctx.growth, "tree", boom)
    r = client.get("/api/doctor?deep=1")
    body = r.json()
    assert r.status_code == 200
    assert body["ok"] is True
    assert 0 <= body["score"] <= 100
    assert body["notes"], "должно быть сказано, чего не хватает"
