"""Сценарные unit-тесты DiagnosticsService и move_text без FastAPI, PoB и сети.

Сервис получает фейковые сессию, движок, расчётные модули, журнал и настройки;
кэш — настоящий HeavyCache. Реальный PoB, Lua и сеть не используются.
"""
import pytest

from corepy.app import diagnostics
from corepy.app.cache import HeavyCache

BUILD = {"path": "/builds/current.xml"}
XML = "<PathOfBuilding/>"
ADVICE = {
    "life": 1500.0,
    "es": 500.0,
    "pool": 2000.0,
    "ehp": 4000.0,
    "fire": 75.0,
    "cold": 75.0,
    "light": 75.0,
    "chaos": 40.0,
    "crit": 0.0,
    "armour": 500.0,
    "evasion": 100.0,
    "problems": [{"sev": "mid", "title": "Проблема"}],
    "rows": [],
    "mainSkill": "Lightning Bolt",
    "verdict": "mid",
}


class FakeSession:
    def __init__(self, *, effective=(None, None, None)):
        self.effective = effective
        self.effective_calls = 0
        self.cache_key_calls = []

    def load_effective(self):
        self.effective_calls += 1
        return self.effective

    def cache_key(self, name, params=()):
        self.cache_key_calls.append((name, tuple(params)))
        return ("key", name)


class FakeEngine:
    def __init__(self, *, base=None, base_error=None):
        self.base = base
        self.base_error = base_error
        self.get_base_calls = []
        self.calc_many = self._calc_many
        self.equip = self._equip
        self.calc_many_calls = []
        self.equip_calls = []

    def _calc_many(self, *args, **kwargs):
        self.calc_many_calls.append((args, kwargs))
        return []

    def _equip(self, *args, **kwargs):
        self.equip_calls.append((args, kwargs))
        return ""

    def get_base(self, path, *_args, **_kwargs):
        self.get_base_calls.append(path)
        if self.base_error is not None:
            raise self.base_error
        return self.base


class FakeAdvice:
    def __init__(self, *, result=None, advice_error=None, plan=None, plan_error=None):
        self.result = ADVICE if result is None else result
        self.advice_error = advice_error
        self.plan = [] if plan is None else plan
        self.plan_error = plan_error
        self.build_advice_calls = []
        self.purchase_plan_calls = []

    def build_advice(self, build):
        self.build_advice_calls.append(build)
        if self.advice_error is not None:
            raise self.advice_error
        return dict(self.result)

    def purchase_plan(self, advice, build):
        self.purchase_plan_calls.append((advice, build))
        if self.plan_error is not None:
            raise self.plan_error
        return self.plan


class FakeCombat:
    def __init__(self, *, result=None):
        self.result = {"survival": [], "damage": []} if result is None else result
        self.calls = []

    def build_analysis(self, build, pob, after=None, cfg=None):
        self.calls.append({
            "build": build, "pob": pob, "after": after, "cfg": cfg,
        })
        return dict(self.result)


class FakeDev:
    def __init__(self, *, rows=None, error=None):
        self.rows = [] if rows is None else rows
        self.error = error
        self.measure_calls = []

    def measure(self, build, base, xml_path, workers=4, xml_text=None, mode="dps", *,
                calc_many, equip):
        self.measure_calls.append({
            "build": build,
            "base": base,
            "path": xml_path,
            "workers": workers,
            "xml_text": xml_text,
            "mode": mode,
            "calc_many": calc_many,
            "equip": equip,
        })
        if self.error is not None:
            raise self.error
        return [dict(row) for row in self.rows]


class FakeConfig:
    def __init__(self, cfg=None):
        self.cfg = {} if cfg is None else dict(cfg)
        self.load_calls = 0

    def load(self):
        self.load_calls += 1
        return dict(self.cfg)


class FakeApplog:
    def __init__(self):
        self.exc_calls = []

    def log_exc(self, where, exc):
        self.exc_calls.append((where, exc))


def _service(*, session=None, cache=None, engine=None, advice=None, combat=None, dev=None,
             applog=None, config=None):
    return diagnostics.DiagnosticsService(
        session=FakeSession() if session is None else session,
        cache=HeavyCache() if cache is None else cache,
        engine=FakeEngine() if engine is None else engine,
        advice=FakeAdvice() if advice is None else advice,
        combat=FakeCombat() if combat is None else combat,
        dev=FakeDev() if dev is None else dev,
        parser=object(),
        buildmod=object(),
        applog=FakeApplog() if applog is None else applog,
        config=FakeConfig() if config is None else config,
    )


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (
            {"kind": "support", "label": "Быстрый удар"},
            "заменить поддержку: Быстрый удар",
        ),
        ({"kind": "support"}, "заменить поддержку: "),
        (
            {"kind": "gem", "label": "Урон"},
            "поднять уровень основного камня на +1",
        ),
        ({"kind": "mod", "label": "жизнь"}, "взять мод: жизнь"),
        ({}, "взять мод: "),
    ],
)
def test_move_text_builds_text_for_row_kind(row, expected):
    """move_text по kind даёт текст действия, а пустой label — пустую подпись."""
    result = diagnostics.move_text(row)

    assert result == expected


def test_advice_without_build_returns_error():
    """Без эффективного билда advice отдаёт прежнюю ошибку и не зовёт расчёт."""
    session = FakeSession()
    advice = FakeAdvice()
    service = _service(session=session, advice=advice)

    result = service.advice()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert session.effective_calls == 1
    assert advice.build_advice_calls == []


def test_advice_returns_build_advice_with_ok():
    """advice отдаёт поля build_advice под ok=True из эффективного билда."""
    advice = FakeAdvice(result=ADVICE)
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        advice=advice,
    )

    result = service.advice()

    assert result == {"ok": True, **ADVICE}
    assert advice.build_advice_calls == [BUILD]


def test_analyze_without_build_returns_error():
    """Без эффективного билда analyze не зовёт движок и разбор боя."""
    session = FakeSession()
    engine = FakeEngine()
    combat = FakeCombat()
    service = _service(session=session, engine=engine, combat=combat)

    result = service.analyze()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert engine.get_base_calls == []
    assert combat.calls == []


def test_analyze_uses_effective_calc_and_passes_config():
    """analyze берёт готовый эффективный расчёт и передаёт настройки в combat."""
    calc = {"dps": 100.0, "ehp": 200.0}
    config = FakeConfig({"triggerMin": 0.75, "triggerMax": 2.5})
    combat = FakeCombat(result={"survival": [{"t": "Резисты"}], "damage": []})
    engine = FakeEngine()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, calc)),
        engine=engine,
        combat=combat,
        config=config,
    )

    result = service.analyze()

    assert result == {
        "ok": True,
        "survival": [{"t": "Резисты"}],
        "damage": [],
    }
    assert engine.get_base_calls == []
    assert combat.calls == [{
        "build": BUILD,
        "pob": calc,
        "after": None,
        "cfg": {"triggerMin": 0.75, "triggerMax": 2.5},
    }]
    assert config.load_calls == 1


def test_analyze_loads_base_when_effective_calc_missing():
    """Без готового расчёта analyze считает базу движком по пути билда."""
    base = {"dps": 10.0, "ehp": 20.0}
    engine = FakeEngine(base=base)
    combat = FakeCombat()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        combat=combat,
    )

    result = service.analyze()

    assert result == {"ok": True, "survival": [], "damage": []}
    assert engine.get_base_calls == [BUILD["path"]]
    assert combat.calls[0]["pob"] is base


def test_analyze_returns_pob_error_when_base_fails():
    """Ошибка движка в analyze превращается в прежний ответ PoB."""
    engine = FakeEngine(base_error=RuntimeError("нет PoB"))
    combat = FakeCombat()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        combat=combat,
    )

    result = service.analyze()

    assert result == {"ok": False, "error": "PoB: нет PoB"}
    assert engine.get_base_calls == [BUILD["path"]]
    assert combat.calls == []


def test_moves_without_build_returns_error():
    """Без билда moves отдаёт прежнюю ошибку и не запускает замеры."""
    session = FakeSession()
    dev = FakeDev()
    advice = FakeAdvice()
    service = _service(session=session, dev=dev, advice=advice)

    result = service.moves()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert session.cache_key_calls == [("moves", ())]
    assert dev.measure_calls == []
    assert advice.build_advice_calls == []


def test_moves_returns_pob_error_when_base_fails():
    """Ошибка базы PoB в moves — ответ PoB без вызова замеров."""
    engine = FakeEngine(base_error=RuntimeError("нет PoB"))
    dev = FakeDev()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        dev=dev,
    )

    result = service.moves()

    assert result == {"ok": False, "error": "PoB: нет PoB"}
    assert engine.get_base_calls == [BUILD["path"]]
    assert dev.measure_calls == []


def test_moves_returns_limited_damage_and_defense_with_notes():
    """moves фильтрует и сортирует урон, ограничивает списки и отдаёт защиту плана."""
    rows = [
        {"kind": "support", "label": "A", "dps": 10.0},
        {"kind": "gem", "label": "B", "dps": 40.0},
        {"kind": "mod", "label": "C", "dps": 20.04},
        {"kind": "other", "label": "D", "dps": 100.0},
        {"kind": "support", "label": "E", "dps": 0.5},
        {"kind": "gem", "label": "F", "dps": 15.06},
        {"kind": "mod", "label": "G", "dps": 25.0},
        {"kind": "support", "label": "H", "dps": 5.0},
        {"kind": "gem", "label": "I", "dps": 1.0},
    ]
    plan = [
        {
            "n": i,
            "slot": f"slot{i}",
            "target": f"target{i}",
            "effect": f"effect{i}",
            "why": f"why{i}",
        }
        for i in range(1, 6)
    ]
    calc = {"dps": 1000.0, "ehp": 2000.0}
    engine = FakeEngine(base={"dps": 1.0})
    dev = FakeDev(rows=rows)
    advice = FakeAdvice(plan=plan)
    service = _service(
        session=FakeSession(effective=(BUILD, XML, calc)),
        engine=engine,
        dev=dev,
        advice=advice,
    )

    result = service.moves()

    assert result == {
        "ok": True,
        "damage": [
            {
                "text": "поднять уровень основного камня на +1",
                "dps": 40.0,
                "kind": "gem",
            },
            {"text": "взять мод: G", "dps": 25.0, "kind": "mod"},
            {"text": "взять мод: C", "dps": 20.0, "kind": "mod"},
            {
                "text": "поднять уровень основного камня на +1",
                "dps": 15.1,
                "kind": "gem",
            },
            {"text": "заменить поддержку: A", "dps": 10.0, "kind": "support"},
        ],
        "defense": [
            {
                "text": f"slot{i}: target{i}",
                "effect": f"effect{i}",
                "why": f"why{i}",
            }
            for i in range(1, 5)
        ],
        "notes": [],
    }
    assert engine.get_base_calls == []
    assert dev.measure_calls == [{
        "build": BUILD,
        "base": calc,
        "path": BUILD["path"],
        "workers": 4,
        "xml_text": XML,
        "mode": "dps",
        "calc_many": engine.calc_many,
        "equip": engine.equip,
    }]
    assert advice.build_advice_calls == [BUILD]
    assert advice.purchase_plan_calls == [(ADVICE, BUILD)]


def test_moves_skips_plan_items_without_slot_or_effect():
    """Пункты плана без слота или эффекта не попадают в defense."""
    plan = [
        {"slot": "", "target": "без слота", "effect": "e", "why": "w"},
        {"slot": "пояс", "target": "без эффекта", "why": "w"},
        {"slot": "пояс", "target": "пояс", "effect": "e", "why": "w"},
    ]
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=FakeEngine(base={"dps": 1.0}),
        dev=FakeDev(rows=[]),
        advice=FakeAdvice(plan=plan),
    )

    result = service.moves()

    assert result == {
        "ok": True,
        "damage": [],
        "defense": [{"text": "пояс: пояс", "effect": "e", "why": "w"}],
        "notes": [],
    }


def test_moves_without_improvements_adds_note_and_loads_base():
    """Без улучшений moves добавляет note, а базу берёт движком при отсутствии calc."""
    base = {"dps": 10.0, "ehp": 20.0}
    engine = FakeEngine(base=base)
    dev = FakeDev(rows=[])
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        dev=dev,
        advice=FakeAdvice(plan=[]),
    )

    result = service.moves()

    assert result == {
        "ok": True,
        "damage": [],
        "defense": [],
        "notes": ["улучшений не нашлось — билд ровный"],
    }
    assert engine.get_base_calls == [BUILD["path"]]
    assert dev.measure_calls[0]["base"] is base


def test_moves_logs_measure_error_and_keeps_plan():
    """Ошибка замеров пишется в журнал и в notes, план защиты остаётся."""
    error = RuntimeError("замер упал")
    plan = [
        {"slot": "тело", "target": "доспех", "effect": "+20%", "why": "пусто"},
    ]
    applog = FakeApplog()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=FakeEngine(base={"dps": 1.0}),
        dev=FakeDev(error=error),
        advice=FakeAdvice(plan=plan),
        applog=applog,
    )

    result = service.moves()

    assert result == {
        "ok": True,
        "damage": [],
        "defense": [{"text": "тело: доспех", "effect": "+20%", "why": "пусто"}],
        "notes": ["замеры недоступны: замер упал"],
    }
    assert applog.exc_calls == [("moves/dev", error)]


def test_moves_logs_plan_error_and_keeps_damage():
    """Ошибка плана пишется в журнал, а найденный урон остаётся и не даёт note."""
    error = RuntimeError("план упал")
    rows = [{"kind": "mod", "label": "жизнь", "dps": 2.0}]
    applog = FakeApplog()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=FakeEngine(base={"dps": 1.0}),
        dev=FakeDev(rows=rows),
        advice=FakeAdvice(plan_error=error),
        applog=applog,
    )

    result = service.moves()

    assert result == {
        "ok": True,
        "damage": [{"text": "взять мод: жизнь", "dps": 2.0, "kind": "mod"}],
        "defense": [],
        "notes": [],
    }
    assert applog.exc_calls == [("moves/plan", error)]


def test_moves_notes_when_both_sources_fail():
    """Если упали и замеры, и план, notes содержит оба сообщения по порядку."""
    dev_error = RuntimeError("замер упал")
    plan_error = RuntimeError("план упал")
    applog = FakeApplog()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=FakeEngine(base={"dps": 1.0}),
        dev=FakeDev(error=dev_error),
        advice=FakeAdvice(plan_error=plan_error),
        applog=applog,
    )

    result = service.moves()

    assert result == {
        "ok": True,
        "damage": [],
        "defense": [],
        "notes": [
            "замеры недоступны: замер упал",
            "улучшений не нашлось — билд ровный",
        ],
    }
    assert applog.exc_calls == [
        ("moves/dev", dev_error),
        ("moves/plan", plan_error),
    ]


def test_moves_caches_result_by_key():
    """Повторный moves с тем же ключом берёт результат из HeavyCache без замеров."""
    rows = [{"kind": "mod", "label": "жизнь", "dps": 2.0}]
    dev = FakeDev(rows=rows)
    session = FakeSession(effective=(BUILD, XML, None))
    service = _service(
        session=session,
        engine=FakeEngine(base={"dps": 1.0}),
        dev=dev,
        advice=FakeAdvice(plan=[]),
    )

    first = service.moves()
    second = service.moves()

    assert second == first
    assert first["damage"] == [
        {"text": "взять мод: жизнь", "dps": 2.0, "kind": "mod"},
    ]
    assert len(dev.measure_calls) == 1
    assert session.effective_calls == 1
    assert session.cache_key_calls == [("moves", ()), ("moves", ())]
