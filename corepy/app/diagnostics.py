"""Диагностика билда: советы, разбор и конкретные действия."""
from ..calc import advice as default_advice
from ..calc import build as default_build
from ..calc import combat as default_combat
from ..calc import dev as default_dev
from ..calc import parser as default_parser
from ..engine import pob as default_engine
from ..store import applog as default_applog
from ..store import config as default_config


def move_text(row) -> str:
    """Подпись действия для строки замера: поддержка, камень или мод."""
    kind = row.get("kind")
    label = row.get("label") or ""
    if kind == "support":
        return f"заменить поддержку: {label}"
    if kind == "gem":
        return "поднять уровень основного камня на +1"
    return f"взять мод: {label}"


class DiagnosticsService:
    """Сценарии диагностики: что улучшить, как устроен билд, что сделать сейчас."""

    def __init__(
        self,
        *,
        session,
        cache,
        engine=default_engine,
        advice=default_advice,
        combat=default_combat,
        dev=default_dev,
        parser=default_parser,
        buildmod=default_build,
        applog=default_applog,
        config=default_config,
    ):
        self._session = session
        self._cache = cache
        self._engine = engine
        self._advice = advice
        self._combat = combat
        self._dev = dev
        self._parser = parser
        self._buildmod = buildmod
        self._applog = applog
        self._config = config

    def advice(self) -> dict:
        """Советы по билду без замеров; ошибка, если билд не загружен."""
        b, _xml, _calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        return {"ok": True, **self._advice.build_advice(b)}

    def analyze(self) -> dict:
        """Разбор боя по базовому расчёту PoB."""
        b, _xml, calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            base = calc or self._engine.get_base(b["path"])
        except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
            return {"ok": False, "error": f"PoB: {e}"}
        an = self._combat.build_analysis(b, base, cfg=self._config.load())
        return {"ok": True, **an}

    def moves(self) -> dict:
        """Что конкретно сделать: связка диагностики с измерениями, с кэшем."""
        return self._cache.get_or_compute(
            self._session.cache_key("moves"), self._compute_moves
        )

    def _compute_moves(self) -> dict:
        b, xml, calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            base = calc or self._engine.get_base(b["path"])
        except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
            return {"ok": False, "error": f"PoB: {e}"}

        result = {"ok": True, "damage": [], "defense": [], "notes": []}
        try:
            rows = self._dev.measure(
                b, base, b["path"], xml_text=xml,
                calc_many=self._engine.calc_many, equip=self._engine.equip,
            )
            damage = [
                r for r in rows
                if r["kind"] in ("support", "gem", "mod") and r["dps"] > 0.5
            ]
            damage.sort(key=lambda r: -r["dps"])
            result["damage"] = [
                {"text": move_text(r), "dps": round(r["dps"], 1), "kind": r["kind"]}
                for r in damage[:5]
            ]
        except Exception as e:  # noqa: BLE001  (примерка не должна ломать ответ)
            self._applog.log_exc("moves/dev", e)
            result["notes"].append(f"замеры недоступны: {e}")

        try:
            a = self._advice.build_advice(b)
            plan = self._advice.purchase_plan(a, b)
            result["defense"] = [
                {"text": f"{p['slot']}: {p['target']}", "effect": p["effect"], "why": p["why"]}
                for p in plan[:4] if p.get("slot") and p.get("effect")
            ]
        except Exception as e:  # noqa: BLE001  (план не должен ломать ответ)
            self._applog.log_exc("moves/plan", e)

        if not result["damage"] and not result["defense"]:
            result["notes"].append("улучшений не нашлось — билд ровный")
        return result
