"""План улучшений и пошаговый план поддержек."""
from ..calc import advice as default_advice
from ..calc import dev as default_dev
from ..engine import pob as default_engine
from ..market import trade as default_trade
from ..store import applog as default_applog
from .diagnostics import move_text


class PlanService:
    """Сценарии плана: закупки по советам и шаги замены поддержек."""

    def __init__(
        self,
        *,
        session,
        cache,
        rates,
        engine=default_engine,
        advice=default_advice,
        trade=default_trade,
        dev=default_dev,
        applog=default_applog,
    ):
        self._session = session
        self._cache = cache
        self._rates = rates
        self._engine = engine
        self._advice = advice
        self._trade = trade
        self._dev = dev
        self._applog = applog

    def plan(self) -> dict:
        """План закупок; ошибка ссылки логируется и не ломает план."""
        b, _xml, _calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        a = self._advice.build_advice(b)
        plan = self._advice.purchase_plan(a, b)
        try:
            league = self._rates.league()
            self._trade.attach_plan_links(plan, league=league)
        except Exception as e:  # noqa: BLE001  (ссылка не должна ломать план)
            self._applog.log_exc("plan/links", e)
        return {"ok": True, "plan": plan}

    def steps(self) -> dict:
        """Пошаговый план поддержек с кэшем по билду."""
        return self._cache.get_or_compute(
            self._session.cache_key("steps"), self._compute_steps
        )

    def _compute_steps(self) -> dict:
        b, xml, calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            cur_calc = calc or self._engine.get_base(b["path"])
        except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
            return {"ok": False, "error": f"PoB: {e}"}

        base_dps = float(cur_calc.get("dps", 0)) + float(cur_calc.get("dot", 0))
        base_ehp = float(cur_calc.get("ehp", 0))
        cur_xml = xml
        steps = []
        used = set()

        prev_total = 0.0
        for n in range(1, 4):
            try:
                rows = self._dev.measure_supports(
                    b, cur_calc, cur_xml, calc_many=self._engine.calc_many
                )
            except Exception as e:  # noqa: BLE001  (замеры не должны ломать ответ)
                self._applog.log_exc("steps/measure", e)
                break
            # берём только то, что реально улучшает урон
            best = next(
                (r for r in rows if r["dps"] > 0.5 and (r["pos"], r["new"]) not in used),
                None,
            )
            if not best:
                break
            used.add((best["pos"], best["new"]))
            info = self._dev.load_gems().get(best["new"]) or {}
            cur_xml = self._dev._swap_support(
                cur_xml, int(b.get("mainSocketGroup") or 0), best["pos"], best["new"], info
            )
            new_calc = self._engine.calc_xml(cur_xml)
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
            rows = self._dev.measure(
                b, cur_calc, b["path"], xml_text=cur_xml,
                calc_many=self._engine.calc_many, equip=self._engine.equip,
            )
            extras.extend(
                {"text": move_text(r), "dps": round(r["dps"], 1)}
                for r in rows
                if r["kind"] in ("gem", "mod") and r["dps"] > 0.5
            )
        except Exception as e:  # noqa: BLE001  (extras не должны ломать ответ)
            self._applog.log_exc("steps/extras", e)
        extras.sort(key=lambda r: -r["dps"])

        return {
            "ok": True,
            "base": {"dps": round(base_dps), "ehp": round(base_ehp)},
            "steps": steps,
            "extras": extras[:3],
        }
