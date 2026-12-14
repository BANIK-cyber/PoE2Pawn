"""Сценарные unit-тесты ComparisonService без FastAPI, PoB и сети.

Сервис получает фейковые сессию, движок, импорт кодов, сравнение, what-if и
журнал; файлы эталона пишутся только во временный WRITABLE pytest.
"""
import hashlib
from pathlib import Path

import pytest

from corepy.app import comparison
from corepy.calc import whatif as calc_whatif
from corepy.store import paths

XML = "<PathOfBuilding/>"
MY_XML = "<PathOfBuilding><!-- my --></PathOfBuilding>"
REF_XML = '<PathOfBuilding><Build className="Ranger"/></PathOfBuilding>'
MINE = {"path": "/builds/mine.xml", "class": "Witch", "level": 84}
REF_BUILD = {
    "class": "Ranger",
    "ascendancy": "Deadeye",
    "level": 90,
    "extra": "не показывать",
}
ROWS = [
    {"t": "Жизнь", "a": "1500", "b": "2000", "better": "b", "note": ""},
]
BASE_CALC = {
    "dps": 10000.0,
    "dot": 0.0,
    "ehp": 5000.0,
    "life": 1500.0,
    "es": 500.0,
    "fire": 75.0,
    "cold": 75.0,
    "light": 75.0,
    "chaos": 40.0,
}
AFTER_CALC = {
    "dps": 12000.0,
    "dot": 0.0,
    "ehp": 5200.0,
    "life": 1600.0,
    "es": 500.0,
    "fire": 75.0,
    "cold": 75.0,
    "light": 75.0,
    "chaos": 40.0,
}
BASELINE = {
    "dps": 10000.0,
    "ehp": 5000.0,
    "life": 1500.0,
    "es": 500.0,
    "fire": 75.0,
    "cold": 75.0,
    "light": 75.0,
    "chaos": 40.0,
}
COMPARE_RESULT = {"ok": True, "my": {"dps": 1.0}, "marker": "as-is"}
WHATIF_RESULT = {"applied": [{"kind": "mod", "slot": "Ring 1"}], "errors": []}


class FakeSession:
    def __init__(self, *, effective=(None, None, None), build=None):
        self.effective = effective
        self.build = build
        self.effective_calls = 0
        self.build_calls = 0

    def load_effective(self):
        self.effective_calls += 1
        return self.effective

    def load_build(self):
        self.build_calls += 1
        return self.build


class FakeEngine:
    def __init__(self, *, base=None, base_error=None, calc_results=None):
        self.base = base
        self.base_error = base_error
        self.calc_results = [] if calc_results is None else list(calc_results)
        self.get_base_calls = []
        self.calc_calls = []
        self.equip_calls = []
        self.equip = self._equip

    def _equip(self, xml_text, item_text, slot_name):
        self.equip_calls.append({
            "xml": xml_text, "item": item_text, "slot": slot_name,
        })
        return f"{xml_text}<!-- {slot_name} -->"

    def get_base(self, path, *_args, **_kwargs):
        self.get_base_calls.append(path)
        if self.base_error is not None:
            raise self.base_error
        return self.base

    def calc_xml(self, xml_text, want_groups=True):
        self.calc_calls.append({"xml": xml_text, "want_groups": want_groups})
        return dict(self.calc_results.pop(0))


class FakeImportcodes:
    def __init__(self, *, xml_text=None):
        self.xml_text = xml_text
        self.codes = []

    def decode_pob_code(self, code):
        self.codes.append(code)
        return self.xml_text


class FakeBuildmod:
    def __init__(self, *, build=None):
        self.build = (
            {"class": "Ranger", "ascendancy": "Deadeye", "level": 90}
            if build is None
            else build
        )
        self.paths = []

    def load_build(self, xml_path):
        self.paths.append(xml_path)
        return self.build


class FakeCompare:
    def __init__(self, *, metrics=None, result=None, rows=None, error=None):
        self.metrics = BASELINE if metrics is None else metrics
        self.result = COMPARE_RESULT if result is None else result
        self.rows = [] if rows is None else rows
        self.error = error
        self.metrics_calls = []
        self.compare_calls = []
        self.compare_builds_calls = []

    def metrics_of(self, calc):
        self.metrics_calls.append(calc)
        return self.metrics

    def compare_xml(self, my_xml, ref_xml, *, calc_fn, equip, my_baseline=None):
        self.compare_calls.append({
            "my_xml": my_xml,
            "ref_xml": ref_xml,
            "calc_fn": calc_fn,
            "equip": equip,
            "my_baseline": my_baseline,
        })
        if self.error is not None:
            raise self.error
        return self.result

    def compare_builds(self, mine, ref, mine_pob, ref_pob):
        self.compare_builds_calls.append({
            "mine": mine,
            "ref": ref,
            "mine_pob": mine_pob,
            "ref_pob": ref_pob,
        })
        if self.error is not None:
            raise self.error
        return self.rows


class FakeWhatif:
    def __init__(self, *, result=None, error=None):
        self.result = {} if result is None else result
        self.error = error
        self.calls = []

    def simulate(self, xml_text, changes, *, calc_fn, equip):
        self.calls.append({
            "xml_text": xml_text,
            "changes": changes,
            "calc_fn": calc_fn,
            "equip": equip,
        })
        if self.error is not None:
            raise self.error
        return self.result


class FakeApplog:
    def __init__(self):
        self.exc_calls = []

    def log_exc(self, where, exc):
        self.exc_calls.append((where, exc))


def _service(*, session=None, engine=None, importcodes=None, buildmod=None,
             compare=None, whatif=None, applog=None):
    return comparison.ComparisonService(
        session=FakeSession() if session is None else session,
        engine=FakeEngine() if engine is None else engine,
        importcodes=FakeImportcodes() if importcodes is None else importcodes,
        buildmod=FakeBuildmod() if buildmod is None else buildmod,
        compare=FakeCompare() if compare is None else compare,
        whatif=FakeWhatif() if whatif is None else whatif,
        applog=FakeApplog() if applog is None else applog,
    )


def test_compare_with_explicit_xml_returns_compare_result_and_passes_calc_fn():
    """Явный my_xml позволяет сравнивать без билда; calc_fn без групп, equip движка."""
    engine = FakeEngine(calc_results=[{"dps": 1.0}])
    compare = FakeCompare(result=COMPARE_RESULT)
    importcodes = FakeImportcodes(xml_text=REF_XML)
    service = _service(
        engine=engine, importcodes=importcodes, compare=compare,
    )

    result = service.compare(my_xml=MY_XML, ref_xml=REF_XML)

    assert result == COMPARE_RESULT
    assert result is compare.result
    assert compare.metrics_calls == []
    assert importcodes.codes == []
    call = compare.compare_calls[0]
    assert call["my_xml"] == MY_XML
    assert call["ref_xml"] == REF_XML
    assert call["my_baseline"] is None
    assert call["equip"] is engine.equip
    assert call["calc_fn"]("other-xml") == {"dps": 1.0}
    assert engine.calc_calls == [{"xml": "other-xml", "want_groups": False}]


def test_compare_uses_baseline_when_my_is_current_xml():
    """Если my_xml не задан, берётся XML сессии, а calc даёт baseline сравнения."""
    engine = FakeEngine()
    compare = FakeCompare(metrics=BASELINE, result=COMPARE_RESULT)
    service = _service(
        session=FakeSession(effective=(MINE, XML, BASE_CALC)),
        engine=engine,
        compare=compare,
    )

    result = service.compare(ref_xml=REF_XML)

    assert result == COMPARE_RESULT
    assert compare.metrics_calls == [BASE_CALC]
    call = compare.compare_calls[0]
    assert call["my_xml"] == XML
    assert call["ref_xml"] == REF_XML
    assert call["my_baseline"] == BASELINE
    assert call["equip"] is engine.equip


def test_compare_skips_baseline_when_explicit_xml_differs_from_current():
    """Свой my_xml не равен XML сессии — baseline не считается."""
    compare = FakeCompare(metrics=BASELINE, result=COMPARE_RESULT)
    service = _service(
        session=FakeSession(effective=(MINE, XML, BASE_CALC)),
        compare=compare,
    )

    result = service.compare(my_xml=MY_XML, ref_xml=REF_XML)

    assert result == COMPARE_RESULT
    assert compare.metrics_calls == []
    call = compare.compare_calls[0]
    assert call["my_xml"] == MY_XML
    assert call["my_baseline"] is None


def test_compare_skips_baseline_when_calc_missing():
    """XML совпадает с сессией, но расчёта нет — baseline остаётся None."""
    compare = FakeCompare(metrics=BASELINE, result=COMPARE_RESULT)
    service = _service(
        session=FakeSession(effective=(MINE, XML, None)),
        compare=compare,
    )

    result = service.compare(ref_xml=REF_XML)

    assert result == COMPARE_RESULT
    assert compare.metrics_calls == []
    call = compare.compare_calls[0]
    assert call["my_xml"] == XML
    assert call["my_baseline"] is None


@pytest.mark.parametrize("ref_xml", [None, ""], ids=["absent", "empty"])
def test_compare_decodes_ref_code_when_ref_xml_missing(ref_xml):
    """Пустой или отсутствующий ref_xml заменяется декодированным ref_code."""
    importcodes = FakeImportcodes(xml_text=REF_XML)
    compare = FakeCompare(result=COMPARE_RESULT)
    service = _service(
        session=FakeSession(effective=(MINE, XML, None)),
        importcodes=importcodes,
        compare=compare,
    )

    result = service.compare(ref_xml=ref_xml, ref_code="pob-code")

    assert result == COMPARE_RESULT
    assert importcodes.codes == ["pob-code"]
    assert compare.compare_calls[0]["ref_xml"] == REF_XML


def test_compare_prefers_ref_xml_over_ref_code():
    """Готовый ref_xml важнее ref_code и код не декодируется."""
    importcodes = FakeImportcodes(xml_text="<other/>")
    compare = FakeCompare(result=COMPARE_RESULT)
    service = _service(
        session=FakeSession(effective=(MINE, XML, None)),
        importcodes=importcodes,
        compare=compare,
    )

    result = service.compare(ref_xml=REF_XML, ref_code="ignored")

    assert result == COMPARE_RESULT
    assert importcodes.codes == []
    assert compare.compare_calls[0]["ref_xml"] == REF_XML


def test_compare_without_my_xml_returns_error():
    """Без my_xml и без XML сессии сравнение возвращает ошибку входа."""
    compare = FakeCompare()
    importcodes = FakeImportcodes(xml_text=REF_XML)
    service = _service(importcodes=importcodes, compare=compare)

    result = service.compare(ref_xml=REF_XML)

    assert result == {"ok": False, "error": "нет моего XML"}
    assert compare.compare_calls == []
    assert importcodes.codes == []


def test_compare_without_ref_returns_error():
    """Без ref_xml и ref_code сравнение возвращает ошибку входа."""
    compare = FakeCompare()
    importcodes = FakeImportcodes()
    service = _service(
        session=FakeSession(effective=(MINE, XML, BASE_CALC)),
        importcodes=importcodes,
        compare=compare,
    )

    result = service.compare()

    assert result == {"ok": False, "error": "нужен ref_xml или ref_code"}
    assert compare.compare_calls == []
    assert importcodes.codes == []


def test_compare_logs_pob_error():
    """Ошибка compare_xml пишется в журнал как compare и превращается в PoB-ответ."""
    error = RuntimeError("нет PoB")
    applog = FakeApplog()
    compare = FakeCompare(error=error)
    service = _service(
        session=FakeSession(effective=(MINE, XML, None)),
        compare=compare,
        applog=applog,
    )

    result = service.compare(ref_xml=REF_XML)

    assert result == {"ok": False, "error": "PoB: нет PoB"}
    assert applog.exc_calls == [("compare", error)]


def test_whatif_without_build_returns_error():
    """Без билда whatif не зовёт движок и simulate."""
    engine = FakeEngine()
    whatif = FakeWhatif()
    service = _service(engine=engine, whatif=whatif)

    result = service.whatif([])

    assert result == {"ok": False, "error": "билд не загружен"}
    assert engine.get_base_calls == []
    assert whatif.calls == []


def test_whatif_logs_base_error():
    """Ошибка базы PoB в whatif логируется как whatif/base."""
    error = RuntimeError("нет PoB")
    applog = FakeApplog()
    engine = FakeEngine(base_error=error)
    whatif = FakeWhatif()
    service = _service(
        session=FakeSession(effective=(MINE, XML, None)),
        engine=engine,
        whatif=whatif,
        applog=applog,
    )

    result = service.whatif([{"kind": "mod"}])

    assert result == {"ok": False, "error": "PoB: нет PoB"}
    assert engine.get_base_calls == [MINE["path"]]
    assert whatif.calls == []
    assert applog.exc_calls == [("whatif/base", error)]


def test_whatif_passes_calc_fn_and_equip_to_simulate():
    """whatif передаёт в simulate XML сессии, изменения, calc_fn без групп и equip."""
    changes = [{"kind": "mod", "slot": "Ring 1", "mod_line": "x"}]
    whatif = FakeWhatif(result=WHATIF_RESULT)
    engine = FakeEngine(calc_results=[{"dps": 42.0}])
    service = _service(
        session=FakeSession(effective=(MINE, XML, BASE_CALC)),
        engine=engine,
        whatif=whatif,
    )

    result = service.whatif(changes)

    assert result == {"ok": True, **WHATIF_RESULT}
    assert engine.get_base_calls == []
    assert len(whatif.calls) == 1
    call = whatif.calls[0]
    assert call["xml_text"] == XML
    assert call["changes"] == changes
    assert call["equip"] is engine.equip
    assert call["calc_fn"]("changed-xml") == {"dps": 42.0}
    assert engine.calc_calls == [{"xml": "changed-xml", "want_groups": False}]


def test_whatif_loads_base_when_calc_missing():
    """Без готового calc whatif берёт базу движком по пути билда."""
    whatif = FakeWhatif(result=WHATIF_RESULT)
    engine = FakeEngine(base=BASE_CALC)
    service = _service(
        session=FakeSession(effective=(MINE, XML, None)),
        engine=engine,
        whatif=whatif,
    )

    result = service.whatif([])

    assert result == {"ok": True, **WHATIF_RESULT}
    assert engine.get_base_calls == [MINE["path"]]
    assert len(whatif.calls) == 1


def test_whatif_logs_simulate_error():
    """Ошибка simulate логируется как whatif и превращается в PoB-ответ."""
    error = RuntimeError("симуляция упала")
    applog = FakeApplog()
    whatif = FakeWhatif(error=error)
    engine = FakeEngine()
    service = _service(
        session=FakeSession(effective=(MINE, XML, BASE_CALC)),
        engine=engine,
        whatif=whatif,
        applog=applog,
    )

    result = service.whatif([{"kind": "item"}])

    assert result == {"ok": False, "error": "PoB: симуляция упала"}
    assert engine.get_base_calls == []
    assert applog.exc_calls == [("whatif", error)]


def test_whatif_with_real_simulate_recalculates_twice_and_keeps_xml():
    """С настоящим simulate whatif делает ровно два пересчёта и не меняет XML."""
    original = XML
    changes = [{
        "kind": "item",
        "slot": "Ring 1",
        "item_text": "Rarity: RARE\nTest Ring",
    }]
    engine = FakeEngine(
        base=BASE_CALC,
        calc_results=[BASE_CALC, AFTER_CALC],
    )
    service = _service(
        session=FakeSession(effective=(MINE, XML, None)),
        engine=engine,
        whatif=calc_whatif,
    )

    result = service.whatif(changes)

    assert result == {
        "ok": True,
        "applied": [{"kind": "item", "slot": "Ring 1"}],
        "errors": [],
        "before": BASELINE,
        "after": {
            "dps": 12000.0,
            "ehp": 5200.0,
            "life": 1600.0,
            "es": 500.0,
            "fire": 75.0,
            "cold": 75.0,
            "light": 75.0,
            "chaos": 40.0,
        },
        "delta": {
            "dps": 2000.0,
            "ehp": 200.0,
            "life": 100.0,
            "es": 0.0,
            "fire": 0.0,
            "cold": 0.0,
            "light": 0.0,
            "chaos": 0.0,
        },
        "delta_pct": {
            "dps": 20.0,
            "ehp": 4.0,
            "life": 6.67,
            "es": 0.0,
            "fire": 0.0,
            "cold": 0.0,
            "light": 0.0,
            "chaos": 0.0,
        },
        "warnings": [],
    }
    assert original == XML
    assert engine.get_base_calls == [MINE["path"]]
    assert engine.equip_calls == [{
        "xml": XML,
        "item": "Rarity: RARE\nTest Ring",
        "slot": "Ring 1",
    }]
    assert engine.calc_calls == [
        {"xml": XML, "want_groups": False},
        {"xml": f"{XML}<!-- Ring 1 -->", "want_groups": False},
    ]


def test_ref_without_current_build_returns_error(monkeypatch, tmp_path):
    """Без текущего билда ref отдаёт прежнюю ошибку и ничего не сохраняет."""
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    importcodes = FakeImportcodes(xml_text=REF_XML)
    engine = FakeEngine()
    buildmod = FakeBuildmod()
    compare = FakeCompare()
    service = _service(
        engine=engine,
        importcodes=importcodes,
        buildmod=buildmod,
        compare=compare,
    )

    result = service.ref(code="ref-code")

    assert result == {"ok": False, "error": "текущий билд не загружен"}
    assert importcodes.codes == []
    assert buildmod.paths == []
    assert engine.get_base_calls == []
    assert compare.compare_builds_calls == []


def test_ref_saves_reference_from_path_and_compares(monkeypatch, tmp_path):
    """Эталон из пути читается с BOM, пишется как ref-<sha1[:12]>.xml и сравнивается."""
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    source = tmp_path / "reference.xml"
    source.write_text(REF_XML, encoding="utf-8-sig")
    importcodes = FakeImportcodes(xml_text="<other/>")
    engine = FakeEngine(base={"dps": 1.0})
    buildmod = FakeBuildmod(build=REF_BUILD)
    compare = FakeCompare(rows=ROWS)
    service = _service(
        session=FakeSession(build=MINE),
        engine=engine,
        importcodes=importcodes,
        buildmod=buildmod,
        compare=compare,
    )

    result = service.ref(path=str(source), code="ignored")

    digest = hashlib.sha1(REF_XML.encode("utf-8")).hexdigest()[:12]
    saved = tmp_path / "data" / "builds" / f"ref-{digest}.xml"
    assert result == {
        "ok": True,
        "ref": {"class": "Ranger", "ascendancy": "Deadeye", "level": 90},
        "rows": ROWS,
    }
    assert saved.read_text(encoding="utf-8") == REF_XML
    assert importcodes.codes == []
    assert buildmod.paths == [str(saved)]
    assert engine.get_base_calls == [MINE["path"], str(saved)]
    assert compare.compare_builds_calls == [{
        "mine": MINE,
        "ref": REF_BUILD,
        "mine_pob": engine.base,
        "ref_pob": engine.base,
    }]


def test_ref_decodes_code_and_saves_reference(monkeypatch, tmp_path):
    """Если пути нет, эталон декодируется из кода и сохраняется тем же именем."""
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    importcodes = FakeImportcodes(xml_text=REF_XML)
    engine = FakeEngine(base={"dps": 1.0})
    buildmod = FakeBuildmod(build=REF_BUILD)
    compare = FakeCompare(rows=ROWS)
    service = _service(
        session=FakeSession(build=MINE),
        engine=engine,
        importcodes=importcodes,
        buildmod=buildmod,
        compare=compare,
    )

    missing = tmp_path / "missing.xml"
    result = service.ref(path=str(missing), code="ref-code")

    digest = hashlib.sha1(REF_XML.encode("utf-8")).hexdigest()[:12]
    saved = tmp_path / "data" / "builds" / f"ref-{digest}.xml"
    assert result == {
        "ok": True,
        "ref": {"class": "Ranger", "ascendancy": "Deadeye", "level": 90},
        "rows": ROWS,
    }
    assert importcodes.codes == ["ref-code"]
    assert saved.read_text(encoding="utf-8") == REF_XML
    assert buildmod.paths == [str(saved)]
    assert engine.get_base_calls == [MINE["path"], str(saved)]
    assert compare.compare_builds_calls == [{
        "mine": MINE,
        "ref": REF_BUILD,
        "mine_pob": engine.base,
        "ref_pob": engine.base,
    }]


def test_ref_returns_error_when_source_does_not_parse(monkeypatch, tmp_path):
    """Нет пути/кода или код не разобрался — ошибка без сохранения и движка."""
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    importcodes = FakeImportcodes(xml_text=None)
    buildmod = FakeBuildmod()
    engine = FakeEngine()
    compare = FakeCompare()
    service = _service(
        session=FakeSession(build=MINE),
        engine=engine,
        importcodes=importcodes,
        buildmod=buildmod,
        compare=compare,
    )
    missing = tmp_path / "missing.xml"

    for kwargs in (
        {},
        {"path": str(missing)},
        {"code": "bad-code"},
        {"path": str(missing), "code": "bad-code"},
    ):
        assert service.ref(**kwargs) == {
            "ok": False,
            "error": "не разобрал код или путь",
        }

    assert importcodes.codes == ["bad-code", "bad-code"]
    assert buildmod.paths == []
    assert engine.get_base_calls == []
    assert compare.compare_builds_calls == []
    assert list(Path(tmp_path, "data", "builds").glob("ref-*.xml")) == []


def test_ref_propagates_engine_error(monkeypatch, tmp_path):
    """Ошибка движка в ref пробрасывается наружу, а не превращается в ok:false."""
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    source = tmp_path / "reference.xml"
    source.write_text(REF_XML, encoding="utf-8")
    engine = FakeEngine(base_error=RuntimeError("нет PoB"))
    buildmod = FakeBuildmod(build=REF_BUILD)
    compare = FakeCompare()
    applog = FakeApplog()
    service = _service(
        session=FakeSession(build=MINE),
        engine=engine,
        buildmod=buildmod,
        compare=compare,
        applog=applog,
    )

    with pytest.raises(RuntimeError, match="нет PoB"):
        service.ref(path=str(source))

    assert buildmod.paths
    assert compare.compare_builds_calls == []
    assert applog.exc_calls == []
