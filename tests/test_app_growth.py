"""Сценарные unit-тесты GrowthService без FastAPI, PoB и сети.

Сервис получает фейковые сессию, курс/лигу, движок, расчётные модули,
Trade, журнал и настройки; кэш — настоящий HeavyCache. Реальный PoB, Lua и
сеть не используются.
"""
from corepy.app import growth
from corepy.app.cache import HeavyCache

BUILD = {"path": "/builds/current.xml", "mainSocketGroup": "2"}
XML = "<PathOfBuilding/>"
CALC = {"dps": 1000.0, "dot": 0.0, "ehp": 500.0}
ROWS = [
    {"kind": "support", "label": "A → B", "dps": 30.0},
    {"kind": "mod", "label": "жизнь", "dps": 12.0},
]
TREE_NODES = [{"name": "Узел", "dps": 10.0, "ehp": 0.0}]
ADVICE = {
    "life": 1400, "es": 1200, "ehp": 5000.0,
    "fire": 75, "cold": 75, "light": 75, "chaos": 40,
    "problems": [],
}
REPORT = {
    "score": 80, "color": "green", "penalties": [], "problems": [],
    "actions": [], "summary": "билд в порядке", "notes": [],
    "stats": {
        "life": 1400, "es": 1200, "ehp": 5000.0,
        "fire": 75, "cold": 75, "light": 75, "chaos": 40,
    },
}
ADVISOR_RESULT = {
    "advice": [{"place": 1, "slot": "кольцо 1", "mod": "общая", "dps_gain": 30.0}],
    "mode": "value",
    "summary": {"value": {"available": True}},
    "fits": 1,
    "too_expensive": 0,
    "no_price": 0,
    "unknown": 0,
    "rate": 100.0,
    "note": None,
}
MIN_CANDIDATE = {
    "slot": "кольцо 1",
    "label": "",
    "dps": 12.346,
    "ehp": 1.239,
}
MIN_ITEM = {
    "slot": "кольцо 1",
    "mod": "",
    "label": "",
    "dps": 12.35,
    "ehp": 1.24,
    "dps_gain": None,
    "ehp_gain": None,
    "price": None,
    "currency": None,
    "price_available": False,
    "price_value": None,
    "price_divine": None,
    "dps_per_divine": None,
    "per_currency": None,
    "best": False,
    "note": None,
    "price_source": None,
    "trade_url": None,
}
TIE_CANDIDATE = {
    "slot": "кольцо 1",
    "label": "кольцо 1 · общая",
    "dps": 30.0,
    "ehp": 0.0,
    "dps_gain": 30.0,
    "ehp_gain": 0.0,
    "price": {
        "text": "1 divine", "median": 1.0, "currency": "divine",
        "url": "https://example/b",
    },
    "currency": "divine",
    "price_available": True,
    "price_value": 1.0,
    "price_divine": 1.0,
    "dps_per_divine": 40.0,
    "per_currency": 30.0,
    "best": False,
    "note": "торг",
    "price_source": "trade",
    "trade_url": "https://example/b",
}
TIE_ITEM = {
    "slot": "кольцо 1",
    "mod": "общая",
    "label": "кольцо 1 · общая",
    "dps": 30.0,
    "ehp": 0.0,
    "dps_gain": 30.0,
    "ehp_gain": 0.0,
    "price": "1 divine",
    "currency": "divine",
    "price_available": True,
    "price_value": 1.0,
    "price_divine": 1.0,
    "dps_per_divine": 40.0,
    "per_currency": 30.0,
    "best": False,
    "note": "торг",
    "price_source": "trade",
    "trade_url": "https://example/b",
}
MAX_CANDIDATE = {
    "slot": "кольцо 1",
    "label": "кольцо 1 · +40% к урону молнии",
    "dps": 40.0,
    "ehp": 2.5,
    "dps_gain": 40.0,
    "ehp_gain": 2.5,
    "price": {
        "text": "2 divine", "median": 2.0, "currency": "divine",
        "url": "https://example/a",
    },
    "currency": "divine",
    "price_available": True,
    "price_value": 2.0,
    "price_divine": 2.0,
    "dps_per_divine": 40.0,
    "per_currency": 20.0,
    "best": True,
    "note": None,
    "price_source": "trade",
    "trade_url": "https://example/a",
}
MAX_ITEM = {
    "slot": "кольцо 1",
    "mod": "+40% к урону молнии",
    "label": "кольцо 1 · +40% к урону молнии",
    "dps": 40.0,
    "ehp": 2.5,
    "dps_gain": 40.0,
    "ehp_gain": 2.5,
    "price": "2 divine",
    "currency": "divine",
    "price_available": True,
    "price_value": 2.0,
    "price_divine": 2.0,
    "dps_per_divine": 40.0,
    "per_currency": 20.0,
    "best": True,
    "note": None,
    "price_source": "trade",
    "trade_url": "https://example/a",
}
PRICE = {"text": "1 divine", "amount": "1", "currency": "divine", "count": 1}
PRICE_ROW = {
    "key": "ring-life",
    "cat": "accessory.ring",
    "stats": [{"text": "# to maximum Life", "min": 50}],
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


class FakeRates:
    def __init__(self, *, rate=100.0, league="Test League"):
        self.rate = rate
        self.league_name = league
        self.rate_and_league_calls = 0
        self.league_calls = 0

    def rate_and_league(self):
        self.rate_and_league_calls += 1
        return self.rate, self.league_name

    def league(self):
        self.league_calls += 1
        return self.league_name


class FakeEngine:
    def __init__(self, *, base=None, base_error=None, tree=None, tree_error=None):
        self.base = CALC if base is None else base
        self.base_error = base_error
        self.tree = [] if tree is None else tree
        self.tree_error = tree_error
        self.get_base_calls = []
        self.calc_tree_calls = []
        self.calc_many_calls = []
        self.equip_calls = []

    def get_base(self, path, *_args, **_kwargs):
        self.get_base_calls.append(path)
        if self.base_error is not None:
            raise self.base_error
        return self.base

    def calc_tree(self, xml_text, depth=3, limit=50):
        self.calc_tree_calls.append({
            "xml": xml_text, "depth": depth, "limit": limit,
        })
        if self.tree_error is not None:
            raise self.tree_error
        return self.tree

    def calc_many(self, *args, **kwargs):
        self.calc_many_calls.append((args, kwargs))
        return []

    def equip(self, *args, **kwargs):
        self.equip_calls.append((args, kwargs))
        return ""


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


class FakeEconomy:
    def __init__(self, *, candidates=None, advisor_result=None):
        self.candidates = [] if candidates is None else candidates
        self.advisor_result = {} if advisor_result is None else advisor_result
        self.build_candidates_calls = []
        self.price_candidates_calls = []
        self.advisor_calls = []

    def build_candidates(self, rows, slots=None):
        self.build_candidates_calls.append({"rows": rows, "slots": slots})
        return [dict(candidate) for candidate in self.candidates]

    def price_candidates(self, candidates, *, trade, rate, league):
        self.price_candidates_calls.append({
            "candidates": candidates,
            "trade": trade,
            "rate": rate,
            "league": league,
        })
        return candidates

    def advisor(self, candidates, *, budget=None, currency="divine", mode="value", rate):
        self.advisor_calls.append({
            "candidates": candidates,
            "budget": budget,
            "currency": currency,
            "mode": mode,
            "rate": rate,
        })
        return dict(self.advisor_result)


class FakeDoctor:
    def __init__(self, *, report=None):
        self.report = REPORT if report is None else report
        self.build_report_calls = []

    def build_report(self, advice, *, dev_rows=None, tree_nodes=None,
                     advisor_data=None, calc=None):
        self.build_report_calls.append({
            "advice": advice,
            "dev_rows": dev_rows,
            "tree_nodes": tree_nodes,
            "advisor_data": advisor_data,
            "calc": calc,
        })
        return dict(self.report)


class FakeAdvice:
    def __init__(self, *, advice=None):
        self.advice = ADVICE if advice is None else advice
        self.build_advice_calls = []

    def build_advice(self, build):
        self.build_advice_calls.append(build)
        return dict(self.advice)


class FakeTrade:
    def __init__(self, *, cache=None, query='{"q":1}', price=None, error=None):
        self.cache = {} if cache is None else cache
        self.query = query
        self.price = PRICE if price is None else price
        self.error = error
        self.load_prices_calls = 0
        self.save_prices_calls = 0
        self.build_query_calls = []
        self.price_calls = []

    def load_prices(self):
        self.load_prices_calls += 1
        return self.cache

    def save_prices(self):
        self.save_prices_calls += 1

    def build_query(self, row):
        self.build_query_calls.append(row)
        return self.query

    def price_for_query(self, query, league=None):
        self.price_calls.append((query, league))
        if self.error is not None:
            raise self.error
        return dict(self.price)


class FakeApplog:
    def __init__(self):
        self.exc_calls = []

    def log_exc(self, where, exc):
        self.exc_calls.append((where, exc))


class FakeConfig:
    def load(self):
        return {}


def _service(*, session=None, cache=None, rates=None, engine=None, dev=None,
             economy=None, doctor=None, advice=None, trade=None, applog=None):
    return growth.GrowthService(
        session=FakeSession() if session is None else session,
        cache=HeavyCache() if cache is None else cache,
        rates=FakeRates() if rates is None else rates,
        engine=FakeEngine() if engine is None else engine,
        dev=FakeDev() if dev is None else dev,
        economy=FakeEconomy() if economy is None else economy,
        doctor=FakeDoctor() if doctor is None else doctor,
        advice=FakeAdvice() if advice is None else advice,
        trade=FakeTrade() if trade is None else trade,
        applog=FakeApplog() if applog is None else applog,
        config=FakeConfig(),
    )


# ---------- dev ----------

def test_dev_without_build_returns_error():
    session = FakeSession()
    dev = FakeDev()
    engine = FakeEngine()
    service = _service(session=session, dev=dev, engine=engine)

    result = service.dev()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert session.effective_calls == 1
    assert dev.measure_calls == []
    assert engine.get_base_calls == []


def test_dev_uses_engine_base_and_caches_success():
    session = FakeSession(effective=(BUILD, XML, None))
    engine = FakeEngine(base=CALC)
    dev = FakeDev(rows=ROWS)
    service = _service(session=session, engine=engine, dev=dev)

    first = service.dev()
    second = service.dev()

    assert first == {"ok": True, "rows": ROWS}
    assert second == first
    assert session.effective_calls == 1
    assert session.cache_key_calls == [("dev", ()), ("dev", ())]
    assert engine.get_base_calls == [BUILD["path"]]
    assert dev.measure_calls == [{
        "build": BUILD,
        "base": CALC,
        "path": BUILD["path"],
        "workers": 4,
        "xml_text": XML,
        "mode": "dps",
        "calc_many": engine.calc_many,
        "equip": engine.equip,
    }]


def test_dev_uses_calc_without_get_base():
    session = FakeSession(effective=(BUILD, XML, CALC))
    engine = FakeEngine()
    dev = FakeDev(rows=[])
    service = _service(session=session, engine=engine, dev=dev)

    result = service.dev()

    assert result == {"ok": True, "rows": []}
    assert engine.get_base_calls == []
    assert dev.measure_calls[0]["base"] is CALC


def test_dev_base_error_is_pob_error():
    error = RuntimeError("нет PoB")
    session = FakeSession(effective=(BUILD, XML, None))
    engine = FakeEngine(base_error=error)
    dev = FakeDev(rows=ROWS)
    service = _service(session=session, engine=engine, dev=dev)

    result = service.dev()

    assert result == {"ok": False, "error": "PoB: нет PoB"}
    assert engine.get_base_calls == [BUILD["path"]]
    assert dev.measure_calls == []


def test_dev_measure_error_is_pob_error_and_not_cached():
    error = RuntimeError("pob упал")
    session = FakeSession(effective=(BUILD, XML, CALC))
    dev = FakeDev(error=error)
    service = _service(session=session, dev=dev)

    first = service.dev()
    second = service.dev()

    assert first == {"ok": False, "error": "PoB: pob упал"}
    assert second == first
    assert len(dev.measure_calls) == 2
    assert session.effective_calls == 2


# ---------- tree ----------

def test_tree_without_build_returns_error():
    session = FakeSession()
    engine = FakeEngine(tree=TREE_NODES)
    service = _service(session=session, engine=engine)

    result = service.tree()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert engine.calc_tree_calls == []


def test_tree_returns_nodes_with_depth_limit_and_caches_success():
    session = FakeSession(effective=(BUILD, XML, CALC))
    engine = FakeEngine(tree=TREE_NODES)
    service = _service(session=session, engine=engine)

    first = service.tree()
    second = service.tree()

    assert first == {"ok": True, "nodes": TREE_NODES}
    assert second == first
    assert session.effective_calls == 1
    assert session.cache_key_calls == [("tree", ()), ("tree", ())]
    assert engine.calc_tree_calls == [{
        "xml": XML, "depth": 3, "limit": 50,
    }]


def test_tree_pob_error_is_ok_false():
    session = FakeSession(effective=(BUILD, XML, CALC))
    engine = FakeEngine(tree_error=RuntimeError("дерево не посчиталось"))
    service = _service(session=session, engine=engine)

    result = service.tree()

    assert result == {"ok": False, "error": "PoB: дерево не посчиталось"}


# ---------- economy ----------

def test_economy_without_build_returns_error():
    session = FakeSession()
    economy = FakeEconomy(candidates=[TIE_CANDIDATE])
    service = _service(session=session, economy=economy)

    result = service.economy()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert economy.build_candidates_calls == []
    assert economy.price_candidates_calls == []


def test_economy_without_candidates_returns_note_and_does_not_price():
    session = FakeSession(effective=(BUILD, XML, None))
    engine = FakeEngine(base=CALC)
    dev = FakeDev(rows=[])
    economy = FakeEconomy(candidates=[])
    rates = FakeRates()
    service = _service(
        session=session, engine=engine, dev=dev, economy=economy, rates=rates,
    )

    result = service.economy()

    assert result == {
        "ok": True, "items": [], "note": "нет модов на шмот для оценки",
    }
    assert engine.get_base_calls == [BUILD["path"]]
    assert economy.build_candidates_calls == [{
        "rows": dev.rows, "slots": BUILD.get("slots"),
    }]
    assert economy.price_candidates_calls == []
    assert rates.rate_and_league_calls == 0


def test_economy_measure_error_is_logged_and_returns_pob_error():
    error = RuntimeError("замер упал")
    session = FakeSession(effective=(BUILD, XML, CALC))
    dev = FakeDev(error=error)
    applog = FakeApplog()
    economy = FakeEconomy(candidates=[TIE_CANDIDATE])
    service = _service(
        session=session, dev=dev, economy=economy, applog=applog,
    )

    result = service.economy()

    assert result == {"ok": False, "error": "PoB: замер упал"}
    assert applog.exc_calls == [("economy/dev", error)]
    assert economy.build_candidates_calls == []


def test_economy_base_error_is_logged_and_returns_pob_error():
    error = RuntimeError("нет PoB")
    session = FakeSession(effective=(BUILD, XML, None))
    engine = FakeEngine(base_error=error)
    dev = FakeDev(rows=ROWS)
    applog = FakeApplog()
    service = _service(
        session=session, engine=engine, dev=dev, applog=applog,
    )

    result = service.economy()

    assert result == {"ok": False, "error": "PoB: нет PoB"}
    assert applog.exc_calls == [("economy/dev", error)]
    assert dev.measure_calls == []


def test_economy_maps_fields_sorts_and_caches_success():
    session = FakeSession(effective=(BUILD, XML, CALC))
    engine = FakeEngine()
    dev = FakeDev(rows=ROWS)
    candidates = [TIE_CANDIDATE, MIN_CANDIDATE, MAX_CANDIDATE]
    economy = FakeEconomy(candidates=candidates)
    rates = FakeRates(rate=100.0, league="Test League")
    trade = FakeTrade()
    service = _service(
        session=session,
        engine=engine,
        dev=dev,
        economy=economy,
        rates=rates,
        trade=trade,
    )

    first = service.economy()
    second = service.economy()

    expected_items = [MAX_ITEM, TIE_ITEM, MIN_ITEM]
    assert first == {
        "ok": True, "items": expected_items, "divineRate": 100.0,
    }
    assert second == first
    assert session.effective_calls == 1
    assert session.cache_key_calls == [("economy", ()), ("economy", ())]
    assert engine.get_base_calls == []
    assert rates.rate_and_league_calls == 1
    assert economy.build_candidates_calls == [{
        "rows": ROWS, "slots": BUILD.get("slots"),
    }]
    assert economy.price_candidates_calls == [{
        "candidates": candidates,
        "trade": trade,
        "rate": 100.0,
        "league": "Test League",
    }]


# ---------- advisor ----------

def test_advisor_without_build_returns_error():
    session = FakeSession()
    economy = FakeEconomy(candidates=[TIE_CANDIDATE])
    service = _service(session=session, economy=economy)

    result = service.advisor()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert economy.build_candidates_calls == []


def test_advisor_without_candidates_returns_note():
    session = FakeSession(effective=(BUILD, XML, CALC))
    economy = FakeEconomy(candidates=[])
    rates = FakeRates()
    service = _service(session=session, economy=economy, rates=rates)

    result = service.advisor()

    assert result == {
        "ok": True, "advice": [], "note": "нет модов на шмот для оценки",
    }
    assert economy.price_candidates_calls == []
    assert economy.advisor_calls == []
    assert rates.rate_and_league_calls == 0


def test_advisor_measure_error_is_logged_and_returns_pob_error():
    error = RuntimeError("замер упал")
    session = FakeSession(effective=(BUILD, XML, CALC))
    dev = FakeDev(error=error)
    applog = FakeApplog()
    service = _service(session=session, dev=dev, applog=applog)

    result = service.advisor()

    assert result == {"ok": False, "error": "PoB: замер упал"}
    assert applog.exc_calls == [("advisor/dev", error)]


def test_advisor_default_parameters_echo_and_cache():
    session = FakeSession(effective=(BUILD, XML, CALC))
    dev = FakeDev(rows=ROWS)
    candidates = [TIE_CANDIDATE]
    economy = FakeEconomy(
        candidates=candidates, advisor_result=ADVISOR_RESULT,
    )
    rates = FakeRates(rate=100.0, league="Test League")
    trade = FakeTrade()
    service = _service(
        session=session,
        dev=dev,
        economy=economy,
        rates=rates,
        trade=trade,
    )

    first = service.advisor()
    second = service.advisor()

    expected = {
        "ok": True, **ADVISOR_RESULT,
        "budget": None, "currency": "divine", "mode": "value",
    }
    assert first == expected
    assert second == first
    assert session.effective_calls == 1
    assert session.cache_key_calls == [
        ("advisor|None|divine|value", ()),
        ("advisor|None|divine|value", ()),
    ]
    assert rates.rate_and_league_calls == 1
    assert economy.build_candidates_calls == [{
        "rows": ROWS, "slots": BUILD.get("slots"),
    }]
    assert economy.price_candidates_calls == [{
        "candidates": candidates,
        "trade": trade,
        "rate": 100.0,
        "league": "Test League",
    }]
    assert economy.advisor_calls == [{
        "candidates": candidates,
        "budget": None,
        "currency": "divine",
        "mode": "value",
        "rate": 100.0,
    }]


def test_advisor_echoes_custom_parameters_and_caches_by_parameters():
    session = FakeSession(effective=(BUILD, XML, CALC))
    candidates = [TIE_CANDIDATE]
    economy = FakeEconomy(
        candidates=candidates, advisor_result=ADVISOR_RESULT,
    )
    rates = FakeRates(rate=100.0, league="Test League")
    service = _service(session=session, economy=economy, rates=rates)

    first = service.advisor(budget=2.5, currency="chaos", mode="dps")
    second = service.advisor(budget=2.5, currency="chaos", mode="dps")
    third = service.advisor(budget=2.5, currency="chaos", mode="defense")

    assert first == {
        "ok": True, **ADVISOR_RESULT,
        "budget": 2.5, "currency": "chaos", "mode": "dps",
    }
    assert second == first
    assert third == {
        "ok": True, **ADVISOR_RESULT,
        "budget": 2.5, "currency": "chaos", "mode": "defense",
    }
    assert len(economy.build_candidates_calls) == 2
    assert len(economy.price_candidates_calls) == 2
    assert [call["mode"] for call in economy.advisor_calls] == ["dps", "defense"]
    assert session.cache_key_calls == [
        ("advisor|2.5|chaos|dps", ()),
        ("advisor|2.5|chaos|dps", ()),
        ("advisor|2.5|chaos|defense", ()),
    ]


# ---------- doctor ----------

def test_doctor_without_build_returns_error():
    session = FakeSession()
    advice = FakeAdvice()
    doctor = FakeDoctor()
    service = _service(session=session, advice=advice, doctor=doctor)

    result = service.doctor()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert advice.build_advice_calls == []
    assert doctor.build_report_calls == []


def test_doctor_fast_reads_cached_sources_without_recomputing(monkeypatch):
    session = FakeSession(effective=(BUILD, XML, CALC))
    cache = HeavyCache()
    cached_advisor = {
        "ok": True, **ADVISOR_RESULT,
        "budget": 1.0, "currency": "divine", "mode": "value",
    }
    cache.get_or_compute(("key", "dev"), lambda: {"ok": True, "rows": ROWS})
    cache.get_or_compute(("key", "tree"), lambda: {"ok": True, "nodes": TREE_NODES})
    cache.get_or_compute(("key", "advisor|1.0|divine|value"), lambda: cached_advisor)
    advice = FakeAdvice()
    doctor = FakeDoctor()
    service = _service(
        session=session, cache=cache, advice=advice, doctor=doctor,
    )

    def boom(*_args, **_kwargs):
        raise AssertionError("источник не должен вызываться в быстром режиме")

    monkeypatch.setattr(service, "dev", boom)
    monkeypatch.setattr(service, "tree", boom)
    monkeypatch.setattr(service, "advisor", boom)

    result = service.doctor()

    assert result == {"ok": True, **REPORT, "deep": False}
    assert advice.build_advice_calls == [BUILD]
    assert session.effective_calls == 1
    assert session.cache_key_calls == [
        ("dev", ()),
        ("tree", ()),
        ("advisor|1.0|divine|value", ()),
    ]
    assert doctor.build_report_calls == [{
        "advice": ADVICE,
        "dev_rows": ROWS,
        "tree_nodes": TREE_NODES,
        "advisor_data": cached_advisor,
        "calc": CALC,
    }]


def test_doctor_fast_without_cached_sources_passes_empty_data(monkeypatch):
    session = FakeSession(effective=(BUILD, XML, CALC))
    doctor = FakeDoctor()
    service = _service(session=session, advice=FakeAdvice(), doctor=doctor)

    def boom(*_args, **_kwargs):
        raise AssertionError("источник не должен вызываться в быстром режиме")

    monkeypatch.setattr(service, "dev", boom)
    monkeypatch.setattr(service, "tree", boom)
    monkeypatch.setattr(service, "advisor", boom)

    result = service.doctor(deep=0, budget=1.0)

    assert result == {"ok": True, **REPORT, "deep": False}
    report_call = doctor.build_report_calls[0]
    assert report_call["dev_rows"] is None
    assert report_call["tree_nodes"] is None
    assert not report_call["advisor_data"]
    assert report_call["calc"] is CALC


def test_doctor_deep_recomputes_sources_in_order(monkeypatch):
    session = FakeSession(effective=(BUILD, XML, CALC))
    calls = []
    advisor_data = {
        "ok": True, **ADVISOR_RESULT,
        "budget": 2.5, "currency": "divine", "mode": "value",
    }
    advice = FakeAdvice()
    doctor = FakeDoctor()
    service = _service(
        session=session, advice=advice, doctor=doctor,
    )

    def fake_dev():
        calls.append(("dev",))
        return {"ok": True, "rows": ROWS}

    def fake_tree():
        calls.append(("tree",))
        return {"ok": True, "nodes": TREE_NODES}

    def fake_advisor(*, budget=None, currency="divine", mode="value"):
        calls.append(("advisor", budget, currency, mode))
        return advisor_data

    monkeypatch.setattr(service, "dev", fake_dev)
    monkeypatch.setattr(service, "tree", fake_tree)
    monkeypatch.setattr(service, "advisor", fake_advisor)

    result = service.doctor(deep=1, budget=2.5)

    assert result == {"ok": True, **REPORT, "deep": True}
    assert calls == [
        ("dev",),
        ("tree",),
        ("advisor", 2.5, "divine", "value"),
    ]
    assert advice.build_advice_calls == [BUILD]
    assert doctor.build_report_calls == [{
        "advice": ADVICE,
        "dev_rows": ROWS,
        "tree_nodes": TREE_NODES,
        "advisor_data": advisor_data,
        "calc": CALC,
    }]
    assert session.cache_key_calls == []


def test_doctor_deep_with_none_sources_passes_empty_data(monkeypatch):
    session = FakeSession(effective=(BUILD, XML, CALC))
    doctor = FakeDoctor()
    service = _service(session=session, advice=FakeAdvice(), doctor=doctor)

    monkeypatch.setattr(service, "dev", lambda: None)
    monkeypatch.setattr(service, "tree", lambda: None)
    monkeypatch.setattr(service, "advisor", lambda **_kwargs: None)

    result = service.doctor(deep=1)

    assert result == {"ok": True, **REPORT, "deep": True}
    report_call = doctor.build_report_calls[0]
    assert report_call["dev_rows"] is None
    assert report_call["tree_nodes"] is None
    assert not report_call["advisor_data"]


def test_doctor_deep_logs_broken_sources_and_returns_report(monkeypatch):
    session = FakeSession(effective=(BUILD, XML, CALC))
    applog = FakeApplog()
    doctor = FakeDoctor()
    service = _service(
        session=session, advice=FakeAdvice(), doctor=doctor, applog=applog,
    )
    dev_error = RuntimeError("dev упал")
    tree_error = RuntimeError("tree упал")
    advisor_error = RuntimeError("advisor упал")

    def fake_dev():
        raise dev_error

    def fake_tree():
        raise tree_error

    def fake_advisor(**_kwargs):
        raise advisor_error

    monkeypatch.setattr(service, "dev", fake_dev)
    monkeypatch.setattr(service, "tree", fake_tree)
    monkeypatch.setattr(service, "advisor", fake_advisor)

    result = service.doctor(deep=1)

    assert result == {"ok": True, **REPORT, "deep": True}
    assert applog.exc_calls == [
        ("doctor/dev", dev_error),
        ("doctor/tree", tree_error),
        ("doctor/advisor", advisor_error),
    ]
    report_call = doctor.build_report_calls[0]
    assert report_call["dev_rows"] is None
    assert report_call["tree_nodes"] is None
    assert report_call["advisor_data"] is None


# ---------- prices ----------

def test_prices_empty_rows_returns_empty_prices():
    trade = FakeTrade()
    service = _service(trade=trade)

    result = service.prices([])

    assert result == {"ok": True, "prices": {}}
    assert trade.build_query_calls == []
    assert trade.price_calls == []
    assert trade.save_prices_calls == 0


def test_prices_uses_cache_without_trade_or_save():
    trade = FakeTrade(cache={"ring-life": PRICE})
    service = _service(trade=trade)

    result = service.prices([PRICE_ROW])

    assert result == {"ok": True, "prices": {"ring-life": PRICE}}
    assert trade.build_query_calls == []
    assert trade.price_calls == []
    assert trade.save_prices_calls == 0


def test_prices_fetches_new_price_saves_cache_and_passes_league():
    trade = FakeTrade()
    rates = FakeRates(league="Test League")
    service = _service(trade=trade, rates=rates)

    result = service.prices([PRICE_ROW])

    assert result == {"ok": True, "prices": {"ring-life": PRICE}}
    assert trade.build_query_calls == [{
        "cat": PRICE_ROW["cat"], "stats": PRICE_ROW["stats"],
    }]
    assert trade.price_calls == [('{"q":1}', "Test League")]
    assert trade.cache == {"ring-life": PRICE}
    assert trade.save_prices_calls == 1
    assert rates.league_calls == 1


def test_prices_skips_unknown_stat_without_saving():
    trade = FakeTrade(query=None)
    service = _service(trade=trade)

    result = service.prices([PRICE_ROW])

    assert result == {"ok": True, "prices": {}}
    assert trade.build_query_calls == [{
        "cat": PRICE_ROW["cat"], "stats": PRICE_ROW["stats"],
    }]
    assert trade.price_calls == []
    assert trade.save_prices_calls == 0


def test_prices_row_error_is_reported_in_its_object(monkeypatch):
    trade = FakeTrade()
    bad_row = {
        "key": "bad",
        "cat": "accessory.ring",
        "stats": [{"text": "#% to Fire Resistance", "min": 30}],
    }
    good_row = {
        "key": "good",
        "cat": "accessory.ring",
        "stats": [{"text": "# to maximum Life", "min": 50}],
    }

    def build_query(row):
        trade.build_query_calls.append(row)
        if row["stats"][0]["text"] == "#% to Fire Resistance":
            return "query-bad"
        return "query-good"

    def price_for_query(query, league=None):
        trade.price_calls.append((query, league))
        if query == "query-bad":
            raise RuntimeError("трейд лёг")
        return dict(PRICE)

    monkeypatch.setattr(trade, "build_query", build_query)
    monkeypatch.setattr(trade, "price_for_query", price_for_query)
    service = _service(trade=trade, rates=FakeRates(league="Test League"))

    result = service.prices([bad_row, good_row])

    assert result == {
        "ok": True,
        "prices": {
            "bad": {
                "text": "ошибка", "amount": "", "currency": "",
                "error": "трейд лёг",
            },
            "good": PRICE,
        },
    }
    assert trade.build_query_calls == [
        {"cat": bad_row["cat"], "stats": bad_row["stats"]},
        {"cat": good_row["cat"], "stats": good_row["stats"]},
    ]
    assert trade.price_calls == [
        ("query-bad", "Test League"),
        ("query-good", "Test League"),
    ]
    assert trade.cache == {"good": PRICE}
    assert trade.save_prices_calls == 1


def test_prices_error_only_row_does_not_save_cache():
    trade = FakeTrade(error=RuntimeError("трейд лёг"))
    service = _service(trade=trade)

    result = service.prices([PRICE_ROW])

    assert result == {
        "ok": True,
        "prices": {
            "ring-life": {
                "text": "ошибка", "amount": "", "currency": "",
                "error": "трейд лёг",
            },
        },
    }
    assert trade.cache == {}
    assert trade.save_prices_calls == 0
