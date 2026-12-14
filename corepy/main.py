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
from .calc import baserebuild, build as buildmod, combat as combatmod, importcodes, parser
from .calc import compare as comparemod
from .calc import dev as devmod
from .calc import doctor as doctormod
from .calc import economy as economymod
from .calc import whatif as whatifmod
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
    b, _xml, _calc = _effective()
    if not b:
        return {"ok": False, "error": "билд не загружен"}
    a = advicemod.build_advice(b)
    return {"ok": True, **a}


@app.get("/api/plan")
def get_plan():
    b, _xml, _calc = _effective()
    if not b:
        return {"ok": False, "error": "билд не загружен"}
    a = advicemod.build_advice(b)
    plan = advicemod.purchase_plan(a, b)
    try:
        league = settingsmod.load().get("league") or trademod.DEFAULT_LEAGUE
        trademod.attach_plan_links(plan, league=league)
    except Exception as e:  # noqa: BLE001  (ссылка не должна ломать план)
        applog.log_exc("plan/links", e)
    return {"ok": True, "plan": plan}


@app.get("/api/analyze")
def get_analyze():
    b, _xml, _calc = _effective()
    if not b:
        return {"ok": False, "error": "билд не загружен"}
    try:
        base = _calc or pobmod.get_base(b["path"])
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"PoB: {e}"}
    an = combatmod.build_analysis(b, base, cfg=_load_cfg())
    return {"ok": True, **an}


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
    def compute():
        b, xml, calc = _effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            base = calc or pobmod.get_base(b["path"])
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"PoB: {e}"}

        result = {"ok": True, "damage": [], "defense": [], "notes": []}
        try:
            rows = devmod.measure(b, base, b["path"], xml_text=xml,
                                  calc_many=pobmod.calc_many, equip=pobmod.equip)
            damage = [r for r in rows if r["kind"] in ("support", "gem", "mod") and r["dps"] > 0.5]
            damage.sort(key=lambda r: -r["dps"])
            result["damage"] = [
                {"text": _move_text(r), "dps": round(r["dps"], 1), "kind": r["kind"]}
                for r in damage[:5]
            ]
        except Exception as e:  # noqa: BLE001
            applog.log_exc("moves/dev", e)
            result["notes"].append(f"замеры недоступны: {e}")

        try:
            a = advicemod.build_advice(b)
            plan = advicemod.purchase_plan(a, b)
            result["defense"] = [
                {"text": f"{p['slot']}: {p['target']}", "effect": p["effect"], "why": p["why"]}
                for p in plan[:4] if p.get("slot") and p.get("effect")
            ]
        except Exception as e:  # noqa: BLE001
            applog.log_exc("moves/plan", e)

        if not result["damage"] and not result["defense"]:
            result["notes"].append("улучшений не нашлось — билд ровный")
        return result

    return _cached("moves", compute)


def _move_text(row):
    kind = row.get("kind")
    label = row.get("label") or ""
    if kind == "support":
        return f"заменить поддержку: {label}"
    if kind == "gem":
        return "поднять уровень основного камня на +1"
    return f"взять мод: {label}"


@app.get("/api/steps")
def get_steps():
    """Пошаговый план: каждый шаг считается после применения предыдущих."""
    def compute():
        b, xml, calc = _effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            cur_calc = calc or pobmod.get_base(b["path"])
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"PoB: {e}"}

        base_dps = float(cur_calc.get("dps", 0)) + float(cur_calc.get("dot", 0))
        base_ehp = float(cur_calc.get("ehp", 0))
        cur_xml = xml
        steps = []
        used = set()

        prev_total = 0.0
        for n in range(1, 4):
            try:
                rows = devmod.measure_supports(b, cur_calc, cur_xml,
                                               calc_many=pobmod.calc_many)
            except Exception as e:  # noqa: BLE001
                applog.log_exc("steps/measure", e)
                break
            # берём только то, что реально улучшает урон
            best = next((r for r in rows if r["dps"] > 0.5 and (r["pos"], r["new"]) not in used), None)
            if not best:
                break
            used.add((best["pos"], best["new"]))
            info = devmod.load_gems().get(best["new"]) or {}
            cur_xml = devmod._swap_support(cur_xml, int(b.get("mainSocketGroup") or 0),
                                           best["pos"], best["new"], info)
            new_calc = pobmod.calc_xml(cur_xml)
            new_dps = float(new_calc.get("dps", 0)) + float(new_calc.get("dot", 0))
            new_ehp = float(new_calc.get("ehp", 0))
            total = (new_dps - base_dps) / base_dps * 100 if base_dps > 0 else 0
            steps.append({
                "n": n,
                "text": f"заменить поддержку {best['old']} → {best['new']}",
                "stepPct": total - prev_total,
                "totalPct": total,
                "ehpPct": (new_ehp - base_ehp) / base_ehp * 100 if base_ehp > 0 else 0,
                "dps": new_dps,
            })
            prev_total = total
            cur_calc = new_calc

        # далее — то, что не меняет поддержки: гем, моды, закупки
        extras = []
        try:
            rows = devmod.measure(b, cur_calc, b["path"], xml_text=cur_xml,
                                  calc_many=pobmod.calc_many, equip=pobmod.equip)
            for r in rows:
                if r["kind"] in ("gem", "mod") and r["dps"] > 0.5:
                    extras.append({"text": _move_text(r), "dps": round(r["dps"], 1)})
        except Exception as e:  # noqa: BLE001
            applog.log_exc("steps/extras", e)
        extras.sort(key=lambda r: -r["dps"])

        return {
            "ok": True,
            "base": {"dps": round(base_dps), "ehp": round(base_ehp)},
            "steps": steps,
            "extras": extras[:3],
        }

    return _cached("steps", compute)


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
    mine = _load_build()
    if not mine:
        return {"ok": False, "error": "текущий билд не загружен"}
    ref_xml = None
    if req.path and os.path.exists(req.path):
        with open(req.path, encoding="utf-8-sig") as f:
            ref_xml = f.read()
    elif req.code:
        ref_xml = importcodes.decode_pob_code(req.code)
    if not ref_xml:
        return {"ok": False, "error": "не разобрал код или путь"}

    import hashlib
    import tempfile
    digest = hashlib.sha1(ref_xml.encode("utf-8")).hexdigest()[:12]
    ref_path = os.path.join(paths.builds_dir(), f"ref-{digest}.xml")
    os.makedirs(os.path.dirname(ref_path), exist_ok=True)
    with open(ref_path, "w", encoding="utf-8") as f:
        f.write(ref_xml)

    ref_build = buildmod.load_build(ref_path)
    mine_pob = pobmod.get_base(mine["path"])
    ref_pob = pobmod.get_base(ref_path)
    rows = comparemod.compare_builds(mine, ref_build, mine_pob, ref_pob)
    return {
        "ok": True,
        "ref": {"class": ref_build["class"], "ascendancy": ref_build["ascendancy"],
                "level": ref_build["level"]},
        "rows": rows,
    }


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
    b, xml, calc = _effective()
    my_xml = req.my_xml or xml
    if not my_xml:
        return {"ok": False, "error": "нет моего XML"}
    ref_xml = req.ref_xml
    if not ref_xml and req.ref_code:
        ref_xml = importcodes.decode_pob_code(req.ref_code)
    if not ref_xml:
        return {"ok": False, "error": "нужен ref_xml или ref_code"}

    def calc_fn(xml_text):
        return pobmod.calc_xml(xml_text, want_groups=False)

    baseline = comparemod.metrics_of(calc) if (my_xml == xml and calc) else None
    try:
        result = comparemod.compare_xml(my_xml, ref_xml, calc_fn=calc_fn,
                                        equip=pobmod.equip, my_baseline=baseline)
    except Exception as e:  # noqa: BLE001
        applog.log_exc("compare", e)
        return {"ok": False, "error": f"PoB: {e}"}
    return result


@app.post("/api/whatif")
def post_whatif(req: WhatIfRequest):
    """Примерка изменений на копии XML: было → стало."""
    b, xml, calc = _effective()
    if not b:
        return {"ok": False, "error": "билд не загружен"}
    try:
        base = calc or pobmod.get_base(b["path"])
    except Exception as e:  # noqa: BLE001
        applog.log_exc("whatif/base", e)
        return {"ok": False, "error": f"PoB: {e}"}

    def calc_fn(xml_text):
        return pobmod.calc_xml(xml_text, want_groups=False)

    try:
        result = whatifmod.simulate(xml, req.changes, calc_fn=calc_fn, equip=pobmod.equip)
    except Exception as e:  # noqa: BLE001
        applog.log_exc("whatif", e)
        return {"ok": False, "error": f"PoB: {e}"}
    return {"ok": True, **result}


@app.post("/api/is-item")
def is_item(req: ItemRequest):
    return ctx.items.is_item(req.text)
