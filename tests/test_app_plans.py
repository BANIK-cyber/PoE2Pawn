"""Сценарные unit-тесты PlanService без FastAPI, PoB и сети.

Сервис получает фейковые сессию, курс/лигу, движок, расчётные модули, Trade и
журнал; кэш — настоящий HeavyCache. Реальный PoB, Lua и сеть не используются.
"""
from corepy.app import plans
from corepy.app.cache import HeavyCache

BUILD = {"path": "/builds/current.xml", "mainSocketGroup": "2"}
XML = "<PathOfBuilding/>"
ADVICE = {"fire": 75, "cold": 75, "light": 75, "problems": [], "rows": []}
PLAN = [
    {
        "n": 1,
        "slot": "тело",
        "target": "доспех с жизнью",
        "why": "слот пустой",
        "effect": "+20–25% пула",
        "weight": 25,
        "cat": "armour.chest",
        "stats": [],
    },
]
BASE_CALC = {"dps": 90000.0, "dot": 10000.0, "ehp": 4000.0}
STEP_CALCS = [
    {"dps": 95000.0, "dot": 30000.0, "ehp": 5000.0},
    {"dps": 110000.0, "dot": 40000.0, "ehp": 6000.0},
    {"dps": 135000.0, "dot": 40000.0, "ehp": 7000.0},
]
SUPPORT_ROWS = [
    {"pos": 9, "old": "OldLow", "new": "Low", "dps": 0.2},
    {"pos": 0, "old": "OldA", "new": "A", "dps": 50.0},
    {"pos": 1, "old": "OldB", "new": "B", "dps": 40.0},
    {"pos": 2, "old": "OldC", "new": "C", "dps": 30.0},
]
GEMS = {"A": {"gemId": "a"}, "B": {"gemId": "b"}, "C": {"gemId": "c"}}
EXTRA_ROWS = [
    {"kind": "mod", "label": "мод A", "dps": 9.04},
    {"kind": "gem", "label": "", "dps": 5.06},
    {"kind": "support", "label": "s", "dps": 100.0},
    {"kind": "mod", "label": "мод B", "dps": 7.01},
    {"kind": "mod", "label": "слабый", "dps": 0.2},
]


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


class FakeRates:
    def __init__(self, *, league="Test League", error=None):
        self.league_name = league
        self.error = error
        self.league_calls = []

    def league(self, cfg=None):
        self.league_calls.append(cfg)
        if self.error is not None:
            raise self.error
        return self.league_name


class FakeEngine:
    def __init__(self, *, base=None, base_error=None, calc_results=None):
        self.base = base
        self.base_error = base_error
        self.calc_results = [] if calc_results is None else list(calc_results)
        self.get_base_calls = []
        self.calc_calls = []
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

    def calc_xml(self, xml_text, want_groups=True):
        self.calc_calls.append({"xml": xml_text, "want_groups": want_groups})
        return dict(self.calc_results.pop(0))


class FakeAdvice:
    def __init__(self, *, advice=None, advice_error=None, plan=None, plan_error=None):
        self.advice = ADVICE if advice is None else advice
        self.advice_error = advice_error
        self.plan = [] if plan is None else plan
        self.plan_error = plan_error
        self.build_advice_calls = []
        self.purchase_plan_calls = []

    def build_advice(self, build):
        self.build_advice_calls.append(build)
        if self.advice_error is not None:
            raise self.advice_error
        return dict(self.advice)

    def purchase_plan(self, advice, build):
        self.purchase_plan_calls.append((advice, build))
        if self.plan_error is not None:
            raise self.plan_error
        return self.plan


class FakeTrade:
    def __init__(self, *, error=None):
        self.error = error
        self.attach_calls = []

    def attach_plan_links(self, plan, league):
        self.attach_calls.append({"plan": plan, "league": league})
        if self.error is not None:
            raise self.error
        for item in plan:
            item["trade_url"] = f"https://trade/{league}"
            item["trade_note"] = None
        return plan


class FakeDev:
    def __init__(self, *, supports=None, supports_error=None, gems=None,
                 measure_rows=None, measure_error=None):
        self.supports = [] if supports is None else supports
        self.supports_error = supports_error
        self.gems = {} if gems is None else gems
        self.measure_rows = [] if measure_rows is None else measure_rows
        self.measure_error = measure_error
        self.measure_supports_calls = []
        self.load_gems_calls = 0
        self.swap_calls = []
        self.measure_calls = []

    def measure_supports(self, build, base, xml_text, workers=4, *, calc_many):
        self.measure_supports_calls.append({
            "build": build,
            "base": base,
            "xml_text": xml_text,
            "workers": workers,
            "calc_many": calc_many,
        })
        if self.supports_error is not None:
            raise self.supports_error
        return [dict(row) for row in self.supports]

    def load_gems(self):
        self.load_gems_calls += 1
        return self.gems

    def _swap_support(self, xml_text, group, xml_index, cand, info):
        self.swap_calls.append({
            "xml_text": xml_text,
            "group": group,
            "xml_index": xml_index,
            "cand": cand,
            "info": info,
        })
        return f"{xml_text}|swap|{cand}"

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
        if self.measure_error is not None:
            raise self.measure_error
        return [dict(row) for row in self.measure_rows]


class FakeApplog:
    def __init__(self):
        self.exc_calls = []

    def log_exc(self, where, exc):
        self.exc_calls.append((where, exc))


def _service(*, session=None, cache=None, rates=None, engine=None, advice=None,
             trade=None, dev=None, applog=None):
    return plans.PlanService(
        session=FakeSession() if session is None else session,
        cache=HeavyCache() if cache is None else cache,
        rates=FakeRates() if rates is None else rates,
        engine=FakeEngine() if engine is None else engine,
        advice=FakeAdvice() if advice is None else advice,
        trade=FakeTrade() if trade is None else trade,
        dev=FakeDev() if dev is None else dev,
        applog=FakeApplog() if applog is None else applog,
    )


def test_plan_without_build_returns_error():
    """Без билда plan отдаёт прежнюю ошибку и не строит ссылки."""
    session = FakeSession()
    advice = FakeAdvice()
    rates = FakeRates()
    trade = FakeTrade()
    service = _service(session=session, advice=advice, rates=rates, trade=trade)

    result = service.plan()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert advice.build_advice_calls == []
    assert rates.league_calls == []
    assert trade.attach_calls == []


def test_plan_attaches_links_with_league_from_rates():
    """plan строит план, берёт лигу у RatesService и прикрепляет ссылки Trade."""
    plan_items = [dict(item) for item in PLAN]
    advice = FakeAdvice(plan=plan_items)
    rates = FakeRates(league="Test League")
    trade = FakeTrade()
    session = FakeSession(effective=(BUILD, XML, None))
    service = _service(
        session=session, rates=rates, advice=advice, trade=trade,
    )

    result = service.plan()

    expected_plan = [
        dict(item, trade_url="https://trade/Test League", trade_note=None)
        for item in PLAN
    ]
    assert result == {"ok": True, "plan": expected_plan}
    assert session.effective_calls == 1
    assert advice.build_advice_calls == [BUILD]
    assert advice.purchase_plan_calls == [(ADVICE, BUILD)]
    assert rates.league_calls == [None]
    assert trade.attach_calls == [
        {"plan": expected_plan, "league": "Test League"},
    ]


def test_plan_logs_link_error_and_returns_plan():
    """Ошибка attach_plan_links логируется, а план возвращается целым."""
    error = RuntimeError("ссылка упала")
    plan_items = [dict(item) for item in PLAN]
    rates = FakeRates(league="Test League")
    trade = FakeTrade(error=error)
    applog = FakeApplog()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        rates=rates,
        advice=FakeAdvice(plan=plan_items),
        trade=trade,
        applog=applog,
    )

    result = service.plan()

    assert result == {"ok": True, "plan": PLAN}
    assert rates.league_calls == [None]
    assert trade.attach_calls == [
        {"plan": PLAN, "league": "Test League"},
    ]
    assert applog.exc_calls == [("plan/links", error)]


def test_plan_logs_league_error_and_returns_plan_without_links():
    """Ошибка получения лиги тоже логируется и не ломает план."""
    error = RuntimeError("лига упала")
    plan_items = [dict(item) for item in PLAN]
    trade = FakeTrade()
    applog = FakeApplog()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        rates=FakeRates(error=error),
        advice=FakeAdvice(plan=plan_items),
        trade=trade,
        applog=applog,
    )

    result = service.plan()

    assert result == {"ok": True, "plan": PLAN}
    assert trade.attach_calls == []
    assert applog.exc_calls == [("plan/links", error)]


def test_steps_without_build_returns_error():
    """Без билда steps отдаёт прежнюю ошибку и не запускает замеры."""
    session = FakeSession()
    dev = FakeDev()
    service = _service(session=session, dev=dev)

    result = service.steps()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert session.cache_key_calls == [("steps", ())]
    assert dev.measure_supports_calls == []


def test_steps_pob_error_when_base_fails():
    """Ошибка базы PoB в steps — ответ PoB без замеров."""
    engine = FakeEngine(base_error=RuntimeError("нет PoB"))
    dev = FakeDev()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        dev=dev,
    )

    result = service.steps()

    assert result == {"ok": False, "error": "PoB: нет PoB"}
    assert engine.get_base_calls == [BUILD["path"]]
    assert dev.measure_supports_calls == []


def test_steps_builds_three_supports_and_three_extras_with_cache():
    """steps делает три шага поддержек, три extras по move_text и кэширует ответ."""
    supports = [dict(row) for row in SUPPORT_ROWS]
    extra_rows = [dict(row) for row in EXTRA_ROWS]
    engine = FakeEngine(base=BASE_CALC, calc_results=STEP_CALCS)
    dev = FakeDev(supports=supports, gems=GEMS, measure_rows=extra_rows)
    session = FakeSession(effective=(BUILD, XML, None))
    service = _service(
        session=session, engine=engine, dev=dev, advice=FakeAdvice(),
    )

    first = service.steps()
    second = service.steps()

    assert second == first
    assert first == {
        "ok": True,
        "base": {"dps": 100000, "ehp": 4000},
        "steps": [
            {
                "n": 1,
                "text": "заменить поддержку OldA → A",
                "stepPct": 25.0,
                "totalPct": 25.0,
                "ehpPct": 25.0,
                "dps": 125000.0,
            },
            {
                "n": 2,
                "text": "заменить поддержку OldB → B",
                "stepPct": 25.0,
                "totalPct": 50.0,
                "ehpPct": 50.0,
                "dps": 150000.0,
            },
            {
                "n": 3,
                "text": "заменить поддержку OldC → C",
                "stepPct": 25.0,
                "totalPct": 75.0,
                "ehpPct": 75.0,
                "dps": 175000.0,
            },
        ],
        "extras": [
            {"text": "взять мод: мод A", "dps": 9.0},
            {"text": "взять мод: мод B", "dps": 7.0},
            {"text": "поднять уровень основного камня на +1", "dps": 5.1},
        ],
    }
    assert session.effective_calls == 1
    assert session.cache_key_calls == [("steps", ()), ("steps", ())]
    assert engine.get_base_calls == [BUILD["path"]]
    assert len(dev.measure_supports_calls) == 3
    assert len(dev.swap_calls) == 3
    assert dev.load_gems_calls == 3
    assert len(engine.calc_calls) == 3
    assert len(dev.measure_calls) == 1
    assert dev.measure_supports_calls[0] == {
        "build": BUILD,
        "base": BASE_CALC,
        "xml_text": XML,
        "workers": 4,
        "calc_many": engine.calc_many,
    }
    assert dev.measure_supports_calls[1]["base"] == STEP_CALCS[0]
    assert dev.measure_supports_calls[1]["xml_text"] == f"{XML}|swap|A"
    assert dev.measure_supports_calls[2]["base"] == STEP_CALCS[1]
    assert dev.measure_supports_calls[2]["xml_text"] == f"{XML}|swap|A|swap|B"
    assert dev.swap_calls == [
        {
            "xml_text": XML,
            "group": 2,
            "xml_index": 0,
            "cand": "A",
            "info": GEMS["A"],
        },
        {
            "xml_text": f"{XML}|swap|A",
            "group": 2,
            "xml_index": 1,
            "cand": "B",
            "info": GEMS["B"],
        },
        {
            "xml_text": f"{XML}|swap|A|swap|B",
            "group": 2,
            "xml_index": 2,
            "cand": "C",
            "info": GEMS["C"],
        },
    ]
    assert [call["xml"] for call in engine.calc_calls] == [
        f"{XML}|swap|A",
        f"{XML}|swap|A|swap|B",
        f"{XML}|swap|A|swap|B|swap|C",
    ]
    assert dev.measure_calls == [{
        "build": BUILD,
        "base": STEP_CALCS[2],
        "path": BUILD["path"],
        "workers": 4,
        "xml_text": f"{XML}|swap|A|swap|B|swap|C",
        "mode": "dps",
        "calc_many": engine.calc_many,
        "equip": engine.equip,
    }]


def test_steps_caps_supports_at_three():
    """Четвёртый кандидат поддержки не становится шагом: шагов не больше трёх."""
    supports = [
        {"pos": i, "old": f"Old{i}", "new": f"N{i}", "dps": 50.0 - i}
        for i in range(4)
    ]
    engine = FakeEngine(
        base={"dps": 100.0, "dot": 0.0, "ehp": 1000.0},
        calc_results=[
            {"dps": 125.0, "dot": 0.0, "ehp": 1250.0},
            {"dps": 150.0, "dot": 0.0, "ehp": 1500.0},
            {"dps": 175.0, "dot": 0.0, "ehp": 1750.0},
        ],
    )
    dev = FakeDev(
        supports=supports,
        gems={f"N{i}": {"gemId": f"n{i}"} for i in range(4)},
    )
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        dev=dev,
    )

    result = service.steps()

    assert [step["text"] for step in result["steps"]] == [
        "заменить поддержку Old0 → N0",
        "заменить поддержку Old1 → N1",
        "заменить поддержку Old2 → N2",
    ]
    assert len(dev.measure_supports_calls) == 3
    assert len(engine.calc_calls) == 3
    assert len(dev.swap_calls) == 3


def test_steps_logs_measure_supports_error_and_keeps_extras():
    """Ошибка замера поддержек логируется, шаги обрываются, extras считаются."""
    error = RuntimeError("замер поддержек упал")
    applog = FakeApplog()
    engine = FakeEngine(base={"dps": 100.0, "dot": 0.0, "ehp": 1000.0})
    dev = FakeDev(
        supports_error=error,
        measure_rows=[{"kind": "mod", "label": "жизнь", "dps": 2.04}],
    )
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        dev=dev,
        applog=applog,
    )

    result = service.steps()

    assert result == {
        "ok": True,
        "base": {"dps": 100, "ehp": 1000},
        "steps": [],
        "extras": [{"text": "взять мод: жизнь", "dps": 2.0}],
    }
    assert len(dev.measure_supports_calls) == 1
    assert dev.swap_calls == []
    assert engine.calc_calls == []
    assert dev.measure_calls[0]["base"] == {
        "dps": 100.0,
        "dot": 0.0,
        "ehp": 1000.0,
    }
    assert applog.exc_calls == [("steps/measure", error)]


def test_steps_logs_extras_error_and_returns_steps():
    """Ошибка замеров extras логируется, а уже посчитанные шаги остаются."""
    error = RuntimeError("замеры extras упали")
    applog = FakeApplog()
    engine = FakeEngine(
        base={"dps": 100.0, "dot": 0.0, "ehp": 1000.0},
        calc_results=[{"dps": 125.0, "dot": 0.0, "ehp": 1250.0}],
    )
    dev = FakeDev(
        supports=[{"pos": 0, "old": "OldA", "new": "A", "dps": 50.0}],
        gems={"A": {"gemId": "a"}},
        measure_error=error,
    )
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        dev=dev,
        applog=applog,
    )

    result = service.steps()

    assert result == {
        "ok": True,
        "base": {"dps": 100, "ehp": 1000},
        "steps": [{
            "n": 1,
            "text": "заменить поддержку OldA → A",
            "stepPct": 25.0,
            "totalPct": 25.0,
            "ehpPct": 25.0,
            "dps": 125.0,
        }],
        "extras": [],
    }
    assert dev.measure_calls[0]["xml_text"] == f"{XML}|swap|A"
    assert dev.measure_calls[0]["base"] == {
        "dps": 125.0,
        "dot": 0.0,
        "ehp": 1250.0,
    }
    assert applog.exc_calls == [("steps/extras", error)]


def test_steps_without_support_improvements_returns_empty_steps():
    """Пустые замеры поддержек дают пустые steps, но extras всё равно меряются."""
    engine = FakeEngine(base={"dps": 100.0, "dot": 0.0, "ehp": 1000.0})
    dev = FakeDev(supports=[])
    applog = FakeApplog()
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        dev=dev,
        applog=applog,
    )

    result = service.steps()

    assert result == {
        "ok": True,
        "base": {"dps": 100, "ehp": 1000},
        "steps": [],
        "extras": [],
    }
    assert len(dev.measure_supports_calls) == 1
    assert dev.load_gems_calls == 0
    assert engine.calc_calls == []
    assert dev.measure_calls[0]["xml_text"] == XML
    assert dev.measure_calls[0]["base"] == {
        "dps": 100.0,
        "dot": 0.0,
        "ehp": 1000.0,
    }
    assert applog.exc_calls == []


def test_steps_stops_when_only_used_support_remains():
    """Повторно предложенная та же поддержка не даёт дубль шага."""
    engine = FakeEngine(
        base={"dps": 100.0, "dot": 0.0, "ehp": 1000.0},
        calc_results=[{"dps": 125.0, "dot": 0.0, "ehp": 1250.0}],
    )
    dev = FakeDev(
        supports=[{"pos": 0, "old": "OldA", "new": "A", "dps": 50.0}],
        gems={"A": {"gemId": "a"}},
    )
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        dev=dev,
    )

    result = service.steps()

    assert len(result["steps"]) == 1
    assert result["steps"][0]["text"] == "заменить поддержку OldA → A"
    assert len(dev.measure_supports_calls) == 2
    assert len(engine.calc_calls) == 1
    assert dev.measure_calls[0]["xml_text"] == f"{XML}|swap|A"
    assert dev.measure_calls[0]["base"] == {
        "dps": 125.0,
        "dot": 0.0,
        "ehp": 1250.0,
    }


def test_steps_limits_extras_to_three_sorted():
    """extras сортируются по убыванию dps и ограничены тремя пунктами."""
    engine = FakeEngine(base={"dps": 100.0, "dot": 0.0, "ehp": 1000.0})
    dev = FakeDev(
        supports=[],
        measure_rows=[
            {"kind": "mod", "label": "A", "dps": 4.0},
            {"kind": "gem", "label": "B", "dps": 6.0},
            {"kind": "mod", "label": "C", "dps": 5.0},
            {"kind": "mod", "label": "D", "dps": 2.0},
            {"kind": "support", "label": "E", "dps": 100.0},
        ],
    )
    service = _service(
        session=FakeSession(effective=(BUILD, XML, None)),
        engine=engine,
        dev=dev,
    )

    result = service.steps()

    assert result["extras"] == [
        {"text": "поднять уровень основного камня на +1", "dps": 6.0},
        {"text": "взять мод: C", "dps": 5.0},
        {"text": "взять мод: A", "dps": 4.0},
    ]


def test_steps_zero_base_uses_zero_percent_and_empty_gem_info():
    """При нулевой базе проценты шага — нули, а отсутствие камня даёт пустой info."""
    build = {"path": "/builds/zero.xml"}
    engine = FakeEngine(
        base={"dps": 0.0, "dot": 0.0, "ehp": 0.0},
        calc_results=[{"dps": 10.0, "dot": 0.0, "ehp": 5.0}],
    )
    dev = FakeDev(
        supports=[{"pos": 0, "old": "OldA", "new": "A", "dps": 50.0}],
        gems={},
    )
    service = _service(
        session=FakeSession(effective=(build, XML, None)),
        engine=engine,
        dev=dev,
    )

    result = service.steps()

    assert result == {
        "ok": True,
        "base": {"dps": 0, "ehp": 0},
        "steps": [{
            "n": 1,
            "text": "заменить поддержку OldA → A",
            "stepPct": 0.0,
            "totalPct": 0,
            "ehpPct": 0,
            "dps": 10.0,
        }],
        "extras": [],
    }
    assert dev.swap_calls == [{
        "xml_text": XML,
        "group": 0,
        "xml_index": 0,
        "cand": "A",
        "info": {},
    }]
