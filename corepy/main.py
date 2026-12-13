"""PoE2Pawn — Python-ядро (этап переноса).

Сейчас реализован только парсер предметов; остальные эндпоинты появятся
по мере переноса модулей из lib/*.ps1. Сверка с PowerShell-ядром
делается тестом tools/diff/diff_item.py.
"""
import os
from fastapi import FastAPI
from pydantic import BaseModel

from . import parser

app = FastAPI(title="PoE2Pawn core (python)", version="0.1")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ItemRequest(BaseModel):
    text: str


@app.get("/api/status")
def status():
    return {"ok": True, "engine": "python", "parser": "ported"}


@app.post("/api/item")
def item(req: ItemRequest):
    if not parser.is_item_text(req.text):
        return {"ok": False, "error": "это не предмет"}
    parsed = parser.parse_item(req.text)
    return {"ok": True, "item": parsed}


@app.post("/api/is-item")
def is_item(req: ItemRequest):
    return {
        "ok": True,
        "isItem": parser.is_item_text(req.text),
        "isRussian": parser.is_russian_item(req.text),
    }
