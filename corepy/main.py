"""PoE2Pawn — Python-ядро (этап переноса).

Сейчас реализован только парсер предметов; остальные эндпоинты появятся
по мере переноса модулей из lib/*.ps1. Сверка с PowerShell-ядром
делается тестом tools/diff/diff_item.py.
"""
import os

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .app.context import create_context
from .store import applog, paths

app = FastAPI(title="PoE2Pawn core (python)", version="0.1")
ctx = create_context()


@app.exception_handler(Exception)
async def _unhandled(request, exc):  # noqa: ANN001
    applog.log_exc(f"запрос {request.url.path}", exc)
    return JSONResponse({"ok": False, "error": f"внутренняя ошибка: {exc}"}, status_code=500)


@app.on_event("startup")
def _startup_log():
    ctx.system.log_startup()

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_DIR = os.path.join(ROOT, "ui-web")


class ItemRequest(BaseModel):
    text: str


class RefRequest(BaseModel):
    code: str | None = None
    path: str | None = None


class PriceRow(BaseModel):
    key: str
    cat: str
    stats: list[dict] = []


class PricesRequest(BaseModel):
    rows: list[PriceRow]


class OverlayRequest(BaseModel):
    verdict: str = "maybe"
    label: str = ""
    name: str = ""
    reasons: list[str] = []
    seconds: int = 9


class ImportRequest(BaseModel):
    code: str | None = None
    path: str | None = None


class SwitchRequest(BaseModel):
    path: str


@app.get("/api/status")
def status():
    return ctx.system.status()


@app.get("/api/debug-paths")
def debug_paths():
    return ctx.system.debug_paths()


@app.get("/api/debug-pob")
def debug_pob():
    return ctx.system.debug_pob()


@app.post("/api/item")
def item(req: ItemRequest):
    return ctx.items.item(req.text)


@app.get("/api/build")
def get_build():
    return ctx.builds.build()


@app.get("/api/advice")
def get_advice():
    return ctx.diagnostics.advice()


@app.get("/api/plan")
def get_plan():
    return ctx.plans.plan()


@app.get("/api/analyze")
def get_analyze():
    return ctx.diagnostics.analyze()


@app.get("/api/dev")
def get_dev():
    return ctx.growth.dev()


@app.get("/api/moves")
def get_moves():
    """Что конкретно сделать: связка диагностики с измерениями."""
    return ctx.diagnostics.moves()


@app.get("/api/steps")
def get_steps():
    """Пошаговый план: каждый шаг считается после применения предыдущих."""
    return ctx.plans.steps()


@app.get("/api/tree")
def get_tree():
    return ctx.growth.tree()


class CompareItemsRequest(BaseModel):
    a: str
    b: str
    slot: str | None = None


@app.post("/api/compare-items")
def post_compare_items(req: CompareItemsRequest):
    return ctx.items.compare_items(req.a, req.b, req.slot)


@app.post("/api/ref")
def post_ref(req: RefRequest):
    return ctx.comparison.ref(path=req.path, code=req.code)


@app.post("/api/prices")
def post_prices(req: PricesRequest):
    return ctx.growth.prices([row.model_dump() for row in req.rows])


@app.get("/")
def index():
    return FileResponse(paths.ui_file("index.html"), media_type="text/html; charset=utf-8")


@app.get("/app.js")
def app_js():
    return FileResponse(paths.ui_file("app.js"), media_type="application/javascript; charset=utf-8")


@app.get("/styles.css")
def styles():
    return FileResponse(paths.ui_file("styles.css"), media_type="text/css; charset=utf-8")


@app.get("/assets/currency/{name}")
def currency_icon(name: str):
    safe = os.path.basename(name)
    if not safe.endswith(".png"):
        return JSONResponse({"ok": False}, status_code=404)
    path = paths.asset("currency", safe)
    if not os.path.exists(path):
        return JSONResponse({"ok": False}, status_code=404)
    return FileResponse(path, media_type="image/png")


@app.post("/api/overlay")
def post_overlay(req: OverlayRequest):
    return ctx.overlay.launch({
        "verdict": req.verdict, "label": req.label, "name": req.name,
        "reasons": req.reasons, "seconds": req.seconds,
    })


class OverlaySettings(BaseModel):
    enabled: bool | None = None
    locked: bool | None = None


@app.get("/api/overlay/settings")
def get_overlay_settings():
    return {"ok": True, **ctx.overlay.state()}


@app.post("/api/overlay/settings")
def set_overlay_settings(req: OverlaySettings):
    return {"ok": True, **ctx.overlay.update(enabled=req.enabled, locked=req.locked)}


@app.post("/api/import")
def post_import(req: ImportRequest):
    return ctx.builds.import_build(code=req.code, path=req.path)


@app.get("/api/history")
def get_history():
    return ctx.builds.history()


@app.post("/api/switch")
def post_switch(req: SwitchRequest):
    return ctx.builds.switch(req.path)


class ApplyRequest(BaseModel):
    slot: str | None = None
    text: str


class UnapplyRequest(BaseModel):
    slot: str | None = None


@app.post("/api/apply")
def post_apply(req: ApplyRequest):
    return ctx.items.apply(req.text, req.slot)


@app.post("/api/unapply")
def post_unapply(req: UnapplyRequest):
    return ctx.items.unapply(req.slot)


@app.get("/api/applied")
def get_applied():
    return ctx.items.applied()


@app.post("/api/reload")
def post_reload():
    """Перечитать билд с диска и сбросить кэши (как F5 в старом окне)."""
    return ctx.builds.reload()


class SettingsRequest(BaseModel):
    pobPath: str | None = None
    league: str | None = None
    divineRate: float | None = None


@app.get("/api/settings")
def get_settings():
    return ctx.settings.get()


@app.post("/api/settings")
def post_settings(req: SettingsRequest):
    return ctx.settings.update(
        pob_path=req.pobPath, league=req.league, divine_rate=req.divineRate
    )


@app.get("/api/log")
def get_log():
    return ctx.system.log()


@app.post("/api/rebuild")
def post_rebuild():
    return ctx.system.rebuild()


@app.get("/api/economy")
def get_economy():
    """Этап 3.1: сколько урона даёт апгрейд за свою цену."""
    return ctx.growth.economy()


@app.get("/api/advisor")
def get_advisor(budget: float | None = None, currency: str = "divine", mode: str = "value"):
    """Этап 3.3: тройка лучших апгрейдов в рамках бюджета."""
    return ctx.growth.advisor(budget=budget, currency=currency, mode=mode)


@app.get("/api/doctor")
def get_doctor(deep: int = 0, budget: float = 1.0):
    """Build Doctor: сводка здоровья билда и три главных действия."""
    return ctx.growth.doctor(deep=deep, budget=budget)


class WhatIfRequest(BaseModel):
    changes: list[dict] = []


class CompareRequest(BaseModel):
    my_xml: str | None = None
    ref_xml: str | None = None
    ref_code: str | None = None


@app.post("/api/compare")
def post_compare(req: CompareRequest):
    return ctx.comparison.compare(
        my_xml=req.my_xml, ref_xml=req.ref_xml, ref_code=req.ref_code
    )


@app.post("/api/whatif")
def post_whatif(req: WhatIfRequest):
    """Примерка изменений на копии XML: было → стало."""
    return ctx.comparison.whatif(req.changes)


@app.post("/api/is-item")
def is_item(req: ItemRequest):
    return ctx.items.is_item(req.text)
