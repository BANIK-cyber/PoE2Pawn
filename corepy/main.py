"""PoE2Pawn — Python-ядро (этап переноса).

Сейчас реализован только парсер предметов; остальные эндпоинты появятся
по мере переноса модулей из lib/*.ps1. Сверка с PowerShell-ядром
делается тестом tools/diff/diff_item.py.
"""
import json
import os
from fastapi import FastAPI
from pydantic import BaseModel

from . import parser, build as buildmod, advice as advicemod, combat as combatmod, pob as pobmod, dev as devmod

app = FastAPI(title="PoE2Pawn core (python)", version="0.1")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _build_path():
    cfg_path = os.path.join(ROOT, "config.json")
    if not os.path.exists(cfg_path):
        return None
    with open(cfg_path, encoding="utf-8-sig") as f:
        cfg = json.load(f)
    return cfg.get("buildPath")


def _load_build():
    path = _build_path()
    if not path or not os.path.exists(path):
        return None
    return buildmod.load_build(path)


def _load_cfg():
    cfg_path = os.path.join(ROOT, "config.json")
    if not os.path.exists(cfg_path):
        return {}
    with open(cfg_path, encoding="utf-8-sig") as f:
        return json.load(f)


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
    result = None
    b = _load_build()
    if b:
        result = buildmod.compare_item(b, parsed)
    return {"ok": True, "item": parsed, "result": result}


@app.get("/api/build")
def get_build():
    b = _load_build()
    if not b:
        return {"ok": False, "error": "билд не загружен"}
    slots = [
        {"slot": k, "name": v["name"], "base": v["base"], "rarity": v["rarity"]}
        for k, v in b["slots"].items()
    ]
    return {
        "ok": True,
        "class": b["class"],
        "ascendancy": b["ascendancy"],
        "level": b["level"],
        "mainSkill": b["mainSkill"],
        "mainGemLevel": b["mainGemLevel"],
        "supports": b["supportCount"],
        "hasTrigger": b["hasTrigger"],
        "triggerSources": b["triggerSources"],
        "stats": b["stats"],
        "slots": slots,
    }


@app.get("/api/advice")
def get_advice():
    b = _load_build()
    if not b:
        return {"ok": False, "error": "билд не загружен"}
    a = advicemod.build_advice(b)
    return {"ok": True, **a}


@app.get("/api/plan")
def get_plan():
    b = _load_build()
    if not b:
        return {"ok": False, "error": "билд не загружен"}
    a = advicemod.build_advice(b)
    plan = advicemod.purchase_plan(a, b)
    return {"ok": True, "plan": plan}


@app.get("/api/analyze")
def get_analyze():
    b = _load_build()
    if not b:
        return {"ok": False, "error": "билд не загружен"}
    try:
        base = pobmod.get_base(b["path"])
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"PoB: {e}"}
    an = combatmod.build_analysis(b, base, cfg=_load_cfg())
    return {"ok": True, **an}


@app.get("/api/dev")
def get_dev():
    b = _load_build()
    if not b:
        return {"ok": False, "error": "билд не загружен"}
    try:
        base = pobmod.get_base(b["path"])
        rows = devmod.measure(b, base, b["path"])
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"PoB: {e}"}
    return {"ok": True, "rows": rows}


@app.get("/api/tree")
def get_tree():
    b = _load_build()
    if not b:
        return {"ok": False, "error": "билд не загружен"}
    try:
        with open(b["path"], encoding="utf-8-sig") as f:
            xml = f.read()
        nodes = pobmod.pob_calc.calc_tree(xml, depth=3, limit=50)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"PoB: {e}"}
    return {"ok": True, "nodes": nodes}


@app.post("/api/is-item")
def is_item(req: ItemRequest):
    return {
        "ok": True,
        "isItem": parser.is_item_text(req.text),
        "isRussian": parser.is_russian_item(req.text),
    }
