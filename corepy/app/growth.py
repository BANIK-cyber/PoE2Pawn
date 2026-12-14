"""Сценарии развития: замеры, дерево, экономика апгрейдов и Build Doctor."""
from ..calc import advice as default_advice
from ..calc import dev as default_dev
from ..calc import doctor as default_doctor
from ..calc import economy as default_economy
from ..engine import pob as default_engine
from ..market import trade as default_trade
from ..store import applog as default_applog
from ..store import config as default_config


class GrowthService:
    """Сценарии развития: замеры вариантов, цены апгрейдов и сводка Doctor."""

    def __init__(
        self,
        *,
        session,
        cache,
        rates,
        engine=default_engine,
        dev=default_dev,
        economy=default_economy,
        doctor=default_doctor,
        advice=default_advice,
        trade=default_trade,
        applog=default_applog,
        config=default_config,
    ):
        self._session = session
        self._cache = cache
        self._rates = rates
        self._engine = engine
        self._dev = dev
        self._economy = economy
        self._doctor = doctor
        self._advice = advice
        self._trade = trade
        self._applog = applog
        self._config = config

    def dev(self) -> dict:
        """Замеры вариантов развития с кэшем по текущему билду."""
        return self._cache.get_or_compute(self._session.cache_key("dev"), self._compute_dev)

    def _compute_dev(self) -> dict:
        b, xml, calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            base = calc or self._engine.get_base(b["path"])
            rows = self._dev.measure(
                b, base, b["path"], xml_text=xml,
                calc_many=self._engine.calc_many, equip=self._engine.equip,
            )
        except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
            return {"ok": False, "error": f"PoB: {e}"}
        return {"ok": True, "rows": rows}

    def tree(self) -> dict:
        """Ветки дерева пассивок с кэшем по текущему билду."""
        return self._cache.get_or_compute(self._session.cache_key("tree"), self._compute_tree)

    def _compute_tree(self) -> dict:
        b, xml, _calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            nodes = self._engine.calc_tree(xml, depth=3, limit=50)
        except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
            return {"ok": False, "error": f"PoB: {e}"}
        return {"ok": True, "nodes": nodes}

    def economy(self) -> dict:
        """Апгрейды шмота: сколько урона даёт мод за свою цену."""
        return self._cache.get_or_compute(
            self._session.cache_key("economy"), self._compute_economy
        )

    def _compute_economy(self) -> dict:
        b, xml, calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            base = calc or self._engine.get_base(b["path"])
            rows = self._dev.measure(
                b, base, b["path"], xml_text=xml,
                calc_many=self._engine.calc_many, equip=self._engine.equip,
            )
        except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
            self._applog.log_exc("economy/dev", e)
            return {"ok": False, "error": f"PoB: {e}"}

        candidates = self._economy.build_candidates(rows, slots=b.get("slots"))
        if not candidates:
            return {"ok": True, "items": [], "note": "нет модов на шмот для оценки"}
        rate, league = self._rates.rate_and_league()
        self._economy.price_candidates(candidates, trade=self._trade, rate=rate, league=league)

        items = []
        for c in candidates:
            price = c.get("price") or {}
            prefix = f"{c['slot']} · "
            label = (c["label"] or "").removeprefix(prefix)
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

    def advisor(self, budget=None, currency="divine", mode="value") -> dict:
        """Лучшие апгрейды в рамках бюджета; кэш по параметрам запроса."""
        key = self._session.cache_key(f"advisor|{budget}|{currency}|{mode}")
        return self._cache.get_or_compute(
            key, lambda: self._compute_advisor(budget, currency, mode)
        )

    def _compute_advisor(self, budget, currency, mode) -> dict:
        b, xml, calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            base = calc or self._engine.get_base(b["path"])
            rows = self._dev.measure(
                b, base, b["path"], xml_text=xml,
                calc_many=self._engine.calc_many, equip=self._engine.equip,
            )
        except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
            self._applog.log_exc("advisor/dev", e)
            return {"ok": False, "error": f"PoB: {e}"}

        candidates = self._economy.build_candidates(rows, slots=b.get("slots"))
        if not candidates:
            return {"ok": True, "advice": [], "note": "нет модов на шмот для оценки"}
        rate, league = self._rates.rate_and_league()
        self._economy.price_candidates(candidates, trade=self._trade, rate=rate, league=league)
        result = self._economy.advisor(
            candidates, budget=budget, currency=currency, mode=mode, rate=rate
        )
        return {"ok": True, **result, "budget": budget, "currency": currency, "mode": mode}

    def doctor(self, deep=False, budget=1.0) -> dict:
        """Сводка здоровья билда и три главных действия.

        В глубоком режиме источники пересчитываются; в быстром берутся только
        из кэша, без тяжёлых расчётов.
        """
        b, _xml, calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        advice_data = self._advice.build_advice(b)
        dev_rows = None
        tree_nodes = None
        advisor_data = None
        if deep:
            try:
                dev_rows = (self.dev() or {}).get("rows")
            except Exception as e:  # noqa: BLE001  (источник не должен ломать сводку)
                self._applog.log_exc("doctor/dev", e)
            try:
                tree_nodes = (self.tree() or {}).get("nodes")
            except Exception as e:  # noqa: BLE001  (источник не должен ломать сводку)
                self._applog.log_exc("doctor/tree", e)
            try:
                advisor_data = self.advisor(budget=budget, mode="value")
            except Exception as e:  # noqa: BLE001  (источник не должен ломать сводку)
                self._applog.log_exc("doctor/advisor", e)
        else:
            dev_rows = (self._cache.peek(self._session.cache_key("dev")) or {}).get("rows")
            tree_nodes = (self._cache.peek(self._session.cache_key("tree")) or {}).get("nodes")
            advisor_data = self._cache.peek(
                self._session.cache_key(f"advisor|{budget}|divine|value")
            )
        report = self._doctor.build_report(
            advice_data, dev_rows=dev_rows, tree_nodes=tree_nodes,
            advisor_data=advisor_data, calc=calc,
        )
        return {"ok": True, **report, "deep": bool(deep)}

    def prices(self, rows) -> dict:
        """Цены строк трейда: кэш на диске, ошибка одной строки не ломает остальные."""
        cache = self._trade.load_prices()
        league = self._rates.league()
        out = {}
        fetched = False
        for row in rows:
            if row["key"] in cache:
                out[row["key"]] = cache[row["key"]]
                continue
            q = self._trade.build_query({"cat": row["cat"], "stats": row["stats"]})
            if not q:
                continue
            try:
                out[row["key"]] = self._trade.price_for_query(q, league=league)
                cache[row["key"]] = out[row["key"]]
                fetched = True
            except Exception as e:  # noqa: BLE001  (ошибка строки уходит в ответ)
                out[row["key"]] = {
                    "text": "ошибка", "amount": "", "currency": "", "error": str(e),
                }
        if fetched:
            self._trade.save_prices()
        return {"ok": True, "prices": out}
