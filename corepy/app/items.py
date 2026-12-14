"""Предметы: разбор, сравнение и виртуально надетые вещи."""
from ..calc import build as default_build
from ..calc import itemcompare as default_itemcompare
from ..calc import parser as default_parser
from ..engine import pob as default_engine
from ..store import applied as default_applied


class ItemsService:
    """Сценарии предметов: разбор, сравнение и виртуальная примерка."""

    def __init__(
        self,
        *,
        session,
        engine=default_engine,
        parser=default_parser,
        buildmod=default_build,
        itemcompare=default_itemcompare,
        applied=default_applied,
    ):
        self._session = session
        self._engine = engine
        self._parser = parser
        self._buildmod = buildmod
        self._itemcompare = itemcompare
        self._applied = applied

    def item(self, text) -> dict:
        """Разбирает предмет и сравнивает его с текущим билдом."""
        if not self._parser.is_item_text(text):
            return {"ok": False, "error": "это не предмет"}
        parsed = self._parser.parse_item(text)
        result = None
        b, _xml, _calc = self._session.load_effective()
        if b:
            result = self._buildmod.compare_item(b, parsed)
        return {"ok": True, "item": parsed, "result": result}

    def is_item(self, text) -> dict:
        """Сообщает, предмет ли это и на русском ли текст."""
        return {
            "ok": True,
            "isItem": self._parser.is_item_text(text),
            "isRussian": self._parser.is_russian_item(text),
        }

    def compare_items(self, a, b, slot=None) -> dict:
        """Сравнивает два предмета на текущем билде."""
        bld, xml, calc = self._session.load_effective()
        if not bld:
            return {"ok": False, "error": "билд не загружен"}
        if calc is None:
            try:
                calc = self._engine.get_base(bld["path"])
            except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
                return {"ok": False, "error": f"PoB: {e}"}
        return self._itemcompare.compare(
            a, b, build=bld, base_calc=calc, xml=xml, slot=slot,
            calc_fn=lambda xml_text: self._engine.calc_xml(xml_text, want_groups=False),
            equip=self._engine.equip,
        )

    def applied(self) -> dict:
        """Список виртуально надетых предметов без текстов."""
        items = self._applied.load()
        return {
            "ok": True,
            "count": len(items),
            "items": [{"slot": x.get("slot"), "name": x.get("name")} for x in items],
        }

    def apply(self, text, slot=None) -> dict:
        """Надевает предмет виртуально и сбрасывает кэши расчётов."""
        if not self._parser.is_item_text(text):
            return {"ok": False, "error": "это не предмет"}
        item = self._parser.parse_item(text)
        slot = slot or item.get("slot")
        if not slot:
            return {"ok": False, "error": "не понял слот"}
        # У кольца/оружия в билде два слота: выбираем тот, куда предмет реально встанет.
        b = self._session.load_build()
        if b:
            try:
                best = self._buildmod.compare_item(b, item)
                if best and best.get("slot"):
                    slot = best["slot"]
            except Exception:  # noqa: BLE001  (без подсказки билда берём слот предмета)
                pass
        name = item.get("name") or ""
        self._applied.add(slot, item.get("pobText") or text, name)
        self._session.invalidate()
        return {"ok": True, "slot": slot, "name": name, "count": len(self._applied.load())}

    def unapply(self, slot=None) -> dict:
        """Снимает виртуально надетый предмет и сбрасывает кэши расчётов."""
        items = self._applied.remove(slot)
        self._session.invalidate()
        return {"ok": True, "count": len(items), "items": items}
