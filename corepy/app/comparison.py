"""Сравнение с эталоном, примерка изменений и сохранение эталона."""
import os

from ..calc import build as default_build
from ..calc import compare as default_compare
from ..calc import importcodes as default_importcodes
from ..calc import whatif as default_whatif
from ..engine import pob as default_engine
from ..store import applog as default_applog
from . import builds as app_builds


class ComparisonService:
    """Сценарии сравнения: эталон, примерка изменений и сравнение билдов."""

    def __init__(
        self,
        *,
        session,
        engine=default_engine,
        importcodes=default_importcodes,
        buildmod=default_build,
        compare=default_compare,
        whatif=default_whatif,
        applog=default_applog,
    ):
        self._session = session
        self._engine = engine
        self._importcodes = importcodes
        self._buildmod = buildmod
        self._compare = compare
        self._whatif = whatif
        self._applog = applog

    def compare(self, my_xml=None, ref_xml=None, ref_code=None) -> dict:
        """Сравнивает мой билд с эталоном; ошибка PoB уходит в ответ."""
        _b, xml, calc = self._session.load_effective()
        my = my_xml or xml
        if not my:
            return {"ok": False, "error": "нет моего XML"}
        ref = ref_xml
        if not ref and ref_code:
            ref = self._importcodes.decode_pob_code(ref_code)
        if not ref:
            return {"ok": False, "error": "нужен ref_xml или ref_code"}

        def calc_fn(xml_text):
            return self._engine.calc_xml(xml_text, want_groups=False)

        baseline = self._compare.metrics_of(calc) if (my == xml and calc) else None
        try:
            result = self._compare.compare_xml(
                my, ref, calc_fn=calc_fn, equip=self._engine.equip, my_baseline=baseline
            )
        except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
            self._applog.log_exc("compare", e)
            return {"ok": False, "error": f"PoB: {e}"}
        return result

    def whatif(self, changes) -> dict:
        """Примерка изменений на копии XML: было → стало."""
        b, xml, calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        try:
            if calc is None:
                self._engine.get_base(b["path"])
        except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
            self._applog.log_exc("whatif/base", e)
            return {"ok": False, "error": f"PoB: {e}"}

        def calc_fn(xml_text):
            return self._engine.calc_xml(xml_text, want_groups=False)

        try:
            result = self._whatif.simulate(
                xml, changes, calc_fn=calc_fn, equip=self._engine.equip
            )
        except Exception as e:  # noqa: BLE001  (ошибка PoB уходит в ответ)
            self._applog.log_exc("whatif", e)
            return {"ok": False, "error": f"PoB: {e}"}
        return {"ok": True, **result}

    def ref(self, path=None, code=None) -> dict:
        """Сохраняет эталон и сравнивает с ним текущий билд."""
        mine = self._session.load_build()
        if not mine:
            return {"ok": False, "error": "текущий билд не загружен"}
        ref_xml = None
        if path and os.path.exists(path):
            with open(path, encoding="utf-8-sig") as f:
                ref_xml = f.read()
        elif code:
            ref_xml = self._importcodes.decode_pob_code(code)
        if not ref_xml:
            return {"ok": False, "error": "не разобрал код или путь"}

        ref_path = app_builds.save_reference(ref_xml)
        ref_build = self._buildmod.load_build(ref_path)
        mine_pob = self._engine.get_base(mine["path"])
        ref_pob = self._engine.get_base(ref_path)
        rows = self._compare.compare_builds(mine, ref_build, mine_pob, ref_pob)
        return {
            "ok": True,
            "ref": {
                "class": ref_build["class"],
                "ascendancy": ref_build["ascendancy"],
                "level": ref_build["level"],
            },
            "rows": rows,
        }
