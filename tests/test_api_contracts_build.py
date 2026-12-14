"""Контрактные тесты ручек `/api/*`: билд, диагностика, план, предметы, история.

Тесты характеристические: закрепляют текущие URL, методы и формы ответов на
герметичном харнессе К1Т (поддельный PoB, временные BUNDLE/WRITABLE).
"""
import base64
import json
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import corepy.main as mainmod
from corepy.calc import advice as advicemod
from corepy.calc import combat as combatmod
from corepy.calc import dev as devmod
from corepy.calc import itemcompare, parser
from corepy.engine import pob as pobmod
from corepy.market import trade as trademod
from corepy.store import applied as appliedmod
from corepy.store import applog, config, paths
from corepy.store import history as historymod

RING = """Rarity: RARE
Test Ring
Prismatic Ring
--------
+50 to maximum Life
+40% to Fire Resistance
"""

BETTER_RING = """Rarity: RARE
Better Ring
Prismatic Ring
--------
+70 to maximum Life
+50% to Fire Resistance
"""

HELM = """Rarity: RARE
Test Helm
Expert Vaal Mask
--------
Armour: 120
Energy Shield: 45
--------
+60 to maximum Life
+30% to Cold Resistance
"""


@pytest.fixture(scope="module")
def client():
    with TestClient(mainmod.app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def no_build(monkeypatch):
    """Имитирует отсутствие выбранного билда в конфиге."""
    monkeypatch.setattr(mainmod.ctx.session, "current_path", lambda: None)


def _state_paths():
    return [
        Path(paths.WRITABLE) / "config.json",
        Path(paths.data_write("builds.json")),
        Path(paths.data_write("applied.json")),
    ]


def _state_snapshot():
    return {
        str(path): path.read_bytes() if path.exists() else None
        for path in _state_paths()
    }


@pytest.fixture(autouse=True)
def _restore_state():
    """Возвращает временные файлы состояния после каждого теста."""
    builds_dir = Path(paths.builds_dir())
    before_files = _state_snapshot()
    before_builds = {
        path.name: path.read_bytes()
        for path in builds_dir.iterdir()
        if path.is_file()
    }
    yield
    for name, content in before_files.items():
        path = Path(name)
        if content is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    for path in list(builds_dir.iterdir()):
        if path.is_file() and path.name not in before_builds:
            path.unlink()
    for name, content in before_builds.items():
        (builds_dir / name).write_bytes(content)


def _save_applied(entries):
    Path(paths.data_write("applied.json")).write_text(
        json.dumps(entries, ensure_ascii=False), encoding="utf-8"
    )


def _update_config(changes):
    path = Path(config.user_path())
    cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    cfg.update(changes)
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def test_build_contract(client):
    response = client.get("/api/build")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["class"] == "Witch"
    assert body["ascendancy"] == "Blood Mage"
    assert body["level"] == 84
    assert body["mainSkill"] == "Lightning Bolt"
    assert body["mainGemLevel"] == 18
    assert body["supports"] == 1
    assert body["hasTrigger"] is False
    assert body["triggerSources"] == []
    assert body["stats"]["Life"] == 1500.0
    assert body["stats"]["EnergyShield"] == 500.0
    assert body["stats"]["TotalEHP"] == 4000.0
    assert [
        (slot["slot"], slot["name"], slot["base"], slot["rarity"])
        for slot in body["slots"]
    ] == [
        ("Ring 1", "Test Ring", "Prismatic Ring", "RARE"),
        ("Helmet", "Test Helm", "Expert Vaal Mask", "RARE"),
    ]


def test_build_includes_virtual_applied_item(client):
    _save_applied([{"slot": "Ring 2", "item": RING, "name": "Test Ring"}])

    response = client.get("/api/build")

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    slots = {slot["slot"]: slot for slot in body["slots"]}
    assert slots["Ring 2"] == {
        "slot": "Ring 2",
        "name": "Test Ring",
        "base": "Prismatic Ring",
        "rarity": "RARE",
    }
    assert body["stats"]["TotalEHP"] == 4200.0
    assert body["stats"]["CritChance"] == 12.5


def test_advice_contract(client):
    response = client.get("/api/advice")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["life"] == 1500.0
    assert body["es"] == 500.0
    assert body["pool"] == 2000.0
    assert body["ehp"] == 4000.0
    assert body["fire"] == 75.0
    assert body["cold"] == 75.0
    assert body["light"] == 75.0
    assert body["chaos"] == 40.0
    assert body["crit"] == 0.0
    assert body["armour"] == 500.0
    assert body["evasion"] == 100.0
    assert body["verdict"] == "high"
    assert body["problems"]
    assert {"sev", "title", "detail", "fix", "gain"} <= set(body["problems"][0])
    assert [row["slot"] for row in body["rows"]] == ["Helmet", "Ring 1"]
    rows = {row["slot"]: row for row in body["rows"]}
    assert rows["Helmet"]["name"] == "Test Helm"
    assert rows["Helmet"]["issues"] == ["слабые резисты"]
    assert rows["Ring 1"]["issues"] == ["мало жизни (50)"]


def test_advice_includes_virtual_applied_item(client):
    _save_applied([{"slot": "Ring 2", "item": RING, "name": "Test Ring"}])

    response = client.get("/api/advice")

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["ehp"] == 4200.0
    assert body["crit"] == 12.5
    rows = {row["slot"]: row for row in body["rows"]}
    assert "Ring 2" in rows
    assert rows["Ring 2"]["issues"] == ["мало жизни (50)"]
    assert all("кольцо 2" not in problem["title"] for problem in body["problems"])


def test_plan_contract(client):
    response = client.get("/api/plan")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    plan = body["plan"]
    assert [item["n"] for item in plan] == [1, 2, 3, 4]
    assert [item["slot"] for item in plan] == ["тело", "кольцо 1", "кольцо 2", "амулет"]
    for item in plan:
        assert {
            "n", "slot", "target", "why", "effect", "weight", "cat", "stats",
            "trade_url", "trade_note",
        } <= set(item)
        assert item["trade_url"].startswith(
            "https://www.pathofexile.com/trade2/search/poe2/"
        )
        assert item["trade_note"] is None
    assert plan[0]["weight"] == 25
    assert plan[0]["cat"] == "armour.chest"
    assert plan[0]["stats"] == [{"text": "# to maximum Life", "min": 80}]
    assert plan[1]["cat"] == "accessory.ring"
    assert plan[1]["stats"] == [{"text": "# to maximum Life", "min": 55}]


def test_plan_survives_trade_link_error(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("ссылка упала")

    monkeypatch.setattr(trademod, "attach_plan_links", boom)

    response = client.get("/api/plan")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert len(body["plan"]) == 4
    log = applog.tail()
    assert "plan/links" in log
    assert "RuntimeError: ссылка упала" in log


def test_plan_without_known_stats_has_null_trade_url_and_note(client, monkeypatch):
    monkeypatch.setattr(trademod, "build_query", lambda *_args, **_kwargs: None)

    response = client.get("/api/plan")

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["plan"]
    for item in body["plan"]:
        assert item["trade_url"] is None
        assert item["trade_note"] == "ни один стат не найден в справочнике трейда"


def test_plan_without_trade_data_has_null_trade_url_and_note(client, monkeypatch):
    monkeypatch.setattr(
        advicemod,
        "purchase_plan",
        lambda *_args, **_kwargs: [
            {
                "n": 1,
                "slot": "—",
                "target": "ничего не менять",
                "why": "билд в порядке",
                "effect": "всё на месте",
                "weight": 0,
                "cat": None,
                "stats": [],
            }
        ],
    )

    response = client.get("/api/plan")

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    item = body["plan"][0]
    assert item["trade_url"] is None
    assert "недостаточно данных" in item["trade_note"]


def test_plan_passes_league_from_config(client):
    _update_config({"league": "Test League"})

    response = client.get("/api/plan")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["plan"]
    for item in body["plan"]:
        assert item["trade_url"].startswith(
            "https://www.pathofexile.com/trade2/search/poe2/Test%20League/"
        )


def test_analyze_contract(client):
    response = client.get("/api/analyze")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["survival"]
    assert body["damage"]
    for row in body["survival"] + body["damage"]:
        assert {"t", "v", "d", "sev"} <= set(row)
    assert body["survival"][0]["t"] == "Резисты"
    assert body["survival"][0]["sev"] == "ok"
    damage = {row["t"]: row for row in body["damage"]}
    assert damage["Основной скилл"]["v"] == "Lightning Bolt · 18 ур."
    assert damage["Поддержки"]["v"] == "1"


def test_analyze_passes_trigger_config(client, monkeypatch):
    _update_config({"triggerMin": 0.75, "triggerMax": 2.5})
    calls = []

    def fake_analysis(_build, _pob, _after=None, cfg=None):
        calls.append(cfg)
        return {"survival": [], "damage": []}

    monkeypatch.setattr(combatmod, "build_analysis", fake_analysis)

    response = client.get("/api/analyze")

    assert response.status_code == 200
    assert response.json() == {"ok": True, "survival": [], "damage": []}
    assert len(calls) == 1
    assert calls[0]["triggerMin"] == 0.75
    assert calls[0]["triggerMax"] == 2.5


def test_analyze_pob_error(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("нет PoB")

    monkeypatch.setattr(mainmod.pobmod, "get_base", boom)

    response = client.get("/api/analyze")

    assert response.status_code == 200
    assert response.json() == {"ok": False, "error": "PoB: нет PoB"}


def test_moves_contract(client, monkeypatch):
    rows = [
        {"kind": "support", "label": "A", "dps": 10.0},
        {"kind": "gem", "label": "B", "dps": 40.0},
        {"kind": "mod", "label": "C", "dps": 20.0},
        {"kind": "other", "label": "D", "dps": 100.0},
        {"kind": "support", "label": "E", "dps": 0.4},
        {"kind": "gem", "label": "F", "dps": 15.0},
        {"kind": "mod", "label": "G", "dps": 25.0},
        {"kind": "support", "label": "H", "dps": 5.0},
        {"kind": "gem", "label": "I", "dps": 1.0},
    ]
    monkeypatch.setattr(devmod, "measure", lambda *_args, **_kwargs: rows)

    response = client.get("/api/moves")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["damage"] == [
        {"text": "поднять уровень основного камня на +1", "dps": 40.0, "kind": "gem"},
        {"text": "взять мод: G", "dps": 25.0, "kind": "mod"},
        {"text": "взять мод: C", "dps": 20.0, "kind": "mod"},
        {"text": "поднять уровень основного камня на +1", "dps": 15.0, "kind": "gem"},
        {"text": "заменить поддержку: A", "dps": 10.0, "kind": "support"},
    ]
    assert len(body["defense"]) == 4
    assert body["defense"][0] == {
        "text": "тело: доспех с жизнью или ES",
        "effect": "+20–25% пула",
        "why": "слот пустой",
    }
    for item in body["defense"]:
        assert {"text", "effect", "why"} <= set(item)
    assert body["notes"] == []


def test_moves_defense_limited_to_four_plan_items(client, monkeypatch):
    monkeypatch.setattr(devmod, "measure", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(
        advicemod,
        "purchase_plan",
        lambda *_args, **_kwargs: [
            {
                "slot": f"slot{i}",
                "target": f"target{i}",
                "effect": f"effect{i}",
                "why": f"why{i}",
            }
            for i in range(1, 6)
        ],
    )

    response = client.get("/api/moves")

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["damage"] == []
    assert body["defense"] == [
        {"text": f"slot{i}: target{i}", "effect": f"effect{i}", "why": f"why{i}"}
        for i in range(1, 5)
    ]
    assert body["notes"] == []


def test_moves_without_improvements_adds_note(client, monkeypatch):
    monkeypatch.setattr(devmod, "measure", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(
        advicemod, "purchase_plan", lambda *_args, **_kwargs: []
    )

    response = client.get("/api/moves")

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["damage"] == []
    assert body["defense"] == []
    assert body["notes"] == ["улучшений не нашлось — билд ровный"]


def test_moves_reports_measure_failure_in_notes(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("замер упал")

    monkeypatch.setattr(devmod, "measure", boom)

    response = client.get("/api/moves")

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["damage"] == []
    assert len(body["defense"]) == 4
    assert body["notes"] == ["замеры недоступны: замер упал"]


def test_moves_cached_per_build(client, monkeypatch):
    calls = []

    def fake_measure(*_args, **_kwargs):
        calls.append(1)
        return [{"kind": "mod", "label": "X", "dps": 3.0}]

    monkeypatch.setattr(devmod, "measure", fake_measure)

    first = client.get("/api/moves")
    second = client.get("/api/moves")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()
    assert len(calls) == 1
    assert first.json()["damage"] == [{"text": "взять мод: X", "dps": 3.0, "kind": "mod"}]


def test_moves_pob_error(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("нет PoB")

    monkeypatch.setattr(mainmod.pobmod, "get_base", boom)

    response = client.get("/api/moves")

    assert response.status_code == 200
    assert response.json() == {"ok": False, "error": "PoB: нет PoB"}


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/build", None),
        ("GET", "/api/advice", None),
        ("GET", "/api/plan", None),
        ("GET", "/api/analyze", None),
        ("GET", "/api/moves", None),
        ("POST", "/api/compare-items", {"a": RING, "b": BETTER_RING}),
    ],
)
@pytest.mark.usefixtures("no_build")
def test_build_routes_without_build_return_error(client, method, path, payload):
    response = client.request(method, path, json=payload)

    assert response.status_code == 200
    assert response.json() == {"ok": False, "error": "билд не загружен"}


def test_item_contract(client):
    response = client.post("/api/item", json={"text": RING})

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["item"]["rarity"] == "RARE"
    assert body["item"]["name"] == "Test Ring"
    assert body["item"]["base"] == "Prismatic Ring"
    assert body["item"]["slot"] == "Ring"
    assert body["result"]["slot"] == "Ring 2"
    assert body["result"]["verdict"] == "yes"


@pytest.mark.usefixtures("no_build")
def test_item_without_build_returns_item_and_null_result(client):
    response = client.post("/api/item", json={"text": RING})

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["item"]["name"] == "Test Ring"
    assert body["result"] is None


def test_item_garbage_error(client):
    response = client.post("/api/item", json={"text": "просто текст"})

    assert response.status_code == 200
    assert response.json() == {"ok": False, "error": "это не предмет"}


@pytest.mark.parametrize(
    ("text", "is_item", "is_russian"),
    [
        (RING, True, False),
        ("просто текст", False, False),
        ("Редкость: Редкий", False, True),
    ],
)
def test_is_item_contract(client, text, is_item, is_russian):
    response = client.post("/api/is-item", json={"text": text})

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["isItem"] is is_item
    assert body["isRussian"] is is_russian


def test_is_item_does_not_change_state(client):
    before = _state_snapshot()
    mainmod.ctx.cache.get_or_compute(("sentinel",), lambda: {"ok": True})
    cache_before = mainmod.ctx.cache.peek(("sentinel",))

    for text in (RING, "просто текст"):
        response = client.post("/api/is-item", json={"text": text})
        assert response.status_code == 200

    assert _state_snapshot() == before
    assert mainmod.ctx.cache.peek(("sentinel",)) == cache_before


def test_compare_items_contract(client):
    response = client.post(
        "/api/compare-items", json={"a": RING, "b": BETTER_RING}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert {"ok", "a", "b", "diff", "pob", "verdict", "advice"} <= set(body)
    assert body["a"]["name"] == "Test Ring"
    assert body["a"]["slot"] == "Ring"
    assert body["b"]["name"] == "Better Ring"
    diff = {item["key"]: item for item in body["diff"]}
    assert {"life", "fire"} <= set(diff)
    for item in body["diff"]:
        assert {"key", "label", "a", "b", "delta", "better"} <= set(item)
    assert diff["life"]["delta"] == 20.0
    assert diff["life"]["better"] == "b"
    assert diff["fire"]["delta"] == 10.0
    pob = body["pob"]
    assert pob["slot"] == "Ring 2"
    assert pob["dps"]["base"] == 130000.0
    assert pob["ehp"]["base"] == 4200.0
    assert body["verdict"] == "b"
    assert body["advice"]
    assert all(isinstance(line, str) for line in body["advice"])


def test_compare_items_calculates_base_when_missing(client, monkeypatch):
    base_calc = {"dps": 1000.0, "dot": 0.0, "ehp": 2000.0}
    base_calls = []
    compare_calls = []

    def fake_get_base(path, *_args, **_kwargs):
        base_calls.append(path)
        return base_calc

    def fake_compare(a_text, b_text, build=None, base_calc=None, xml="", slot=None, **_kwargs):
        compare_calls.append({
            "a": a_text,
            "b": b_text,
            "build": build,
            "base_calc": base_calc,
            "xml": xml,
            "slot": slot,
        })
        return {"ok": True, "verdict": "b"}

    monkeypatch.setattr(pobmod, "get_base", fake_get_base)
    monkeypatch.setattr(itemcompare, "compare", fake_compare)

    response = client.post(
        "/api/compare-items",
        json={"a": RING, "b": BETTER_RING, "slot": "Ring 1"},
    )

    assert response.status_code == 200
    assert response.json() == {"ok": True, "verdict": "b"}
    assert base_calls == [str(Path(mainmod.ctx.session.load_build()["path"]))]
    call = compare_calls[0]
    assert call["a"] == RING
    assert call["b"] == BETTER_RING
    assert call["build"]["class"] == "Witch"
    assert call["base_calc"] is base_calc
    assert "PathOfBuilding" in call["xml"]
    assert call["slot"] == "Ring 1"


def test_compare_items_passes_calc_fn_without_groups(client, monkeypatch):
    _save_applied([{"slot": "Ring 2", "item": RING, "name": "Test Ring"}])
    calc_calls = []
    equip_calls = []

    def fake_calc(xml_text, want_groups=True):
        calc_calls.append((xml_text, want_groups))
        return {"dps": 100.0, "dot": 0.0, "ehp": 2000.0}

    def fail_get_base(*_args, **_kwargs):
        raise AssertionError("базовый расчёт уже есть, get_base не нужен")

    def fake_equip(xml_text, item_text, slot_name):
        equip_calls.append((xml_text, item_text, slot_name))
        return f"{xml_text}<!-- {item_text.splitlines()[1]} -->"

    monkeypatch.setattr(pobmod, "calc_xml", fake_calc)
    monkeypatch.setattr(pobmod, "equip", fake_equip)
    monkeypatch.setattr(pobmod, "get_base", fail_get_base)

    response = client.post(
        "/api/compare-items",
        json={"a": RING, "b": BETTER_RING, "slot": "Ring 1"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["pob"]["slot"] == "Ring 1"
    assert [want_groups for _xml, want_groups in calc_calls] == [True, False, False]
    assert [slot for _xml, _item, slot in equip_calls] == ["Ring 2", "Ring 1", "Ring 1"]


def test_compare_items_unknown_item_error(client):
    response = client.post("/api/compare-items", json={"a": "мусор", "b": "мусор"})

    assert response.status_code == 200
    assert response.json() == {"ok": False, "error": "не понял один из предметов"}


def test_compare_items_pob_error(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("нет PoB")

    monkeypatch.setattr(pobmod, "get_base", boom)

    response = client.post(
        "/api/compare-items", json={"a": RING, "b": BETTER_RING}
    )

    assert response.status_code == 200
    assert response.json() == {"ok": False, "error": "PoB: нет PoB"}


def test_history_contract(client):
    empty = client.get("/api/history")
    assert empty.status_code == 200
    assert empty.json() == {"ok": True, "items": []}

    historymod.add_entry("Первый билд", "/tmp/first.xml")
    historymod.add_entry("Второй билд", "/tmp/second.xml")

    response = client.get("/api/history")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert [item["title"] for item in body["items"]] == ["Второй билд", "Первый билд"]
    assert {"title", "path", "source", "added"} <= set(body["items"][0])


def test_import_by_path(client, frozen_build_path):
    response = client.post("/api/import", json={"path": str(frozen_build_path)})

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    copied = Path(body["path"])
    assert copied.parent == Path(paths.builds_dir())
    assert copied.name.startswith("build-")
    assert copied.read_text(encoding="utf-8") == frozen_build_path.read_text(encoding="utf-8-sig")
    assert body["title"] == "Witch · Blood Mage · 84 ур."
    assert body["entry"]["title"] == body["title"]
    assert body["entry"]["path"] == body["path"]
    assert body["entry"]["source"] == "import"
    assert body["entry"]["added"]
    assert body["build"] == {
        "class": "Witch",
        "ascendancy": "Blood Mage",
        "level": 84,
    }
    cfg = json.loads(Path(config.user_path()).read_text(encoding="utf-8-sig"))
    assert cfg["buildPath"] == body["path"]
    items = client.get("/api/history").json()["items"]
    assert items[0]["path"] == body["path"]


def test_import_by_code(client, frozen_build_path):
    xml_text = frozen_build_path.read_text(encoding="utf-8-sig")
    code = base64.b64encode(zlib.compress(xml_text.encode("utf-8"))).decode("ascii")

    response = client.post("/api/import", json={"code": code})

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["title"] == "Witch · Blood Mage · 84 ур."
    assert body["build"]["class"] == "Witch"
    copied = Path(body["path"])
    assert copied.exists()
    assert copied.read_text(encoding="utf-8") == xml_text
    cfg = json.loads(Path(config.user_path()).read_text(encoding="utf-8-sig"))
    assert cfg["buildPath"] == body["path"]


def test_import_invalid_input_returns_error(client, tmp_path):
    before = _state_snapshot()
    payloads = [
        {"path": str(tmp_path / "missing.xml")},
        {"code": "не-код"},
        {},
    ]

    for payload in payloads:
        response = client.post("/api/import", json=payload)
        assert response.status_code == 200
        assert response.json() == {"ok": False, "error": "не разобрал код или путь"}

    assert _state_snapshot() == before


def test_history_limited_to_12(client, frozen_build_path, tmp_path):
    base_xml = frozen_build_path.read_text(encoding="utf-8-sig")

    for i in range(13):
        path = tmp_path / f"build-{i}.xml"
        path.write_text(
            base_xml.replace('level="84"', f'level="{80 + i}"'), encoding="utf-8"
        )
        response = client.post("/api/import", json={"path": str(path)})
        assert response.status_code == 200
        assert response.json()["ok"] is True

    items = client.get("/api/history").json()["items"]

    assert len(items) == 12
    assert items[0]["title"] == "Witch · Blood Mage · 92 ур."
    assert items[-1]["title"] == "Witch · Blood Mage · 81 ур."
    assert all("80 ур." not in item["title"] for item in items)


def test_switch_contract_and_cache_reset(client, frozen_build_path, tmp_path, monkeypatch):
    path = tmp_path / "switched.xml"
    path.write_text(
        frozen_build_path.read_text(encoding="utf-8-sig").replace(
            'level="84"', 'level="90"'
        ),
        encoding="utf-8",
    )
    cleared = []
    monkeypatch.setattr(pobmod, "cache_clear", lambda: cleared.append("cache"))

    response = client.post("/api/switch", json={"path": str(path)})

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "title": "Witch · Blood Mage · 90 ур.",
        "path": str(path),
    }
    assert cleared == ["cache"]
    cfg = json.loads(Path(config.user_path()).read_text(encoding="utf-8-sig"))
    assert cfg["buildPath"] == str(path)
    items = client.get("/api/history").json()["items"]
    assert items[0]["path"] == str(path)
    assert items[0]["source"] == "switch"


def test_switch_invalid_path_or_xml(client, tmp_path):
    missing = client.post("/api/switch", json={"path": str(tmp_path / "missing.xml")})
    assert missing.status_code == 200
    assert missing.json() == {"ok": False, "error": "файл не найден"}

    broken = tmp_path / "broken.xml"
    broken.write_text("<not-a-build/>", encoding="utf-8")
    response = client.post("/api/switch", json={"path": str(broken)})
    assert response.status_code == 200
    assert response.json() == {
        "ok": False,
        "error": "PoB не разобрал XML: в XML нет узла Build",
    }


def test_reload_contract_and_cache_reset(client, monkeypatch):
    mainmod.ctx.cache.get_or_compute(("sentinel",), lambda: {"ok": True})
    cleared = []
    monkeypatch.setattr(pobmod, "cache_clear", lambda: cleared.append("cache"))

    response = client.post("/api/reload")

    assert response.status_code == 200
    assert response.json() == {"ok": True, "title": "Witch · Blood Mage · 84 ур."}
    assert mainmod.ctx.cache.peek(("sentinel",)) is None
    assert cleared == ["cache"]


@pytest.mark.usefixtures("no_build")
def test_reload_without_build_error(client):
    response = client.post("/api/reload")

    assert response.status_code == 200
    assert response.json() == {"ok": False, "error": "билд не загружен"}


def test_apply_contract_and_cache_reset(client):
    mainmod.ctx.cache.get_or_compute(("sentinel",), lambda: {"ok": True})

    response = client.post("/api/apply", json={"text": HELM})

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "slot": "Helmet",
        "name": "Test Helm",
        "count": 1,
    }
    assert mainmod.ctx.cache.peek(("sentinel",)) is None
    stored = json.loads(
        Path(paths.data_write("applied.json")).read_text(encoding="utf-8")
    )
    assert len(stored) == 1
    assert stored[0]["slot"] == "Helmet"
    assert stored[0]["name"] == "Test Helm"
    assert stored[0]["item"].startswith("Rarity: RARE")
    applied_body = client.get("/api/applied").json()
    assert applied_body["ok"] is True
    assert applied_body["count"] == 1
    assert [(item["slot"], item["name"]) for item in applied_body["items"]] == [
        ("Helmet", "Test Helm")
    ]


def test_apply_garbage_error(client):
    response = client.post("/api/apply", json={"text": "просто текст"})

    assert response.status_code == 200
    assert response.json() == {"ok": False, "error": "это не предмет"}
    assert appliedmod.load() == []


def test_applied_lists_entries(client):
    empty = client.get("/api/applied")
    assert empty.status_code == 200
    assert empty.json() == {"ok": True, "count": 0, "items": []}

    appliedmod.add("Helmet", HELM, "Test Helm")
    appliedmod.add("Ring 2", RING, "Test Ring")

    response = client.get("/api/applied")

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["count"] == 2
    assert [(item["slot"], item["name"]) for item in body["items"]] == [
        ("Helmet", "Test Helm"),
        ("Ring 2", "Test Ring"),
    ]


def test_unapply_removes_entry_by_slot_and_clears_caches(client, monkeypatch):
    appliedmod.add("Helmet", HELM, "Test Helm")
    appliedmod.add("Ring 2", RING, "Test Ring")
    mainmod.ctx.cache.get_or_compute(("sentinel",), lambda: {"ok": True})
    cleared = []
    monkeypatch.setattr(pobmod, "cache_clear", lambda: cleared.append("cache"))

    response = client.post("/api/unapply", json={"slot": "Ring 2"})

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "count": 1,
        "items": [{"slot": "Helmet", "item": HELM, "name": "Test Helm"}],
    }
    assert mainmod.ctx.cache.peek(("sentinel",)) is None
    assert cleared == ["cache"]
    assert appliedmod.load() == [{"slot": "Helmet", "item": HELM, "name": "Test Helm"}]


def test_unapply_without_slot_removes_all(client, monkeypatch):
    appliedmod.add("Helmet", HELM, "Test Helm")
    appliedmod.add("Ring 2", RING, "Test Ring")
    mainmod.ctx.cache.get_or_compute(("sentinel",), lambda: {"ok": True})
    cleared = []
    monkeypatch.setattr(pobmod, "cache_clear", lambda: cleared.append("cache"))

    response = client.post("/api/unapply", json={})

    assert response.status_code == 200
    assert response.json() == {"ok": True, "count": 0, "items": []}
    assert mainmod.ctx.cache.peek(("sentinel",)) is None
    assert cleared == ["cache"]
    assert appliedmod.load() == []


def test_unhandled_exception_returns_500_and_logs(client, monkeypatch):
    def boom(_text):
        raise RuntimeError("boom")

    monkeypatch.setattr(parser, "is_item_text", boom)

    response = client.post("/api/is-item", json={"text": RING})

    assert response.status_code == 500
    assert response.json() == {"ok": False, "error": "внутренняя ошибка: boom"}
    log = applog.tail()
    assert "запрос /api/is-item" in log
    assert "RuntimeError: boom" in log
    assert client.get("/api/status").status_code == 200


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/api/item", {}),
        ("/api/is-item", {}),
        ("/api/compare-items", {"a": RING}),
        ("/api/switch", {}),
        ("/api/apply", {}),
    ],
)
def test_missing_required_field_returns_422(client, path, payload):
    response = client.post(path, json=payload)

    assert response.status_code == 422
