"""Сценарные unit-тесты ItemsService и хранилища store.applied.

Без FastAPI, сети и реального PoB: сессия, движок, парсер, сравнение и
хранилище применённых предметов подменяются фейками.
"""
import json

import pytest

from corepy.app import items
from corepy.app.session import BuildSession
from corepy.store import applied as appliedmod
from corepy.store import paths

ITEM_TEXT = "Rarity: RARE\nTest Ring"


class FakeSession:
    def __init__(self, *, effective=None, build=None, events=None):
        self.effective = (None, None, None) if effective is None else effective
        self.build = build
        self.events = [] if events is None else events
        self.effective_calls = 0
        self.build_calls = 0
        self.invalidate_calls = 0

    def load_effective(self):
        self.effective_calls += 1
        return self.effective

    def load_build(self):
        self.build_calls += 1
        return self.build

    def invalidate(self):
        self.invalidate_calls += 1
        self.events.append("session.invalidate")


class FakeConfig:
    def __init__(self, cfg=None):
        self.cfg = {} if cfg is None else dict(cfg)

    def load(self):
        return dict(self.cfg)


class FakeCache:
    def __init__(self):
        self.clear_calls = 0

    def clear(self):
        self.clear_calls += 1


class FakeEngine:
    def __init__(self, *, base=None, base_error=None):
        self.base = base
        self.base_error = base_error
        self.get_base_calls = []
        self.calc_calls = []
        self.cache_clears = 0
        self.equip = self._equip

    def _equip(self, xml_text, item_text, slot_name):
        return f"{xml_text}<{slot_name}>{item_text}</{slot_name}>"

    def get_base(self, path):
        self.get_base_calls.append(path)
        if self.base_error is not None:
            raise self.base_error
        return self.base

    def calc_xml(self, xml_text, want_groups=True):
        self.calc_calls.append((xml_text, want_groups))
        return {"dps": 1.0}

    def cache_clear(self):
        self.cache_clears += 1


class FakeParser:
    def __init__(self, *, is_item=False, is_russian=False, parsed=None):
        self.is_item = is_item
        self.is_russian = is_russian
        self.parsed = parsed
        self.is_item_calls = []
        self.is_russian_calls = []
        self.parse_calls = []

    def is_item_text(self, text):
        self.is_item_calls.append(text)
        return self.is_item

    def is_russian_item(self, text):
        self.is_russian_calls.append(text)
        return self.is_russian

    def parse_item(self, text):
        self.parse_calls.append(text)
        return None if self.parsed is None else dict(self.parsed)


class FakeBuildmod:
    def __init__(self, *, result=None, error=None):
        self.result = result
        self.error = error
        self.compare_calls = []

    def compare_item(self, build, item):
        self.compare_calls.append((build, item))
        if self.error is not None:
            raise self.error
        return self.result


class FakeItemcompare:
    def __init__(self, *, result=None):
        self.result = {"ok": True, "verdict": "b"} if result is None else result
        self.compare_calls = []

    def compare(self, a, b, **kwargs):
        self.compare_calls.append({"a": a, "b": b, **kwargs})
        return self.result


class FakeApplied:
    def __init__(self, entries=None, events=None):
        self.entries = [] if entries is None else [dict(entry) for entry in entries]
        self.events = [] if events is None else events
        self.load_calls = 0
        self.add_calls = []
        self.remove_calls = []

    def load(self):
        self.load_calls += 1
        return [dict(entry) for entry in self.entries]

    def add(self, slot, item_text, name):
        self.add_calls.append((slot, item_text, name))
        self.events.append("applied.add")
        self.entries = [entry for entry in self.entries if entry.get("slot") != slot]
        self.entries.append({"slot": slot, "item": item_text, "name": name})
        return self.load()

    def remove(self, slot=None):
        self.remove_calls.append(slot)
        self.events.append("applied.remove")
        if slot is None:
            self.entries = []
        else:
            self.entries = [entry for entry in self.entries if entry.get("slot") != slot]
        return self.load()


def _make_service(
    *,
    session=None,
    engine=None,
    parser=None,
    buildmod=None,
    itemcompare=None,
    applied=None,
):
    events = []
    return items.ItemsService(
        session=FakeSession(events=events) if session is None else session,
        engine=FakeEngine() if engine is None else engine,
        parser=FakeParser() if parser is None else parser,
        buildmod=FakeBuildmod() if buildmod is None else buildmod,
        itemcompare=FakeItemcompare() if itemcompare is None else itemcompare,
        applied=FakeApplied(events=events) if applied is None else applied,
    )


def test_item_rejects_text_that_is_not_item():
    parser = FakeParser(is_item=False)
    session = FakeSession()
    buildmod = FakeBuildmod()
    service = _make_service(session=session, parser=parser, buildmod=buildmod)

    result = service.item("просто текст")

    assert result == {"ok": False, "error": "это не предмет"}
    assert parser.is_item_calls == ["просто текст"]
    assert parser.parse_calls == []
    assert session.effective_calls == 0
    assert buildmod.compare_calls == []


def test_item_without_build_returns_item_and_none_result():
    parsed = {"name": "Test Ring", "slot": "Ring"}
    parser = FakeParser(is_item=True, parsed=parsed)
    session = FakeSession()
    buildmod = FakeBuildmod(result={"verdict": "yes"})
    service = _make_service(session=session, parser=parser, buildmod=buildmod)

    result = service.item(ITEM_TEXT)

    assert result == {"ok": True, "item": parsed, "result": None}
    assert parser.parse_calls == [ITEM_TEXT]
    assert session.effective_calls == 1
    assert buildmod.compare_calls == []


def test_item_with_build_returns_compare_result():
    parsed = {"name": "Test Ring", "slot": "Ring"}
    build = {"path": "/builds/current.xml", "class": "Witch"}
    parser = FakeParser(is_item=True, parsed=parsed)
    session = FakeSession(effective=(build, "<PathOfBuilding/>", {"dps": 10.0}))
    buildmod = FakeBuildmod(result={"slot": "Ring 2", "verdict": "yes"})
    service = _make_service(session=session, parser=parser, buildmod=buildmod)

    result = service.item(ITEM_TEXT)

    assert result == {
        "ok": True,
        "item": parsed,
        "result": {"slot": "Ring 2", "verdict": "yes"},
    }
    assert buildmod.compare_calls == [(build, parsed)]


@pytest.mark.parametrize(
    ("text", "is_item", "is_russian"),
    [
        ("просто текст", False, False),
        (ITEM_TEXT, True, False),
        ("Редкость: Редкий", False, True),
        (ITEM_TEXT, True, True),
    ],
)
def test_is_item_returns_parser_flags(text, is_item, is_russian):
    parser = FakeParser(is_item=is_item, is_russian=is_russian)
    service = _make_service(parser=parser)

    result = service.is_item(text)

    assert result == {"ok": True, "isItem": is_item, "isRussian": is_russian}
    assert parser.is_item_calls == [text]
    assert parser.is_russian_calls == [text]


def test_compare_items_without_build_returns_error():
    engine = FakeEngine()
    itemcompare = FakeItemcompare()
    service = _make_service(engine=engine, itemcompare=itemcompare)

    result = service.compare_items("A", "B")

    assert result == {"ok": False, "error": "билд не загружен"}
    assert engine.get_base_calls == []
    assert itemcompare.compare_calls == []


def test_compare_items_passes_build_calc_slot_and_engine_to_itemcompare():
    build = {"path": "/builds/current.xml", "class": "Witch"}
    xml = "<PathOfBuilding/>"
    calc = {"dps": 1000.0, "ehp": 2000.0}
    engine = FakeEngine()
    itemcompare = FakeItemcompare(result={"ok": True, "verdict": "b"})
    session = FakeSession(effective=(build, xml, calc))
    service = _make_service(
        session=session, engine=engine, itemcompare=itemcompare
    )

    result = service.compare_items("RING A", "RING B", slot="Ring 1")

    assert result == {"ok": True, "verdict": "b"}
    assert engine.get_base_calls == []
    assert len(itemcompare.compare_calls) == 1
    call = itemcompare.compare_calls[0]
    assert call["a"] == "RING A"
    assert call["b"] == "RING B"
    assert call["build"] is build
    assert call["base_calc"] is calc
    assert call["xml"] == xml
    assert call["slot"] == "Ring 1"
    assert call["equip"] is engine.equip
    assert call["calc_fn"]("<changed/>") == {"dps": 1.0}
    assert engine.calc_calls == [("<changed/>", False)]


def test_compare_items_loads_base_calc_when_missing():
    build = {"path": "/builds/current.xml", "class": "Witch"}
    base_calc = {"dps": 5.0, "ehp": 6.0}
    engine = FakeEngine(base=base_calc)
    itemcompare = FakeItemcompare()
    session = FakeSession(effective=(build, "<PathOfBuilding/>", None))
    service = _make_service(
        session=session, engine=engine, itemcompare=itemcompare
    )

    result = service.compare_items("A", "B")

    assert result == {"ok": True, "verdict": "b"}
    assert engine.get_base_calls == ["/builds/current.xml"]
    assert itemcompare.compare_calls[0]["base_calc"] is base_calc
    assert itemcompare.compare_calls[0]["slot"] is None


def test_compare_items_returns_pob_error_when_base_calc_fails():
    build = {"path": "/builds/current.xml"}
    engine = FakeEngine(base_error=RuntimeError("нет PoB"))
    itemcompare = FakeItemcompare()
    session = FakeSession(effective=(build, "<PathOfBuilding/>", None))
    service = _make_service(
        session=session, engine=engine, itemcompare=itemcompare
    )

    result = service.compare_items("A", "B")

    assert result == {"ok": False, "error": "PoB: нет PoB"}
    assert engine.get_base_calls == ["/builds/current.xml"]
    assert itemcompare.compare_calls == []


def test_applied_returns_only_slot_and_name_for_each_entry():
    applied = FakeApplied(
        entries=[
            {
                "slot": "Helmet",
                "item": "HELM TEXT",
                "name": "Test Helm",
                "extra": "не показывать",
            },
            {"slot": "Ring 2", "item": "RING TEXT", "name": "Test Ring"},
        ]
    )
    service = _make_service(applied=applied)

    result = service.applied()

    assert result == {
        "ok": True,
        "count": 2,
        "items": [
            {"slot": "Helmet", "name": "Test Helm"},
            {"slot": "Ring 2", "name": "Test Ring"},
        ],
    }


def test_applied_returns_empty_payload_when_store_is_empty():
    service = _make_service(applied=FakeApplied(entries=[]))

    assert service.applied() == {"ok": True, "count": 0, "items": []}


def test_applied_returns_null_fields_for_entry_without_slot_or_name():
    service = _make_service(applied=FakeApplied(entries=[{"item": "TEXT"}]))

    assert service.applied() == {
        "ok": True,
        "count": 1,
        "items": [{"slot": None, "name": None}],
    }


def test_apply_rejects_text_that_is_not_item():
    parser = FakeParser(is_item=False)
    session = FakeSession()
    applied = FakeApplied()
    service = _make_service(session=session, parser=parser, applied=applied)

    result = service.apply("просто текст")

    assert result == {"ok": False, "error": "это не предмет"}
    assert parser.parse_calls == []
    assert session.build_calls == 0
    assert session.invalidate_calls == 0
    assert applied.add_calls == []


def test_apply_uses_explicit_slot_and_item_pob_text_without_build():
    parsed = {
        "slot": "Ring",
        "name": "Test Ring",
        "pobText": "Rarity: RARE\nTest Ring",
    }
    events = []
    parser = FakeParser(is_item=True, parsed=parsed)
    session = FakeSession(events=events)
    applied = FakeApplied(entries=[], events=events)
    service = _make_service(session=session, parser=parser, applied=applied)

    result = service.apply("СЫРОЙ ТЕКСТ ПРЕДМЕТА", slot="Ring 2")

    assert result == {
        "ok": True,
        "slot": "Ring 2",
        "name": "Test Ring",
        "count": 1,
    }
    assert applied.add_calls == [
        ("Ring 2", "Rarity: RARE\nTest Ring", "Test Ring")
    ]
    assert events == ["applied.add", "session.invalidate"]
    assert session.invalidate_calls == 1


def test_apply_uses_item_slot_and_raw_text_when_item_has_no_name_or_pob_text():
    parsed = {"slot": "Helmet"}
    parser = FakeParser(is_item=True, parsed=parsed)
    applied = FakeApplied()
    service = _make_service(parser=parser, applied=applied)

    result = service.apply("СЫРОЙ ТЕКСТ ШЛЕМА")

    assert result == {"ok": True, "slot": "Helmet", "name": "", "count": 1}
    assert applied.add_calls == [("Helmet", "СЫРОЙ ТЕКСТ ШЛЕМА", "")]


def test_apply_returns_error_when_slot_is_not_determined():
    parser = FakeParser(is_item=True, parsed={"name": "Test Ring", "slot": ""})
    session = FakeSession()
    applied = FakeApplied()
    service = _make_service(session=session, parser=parser, applied=applied)

    result = service.apply("ТЕКСТ")

    assert result == {"ok": False, "error": "не понял слот"}
    assert parser.parse_calls == ["ТЕКСТ"]
    assert session.build_calls == 0
    assert session.invalidate_calls == 0
    assert applied.add_calls == []


def test_apply_takes_compare_item_slot_when_build_is_loaded():
    parsed = {"slot": "Ring", "name": "Test Ring", "pobText": "ITEM TEXT"}
    build = {"path": "/builds/current.xml"}
    buildmod = FakeBuildmod(result={"slot": "Ring 2", "verdict": "yes"})
    session = FakeSession(build=build)
    applied = FakeApplied()
    service = _make_service(
        session=session,
        parser=FakeParser(is_item=True, parsed=parsed),
        buildmod=buildmod,
        applied=applied,
    )

    result = service.apply("ТЕКСТ")

    assert result == {
        "ok": True,
        "slot": "Ring 2",
        "name": "Test Ring",
        "count": 1,
    }
    assert session.build_calls == 1
    assert buildmod.compare_calls == [(build, parsed)]
    assert applied.add_calls == [("Ring 2", "ITEM TEXT", "Test Ring")]


@pytest.mark.parametrize("best", [None, {}, {"slot": ""}, {"verdict": "yes"}])
def test_apply_keeps_item_slot_when_compare_item_returns_no_slot(best):
    parsed = {"slot": "Ring", "name": "Test Ring", "pobText": "ITEM TEXT"}
    build = {"path": "/builds/current.xml"}
    buildmod = FakeBuildmod(result=best)
    applied = FakeApplied()
    service = _make_service(
        session=FakeSession(build=build),
        parser=FakeParser(is_item=True, parsed=parsed),
        buildmod=buildmod,
        applied=applied,
    )

    result = service.apply("ТЕКСТ")

    assert result == {
        "ok": True,
        "slot": "Ring",
        "name": "Test Ring",
        "count": 1,
    }
    assert buildmod.compare_calls == [(build, parsed)]


def test_apply_swallows_compare_item_error_and_keeps_slot():
    parsed = {"slot": "Ring", "name": "Test Ring", "pobText": "ITEM TEXT"}
    build = {"path": "/builds/current.xml"}
    buildmod = FakeBuildmod(error=RuntimeError("сравнение упало"))
    applied = FakeApplied()
    service = _make_service(
        session=FakeSession(build=build),
        parser=FakeParser(is_item=True, parsed=parsed),
        buildmod=buildmod,
        applied=applied,
    )

    result = service.apply("ТЕКСТ")

    assert result == {
        "ok": True,
        "slot": "Ring",
        "name": "Test Ring",
        "count": 1,
    }
    assert len(buildmod.compare_calls) == 1
    assert applied.add_calls == [("Ring", "ITEM TEXT", "Test Ring")]


def test_apply_counts_all_stored_items_after_add():
    parsed = {"slot": "Ring", "name": "Test Ring", "pobText": "ITEM TEXT"}
    applied = FakeApplied(
        entries=[{"slot": "Helmet", "item": "HELM", "name": "Test Helm"}]
    )
    service = _make_service(
        parser=FakeParser(is_item=True, parsed=parsed), applied=applied
    )

    result = service.apply("ТЕКСТ")

    assert result == {
        "ok": True,
        "slot": "Ring",
        "name": "Test Ring",
        "count": 2,
    }
    assert [entry["slot"] for entry in applied.entries] == ["Helmet", "Ring"]


def test_apply_invalidates_heavy_cache_and_engine_cache_through_session():
    cache = FakeCache()
    engine = FakeEngine()
    session = BuildSession(engine=engine, cache=cache, config=FakeConfig({}))
    service = _make_service(
        session=session,
        engine=engine,
        parser=FakeParser(is_item=True, parsed={"slot": "Helmet", "name": "Test Helm"}),
        applied=FakeApplied(),
    )

    result = service.apply("ТЕКСТ")

    assert result == {
        "ok": True,
        "slot": "Helmet",
        "name": "Test Helm",
        "count": 1,
    }
    assert cache.clear_calls == 1
    assert engine.cache_clears == 1


def test_unapply_removes_entry_by_slot_and_invalidates():
    events = []
    session = FakeSession(events=events)
    applied = FakeApplied(
        entries=[
            {"slot": "Helmet", "item": "HELM", "name": "Test Helm"},
            {"slot": "Ring 2", "item": "RING", "name": "Test Ring"},
        ],
        events=events,
    )
    service = _make_service(session=session, applied=applied)

    result = service.unapply("Ring 2")

    assert result == {
        "ok": True,
        "count": 1,
        "items": [{"slot": "Helmet", "item": "HELM", "name": "Test Helm"}],
    }
    assert applied.remove_calls == ["Ring 2"]
    assert events == ["applied.remove", "session.invalidate"]
    assert session.invalidate_calls == 1


def test_unapply_without_slot_removes_all_and_invalidates():
    events = []
    session = FakeSession(events=events)
    applied = FakeApplied(
        entries=[
            {"slot": "Helmet", "item": "HELM", "name": "Test Helm"},
            {"slot": "Ring 2", "item": "RING", "name": "Test Ring"},
        ],
        events=events,
    )
    service = _make_service(session=session, applied=applied)

    result = service.unapply()

    assert result == {"ok": True, "count": 0, "items": []}
    assert applied.remove_calls == [None]
    assert events == ["applied.remove", "session.invalidate"]
    assert session.invalidate_calls == 1


def test_unapply_invalidates_heavy_cache_and_engine_cache_through_session():
    cache = FakeCache()
    engine = FakeEngine()
    session = BuildSession(engine=engine, cache=cache, config=FakeConfig({}))
    applied = FakeApplied(
        entries=[{"slot": "Helmet", "item": "HELM", "name": "Test Helm"}]
    )
    service = _make_service(session=session, engine=engine, applied=applied)

    result = service.unapply("Helmet")

    assert result == {"ok": True, "count": 0, "items": []}
    assert cache.clear_calls == 1
    assert engine.cache_clears == 1


@pytest.fixture
def applied_file(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "WRITABLE", str(tmp_path))
    return tmp_path / "data" / "applied.json"


def test_store_applied_load_returns_empty_list_when_file_is_missing(applied_file):
    assert not applied_file.exists()
    assert appliedmod.load() == []


def test_store_applied_save_and_load_roundtrip(applied_file):
    entries = [
        {
            "slot": "Helmet",
            "item": "Rarity: RARE\nТестовый Шлем",
            "name": "Тестовый Шлем",
        },
        {"slot": "Ring 2", "item": "Rarity: RARE\nTest Ring", "name": "Test Ring"},
    ]

    appliedmod.save(entries)

    assert appliedmod.load() == entries
    assert json.loads(applied_file.read_text(encoding="utf-8")) == entries


@pytest.mark.parametrize(
    "content",
    ["{не json", '{"slot": "Helmet"}', "null"],
)
def test_store_applied_load_ignores_broken_or_non_list_file(applied_file, content):
    applied_file.parent.mkdir(parents=True)
    applied_file.write_text(content, encoding="utf-8")

    assert appliedmod.load() == []


def test_store_applied_add_replaces_same_slot_and_appends(applied_file):
    first = appliedmod.add("Ring 1", "OLD RING", "Old Ring")
    second = appliedmod.add("Helmet", "HELM TEXT", "Test Helm")
    replaced = appliedmod.add("Ring 1", "NEW RING", "New Ring")

    assert first == [{"slot": "Ring 1", "item": "OLD RING", "name": "Old Ring"}]
    assert [entry["slot"] for entry in second] == ["Ring 1", "Helmet"]
    assert replaced == [
        {"slot": "Helmet", "item": "HELM TEXT", "name": "Test Helm"},
        {"slot": "Ring 1", "item": "NEW RING", "name": "New Ring"},
    ]
    assert json.loads(applied_file.read_text(encoding="utf-8")) == replaced


def test_store_applied_remove_keeps_other_slots_and_remove_without_slot_clears(
    applied_file,
):
    appliedmod.add("Helmet", "HELM TEXT", "Test Helm")
    appliedmod.add("Ring 2", "RING TEXT", "Test Ring")

    removed = appliedmod.remove("Helmet")

    assert removed == [{"slot": "Ring 2", "item": "RING TEXT", "name": "Test Ring"}]
    assert appliedmod.load() == removed

    cleared = appliedmod.remove()

    assert cleared == []
    assert appliedmod.load() == []
    assert json.loads(applied_file.read_text(encoding="utf-8")) == []
