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
from .calc import advice as advicemod
from .calc import baserebuild, parser
from .calc import dev as devmod
from .calc import doctor as doctormod
from .calc import economy as economymod
from .engine import pob as pobmod
from .market import trade as trademod
from .store import applog, paths
from .store import config as settingsmod
from .store import datasets as datasetsmod

app = FastAPI(title="PoE2Pawn core (python)", version="0.1")
ctx = create_context()


@app.exception_handler(Exception)
async def _unhandled(request, exc):  # noqa: ANN001
    applog.log_exc(f"запрос {request.url.path}", exc)
    return JSONResponse({"ok": False, "error": f"внутренняя ошибка: {exc}"}, status_code=500)


@app.on_event("startup")
def _startup_log():
    applog.log(f"старт: frozen={paths.FROZEN}, pob={bool(pobmod.configured_path())}")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_DIR = os.path.join(ROOT, "ui-web")


def _load_build():
    return ctx.session.load_build()


def _load_cfg():
    return settingsmod.load()


def _divine_rate(cfg=None):
    """Сколько хаоса в одном Divine; семантику держит RatesService."""
    return ctx.rates.divine_rate(cfg)


def _effective():
    """Билд с учётом виртуально надетых предметов; см. BuildSession."""
    return ctx.session.load_effective()


def _cached(name, compute):
    return ctx.cache.get_or_compute(ctx.session.cache_key(name), compute)


def _peek(name):
    return ctx.cache.peek(ctx.session.cache_key(name))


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
    return {"ok": True, "engine": "python", "parser": "ported"}


@app.get("/api/debug-paths")
def debug_paths():
    info = {
        "frozen": paths.FROZEN,
        "bundle": paths.BUNDLE,
        "writable": paths.WRITABLE,
        "pawn_tmp_env": os.environ.get("PAWN_TMP"),
        "temp_env": {k: os.environ.get(k) for k in ("TEMP", "TMP", "TMPDIR")},
    }
    probes = {}
    candidates = [
        os.environ.get("PAWN_TMP"),
        os.path.join(paths.WRITABLE, "tmp"),
        os.environ.get("TEMP"),
        os.path.join(paths.BUNDLE, "tmp"),
        os.getcwd(),
    ]
    for cand in candidates:
        if not cand:
            continue
        try:
            os.makedirs(cand, exist_ok=True)
            test = os.path.join(cand, "probe.txt")
            with open(test, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(test)
            probes[cand] = "ok"
        except Exception as e:  # noqa: BLE001
            probes[cand] = f"{type(e).__name__}: {e}"
    info["probes"] = probes
    probe_dir = os.path.join(paths.WRITABLE, "tmp")
    try:
        os.makedirs(probe_dir, exist_ok=True)
        test = os.path.join(probe_dir, "probe.txt")
        with open(test, "w", encoding="utf-8") as f:
            f.write("ok")
        info["write_ok"] = True
        info["exists"] = os.path.exists(test)
        os.remove(test)
    except Exception as e:  # noqa: BLE001
        info["write_ok"] = False
        info["write_error"] = str(e)
    try:
        info["tmp_listing"] = os.listdir(probe_dir)[:5]
    except Exception as e:  # noqa: BLE001
        info["tmp_listing_error"] = str(e)
    return info


@app.get("/api/debug-pob")
def debug_pob():
    return pobmod.diagnostics()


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
    def compute():
        b, xml, calc = _effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            base = calc or pobmod.get_base(b["path"])
            rows = devmod.measure(b, base, b["path"], xml_text=xml,
                                  calc_many=pobmod.calc_many, equip=pobmod.equip)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"PoB: {e}"}
        return {"ok": True, "rows": rows}

    return _cached("dev", compute)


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
    def compute():
        b, xml, _calc = _effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            nodes = pobmod.calc_tree(xml, depth=3, limit=50)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"PoB: {e}"}
        return {"ok": True, "nodes": nodes}

    return _cached("tree", compute)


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
    cache = trademod.load_prices()
    league = settingsmod.load().get("league") or trademod.DEFAULT_LEAGUE
    out = {}
    fetched = False
    for row in req.rows:
        if row.key in cache:
            out[row.key] = cache[row.key]
            continue
        q = trademod.build_query({"cat": row.cat, "stats": row.stats})
        if not q:
            continue
        try:
            out[row.key] = trademod.price_for_query(q, league=league)
            cache[row.key] = out[row.key]
            fetched = True
        except Exception as e:  # noqa: BLE001
            out[row.key] = {"text": "ошибка", "amount": "", "currency": "", "error": str(e)}
    if fetched:
        trademod.save_prices()
    return {"ok": True, "prices": out}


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
    text = applog.tail()
    return {"ok": True, "text": text or "журнал пуст — проблем пока не было", "path": str(paths.WRITABLE)}


@app.post("/api/rebuild")
def post_rebuild():
    try:
        pob_dir = pobmod.configured_path()
        if not pob_dir:
            return {"ok": False, "error": "Path of Building не найден: проверьте путь в настройках"}
        bases = baserebuild.parse_bases(pob_dir)
        gems = pobmod.gems()
        n_bases = datasetsmod.write_bases(bases)
        n_gems = datasetsmod.write_gems(gems)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}
    parser._db_cache = None
    devmod._gems = None
    return {"ok": True, "bases": n_bases, "gems": n_gems}


@app.get("/api/economy")
def get_economy():
    """Этап 3.1: сколько урона даёт апгрейд за свою цену."""
    def compute():
        b, xml, calc = _effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            base = calc or pobmod.get_base(b["path"])
            rows = devmod.measure(b, base, b["path"], xml_text=xml,
                                  calc_many=pobmod.calc_many, equip=pobmod.equip)
        except Exception as e:  # noqa: BLE001
            applog.log_exc("economy/dev", e)
            return {"ok": False, "error": f"PoB: {e}"}

        candidates = economymod.build_candidates(rows, slots=b.get("slots"))
        if not candidates:
            return {"ok": True, "items": [], "note": "нет модов на шмот для оценки"}
        cfg = _load_cfg()
        rate = _divine_rate(cfg)
        league = cfg.get("league") or trademod.DEFAULT_LEAGUE
        economymod.price_candidates(candidates, trade=trademod, rate=rate, league=league)

        items = []
        for c in candidates:
            price = c.get("price") or {}
            label = c["label"] or ""
            prefix = f"{c['slot']} · "
            if label.startswith(prefix):
                label = label[len(prefix):]
            items.append({
                "slot": c["slot"],
                "mod": label,
                "label": c["label"],
                "dps": round(c["dps"], 2),
                "ehp": round(c["ehp"], 2),
                "dps_gain": c.get("dps_gain"),
                "ehp_gain": c.get("ehp_gain"),
                "price": price.get("text") if price else None,
                "currency": c.get("currency"),
                "price_available": c.get("price_available", False),
                "price_value": c.get("price_value"),
                "price_divine": c.get("price_divine"),
                "dps_per_divine": c.get("dps_per_divine"),
                "per_currency": c.get("per_currency"),
                "best": bool(c.get("best")),
                "note": c.get("note"),
                "price_source": c.get("price_source"),
                "trade_url": c.get("trade_url"),
            })
        items.sort(key=lambda x: (-(x["dps_per_divine"] or 0), -x["dps"]))
        return {"ok": True, "items": items, "divineRate": rate}

    return _cached("economy", compute)


@app.get("/api/advisor")
def get_advisor(budget: float | None = None, currency: str = "divine", mode: str = "value"):
    """Этап 3.3: тройка лучших апгрейдов в рамках бюджета."""
    def compute():
        b, xml, calc = _effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            base = calc or pobmod.get_base(b["path"])
            rows = devmod.measure(b, base, b["path"], xml_text=xml,
                                  calc_many=pobmod.calc_many, equip=pobmod.equip)
        except Exception as e:  # noqa: BLE001
            applog.log_exc("advisor/dev", e)
            return {"ok": False, "error": f"PoB: {e}"}

        candidates = economymod.build_candidates(rows, slots=b.get("slots"))
        if not candidates:
            return {"ok": True, "advice": [], "note": "нет модов на шмот для оценки"}
        cfg = _load_cfg()
        rate = _divine_rate(cfg)
        league = cfg.get("league") or trademod.DEFAULT_LEAGUE
        economymod.price_candidates(candidates, trade=trademod, rate=rate, league=league)
        result = economymod.advisor(candidates, budget=budget, currency=currency, mode=mode,
                                    rate=rate)
        return {"ok": True, **result, "budget": budget, "currency": currency, "mode": mode}

    return _cached(f"advisor|{budget}|{currency}|{mode}", compute)


@app.get("/api/doctor")
def get_doctor(deep: int = 0, budget: float = 1.0):
    """Build Doctor: сводка здоровья билда и три главных действия."""
    b, xml, calc = _effective()
    if not b:
        return {"ok": False, "error": "билд не загружен"}

    advice = advicemod.build_advice(b)

    dev_rows = None
    tree_nodes = None
    advisor_data = None

    if deep:
        try:
            dev_rows = (get_dev() or {}).get("rows")
        except Exception as e:  # noqa: BLE001
            applog.log_exc("doctor/dev", e)
        try:
            tree_nodes = (get_tree() or {}).get("nodes")
        except Exception as e:  # noqa: BLE001
            applog.log_exc("doctor/tree", e)
        try:
            advisor_data = get_advisor(budget=budget, mode="value")
        except Exception as e:  # noqa: BLE001
            applog.log_exc("doctor/advisor", e)
    else:
        dev_rows = (_peek("dev") or {}).get("rows")
        tree_nodes = (_peek("tree") or {}).get("nodes")
        advisor_data = _peek(f"advisor|{budget}|divine|value")

    report = doctormod.build_report(
        advice, dev_rows=dev_rows, tree_nodes=tree_nodes,
        advisor_data=advisor_data, calc=calc)
    return {"ok": True, **report, "deep": bool(deep)}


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
