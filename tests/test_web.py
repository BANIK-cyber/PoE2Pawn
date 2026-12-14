"""Тесты web-слоя П26: create_app, lifespan, инъекция контекста, схемы, статика."""
import inspect
import sys
from types import SimpleNamespace

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import BaseModel

import corepy.main as mainmod

SERVICE_METHODS = {
    "system": ("status", "debug_paths", "debug_pob", "log", "rebuild", "log_startup"),
    "settings": ("get", "update"),
    "overlay": ("launch", "state", "update"),
    "builds": ("build", "import_build", "history", "switch", "reload"),
    "items": ("item", "is_item", "compare_items", "applied", "apply", "unapply"),
    "diagnostics": ("advice", "analyze", "moves"),
    "plans": ("plan", "steps"),
    "growth": ("dev", "tree", "economy", "advisor", "doctor", "prices"),
    "rates": ("status",),
    "comparison": ("compare", "whatif", "ref"),
}

EXPECTED_SCHEMA_FIELDS = {
    "ItemRequest": {"text"},
    "RefRequest": {"code", "path"},
    "PriceRow": {"key", "cat", "stats"},
    "PricesRequest": {"rows"},
    "OverlayRequest": {"verdict", "label", "name", "reasons", "seconds"},
    "ImportRequest": {"code", "path"},
    "SwitchRequest": {"path"},
    "CompareItemsRequest": {"a", "b", "slot"},
    "OverlaySettings": {"enabled", "locked"},
    "ApplyRequest": {"slot", "text"},
    "UnapplyRequest": {"slot"},
    "SettingsRequest": {"pobPath", "league", "divineRate"},
    "WhatIfRequest": {"changes"},
    "CompareRequest": {"my_xml", "ref_xml", "ref_code"},
}

ROUTE_CASES = (
    ("GET", "/api/status", None, "system.status", {}),
    ("GET", "/api/debug-paths", None, "system.debug_paths", {}),
    ("GET", "/api/debug-pob", None, "system.debug_pob", {}),
    ("GET", "/api/settings", None, "settings.get", {}),
    (
        "POST",
        "/api/settings",
        {"pobPath": "/tmp/pob", "league": "Лига", "divineRate": 12.5},
        "settings.update",
        {
            "pob_path": "/tmp/pob",
            "league": "Лига",
            "divine_rate": 12.5,
            "pob_path_set": True,
        },
    ),
    ("GET", "/api/log", None, "system.log", {}),
    ("POST", "/api/rebuild", None, "system.rebuild", {}),
    (
        "POST",
        "/api/overlay",
        {
            "verdict": "yes",
            "label": "Кольцо",
            "name": "Test Ring",
            "reasons": ["r1"],
            "seconds": 12,
        },
        "overlay.launch",
        {
            "payload": {
                "verdict": "yes",
                "label": "Кольцо",
                "name": "Test Ring",
                "reasons": ["r1"],
                "seconds": 12,
            }
        },
    ),
    ("GET", "/api/overlay/settings", None, "overlay.state", {}),
    (
        "POST",
        "/api/overlay/settings",
        {"enabled": False, "locked": True},
        "overlay.update",
        {"enabled": False, "locked": True},
    ),
    ("GET", "/api/build", None, "builds.build", {}),
    ("GET", "/api/advice", None, "diagnostics.advice", {}),
    ("GET", "/api/plan", None, "plans.plan", {}),
    ("GET", "/api/analyze", None, "diagnostics.analyze", {}),
    ("GET", "/api/moves", None, "diagnostics.moves", {}),
    (
        "POST",
        "/api/import",
        {"code": "CODE", "path": "/tmp/build.xml"},
        "builds.import_build",
        {"code": "CODE", "path": "/tmp/build.xml"},
    ),
    ("GET", "/api/history", None, "builds.history", {}),
    (
        "POST",
        "/api/switch",
        {"path": "/tmp/build.xml"},
        "builds.switch",
        {"path": "/tmp/build.xml"},
    ),
    ("POST", "/api/reload", None, "builds.reload", {}),
    (
        "POST",
        "/api/item",
        {"text": "Rarity: RARE"},
        "items.item",
        {"text": "Rarity: RARE"},
    ),
    (
        "POST",
        "/api/is-item",
        {"text": "Rarity: RARE"},
        "items.is_item",
        {"text": "Rarity: RARE"},
    ),
    (
        "POST",
        "/api/compare-items",
        {"a": "A", "b": "B", "slot": "Ring 1"},
        "items.compare_items",
        {"a": "A", "b": "B", "slot": "Ring 1"},
    ),
    ("GET", "/api/applied", None, "items.applied", {}),
    (
        "POST",
        "/api/apply",
        {"text": "T", "slot": "Ring 1"},
        "items.apply",
        {"text": "T", "slot": "Ring 1"},
    ),
    (
        "POST",
        "/api/unapply",
        {"slot": "Ring 1"},
        "items.unapply",
        {"slot": "Ring 1"},
    ),
    ("GET", "/api/dev", None, "growth.dev", {}),
    ("GET", "/api/tree", None, "growth.tree", {}),
    ("GET", "/api/steps", None, "plans.steps", {}),
    ("GET", "/api/economy", None, "growth.economy", {}),
    ("GET", "/api/rates", None, "rates.status", {"cfg": None}),
    (
        "GET",
        "/api/advisor?budget=2.5&currency=chaos&mode=defense",
        None,
        "growth.advisor",
        {"budget": 2.5, "currency": "chaos", "mode": "defense"},
    ),
    (
        "GET",
        "/api/doctor?deep=1&budget=3.0",
        None,
        "growth.doctor",
        {"deep": 1, "budget": 3.0},
    ),
    (
        "POST",
        "/api/prices",
        {"rows": [{"key": "k", "cat": "c", "stats": [{"id": "x"}]}]},
        "growth.prices",
        {"rows": [{"key": "k", "cat": "c", "stats": [{"id": "x"}]}]},
    ),
    (
        "POST",
        "/api/compare",
        {"my_xml": "M", "ref_xml": "R", "ref_code": "C"},
        "comparison.compare",
        {"my_xml": "M", "ref_xml": "R", "ref_code": "C"},
    ),
    (
        "POST",
        "/api/whatif",
        {"changes": [{"slot": "Ring 1"}]},
        "comparison.whatif",
        {"changes": [{"slot": "Ring 1"}]},
    ),
    (
        "POST",
        "/api/ref",
        {"code": "CODE", "path": "/tmp/ref.xml"},
        "comparison.ref",
        {"path": "/tmp/ref.xml", "code": "CODE"},
    ),
)


class FakeEngine:
    """Движок, любое обращение к которому — ошибка."""

    def __init__(self):
        self.calls = []

    def available(self):
        self.calls.append("available")
        raise AssertionError("старт не должен проверять доступность движка")

    def prepare(self):
        self.calls.append("prepare")
        raise AssertionError("старт не должен готовить Lua")

    def ensure_ready(self):
        self.calls.append("ensure_ready")
        raise AssertionError("старт не должен загружать Lua")


class FakeContext:
    """Контекст с сервисами-шпионами: каждый вызов запоминается."""

    def __init__(self):
        self.calls = []
        self.engine = FakeEngine()
        for service_name, method_names in SERVICE_METHODS.items():
            service = SimpleNamespace()
            for method_name in method_names:
                setattr(service, method_name, self._recorder(service_name, method_name))
            setattr(self, service_name, service)

    def _recorder(self, service_name, method_name):
        def call(*args, **kwargs):
            name = f"{service_name}.{method_name}"
            self.calls.append((name, args, kwargs))
            if method_name == "log_startup":
                return None
            return {"ok": True, "service": name}

        return call

    def calls_to(self, name):
        return [call for call in self.calls if call[0] == name]


def _canonical_call(call_name, args, kwargs):
    service_name, method_name = call_name.split(".", 1)
    method = getattr(getattr(mainmod.ctx, service_name), method_name)
    bound = inspect.signature(method).bind(*args, **kwargs)
    bound.apply_defaults()
    return dict(bound.arguments)


@pytest.fixture(scope="module")
def web_stack():
    """Приложение с поддельным контекстом; клиенты создаются до сетевой заглушки."""
    ctx = FakeContext()
    app = mainmod.create_app(ctx)
    log_startup_before_client = len(ctx.calls_to("system.log_startup"))
    client = TestClient(app, raise_server_exceptions=False)
    with client:
        startup_log_startup = len(ctx.calls_to("system.log_startup"))
        engine_calls = list(ctx.engine.calls)
        fake_pob_calc = sys.modules["pob_calc"]
        lua_calls_before = list(fake_pob_calc.calls)
        with TestClient(mainmod.app) as default_client:
            yield SimpleNamespace(
                ctx=ctx,
                client=client,
                log_startup_before_client=log_startup_before_client,
                startup_log_startup=startup_log_startup,
                engine_calls=engine_calls,
                default_client=default_client,
                lua_calls_before=lua_calls_before,
            )


def test_create_app_uses_given_context_without_create_context(monkeypatch):
    fake = FakeContext()
    created = []

    def fail_create_context():
        created.append(True)
        raise AssertionError("create_context не должен вызываться при переданном ctx")

    monkeypatch.setattr(mainmod, "create_context", fail_create_context)

    app = mainmod.create_app(fake)

    assert app.state.ctx is fake
    assert created == []
    assert fake.calls == []


def test_create_app_without_ctx_creates_new_context(monkeypatch):
    fake = FakeContext()
    created = []

    def fake_create_context():
        created.append(True)
        return fake

    monkeypatch.setattr(mainmod, "create_context", fake_create_context)

    app = mainmod.create_app()

    assert created == [True]
    assert app.state.ctx is fake


def test_create_app_does_not_log_startup_before_lifespan(monkeypatch):
    fake = FakeContext()

    def fail_create_context():
        raise AssertionError("create_context не должен вызываться при переданном ctx")

    monkeypatch.setattr(mainmod, "create_context", fail_create_context)

    mainmod.create_app(fake)

    assert fake.calls_to("system.log_startup") == []


def test_lifespan_logs_startup_once_and_status_uses_injected_context(web_stack):
    assert web_stack.log_startup_before_client == 0
    assert web_stack.startup_log_startup == 1

    response = web_stack.client.get("/api/status")

    assert response.status_code == 200
    assert response.json() == {"ok": True, "service": "system.status"}


def test_lifespan_does_not_touch_engine_available_or_prepare(web_stack):
    assert web_stack.engine_calls == []
    assert web_stack.client.get("/api/status").status_code == 200


def test_default_app_startup_and_status_do_not_load_lua(web_stack):
    response = web_stack.default_client.get("/api/status")

    assert response.status_code == 200
    assert sys.modules["pob_calc"].calls == web_stack.lua_calls_before


def test_service_exception_returns_500_json_and_logs(monkeypatch, web_stack):
    logged = []

    def record(where, exc):
        logged.append((where, exc))

    def boom():
        raise RuntimeError("сервис упал")

    monkeypatch.setattr(web_stack.ctx.system, "status", boom)
    monkeypatch.setattr(mainmod.applog, "log_exc", record)

    response = web_stack.client.get("/api/status")

    assert response.status_code == 500
    assert response.json() == {
        "ok": False,
        "error": "внутренняя ошибка: сервис упал",
    }
    assert len(logged) == 1
    where, exc = logged[0]
    assert where == "запрос /api/status"
    assert isinstance(exc, RuntimeError)
    assert str(exc) == "сервис упал"


@pytest.mark.parametrize(
    ("method", "path", "payload", "call_name", "expected_arguments"),
    ROUTE_CASES,
    ids=[f"{case[0]} {case[1]}" for case in ROUTE_CASES],
)
def test_route_calls_service_through_context(
    web_stack,
    method,
    path,
    payload,
    call_name,
    expected_arguments,
):
    web_stack.ctx.calls.clear()

    response = web_stack.client.request(method, path, json=payload)

    assert response.status_code == 200
    assert response.json() == {"ok": True, "service": call_name}
    calls = web_stack.ctx.calls_to(call_name)
    assert len(calls) == 1
    _name, args, kwargs = calls[0]
    assert _canonical_call(call_name, args, kwargs) == expected_arguments


@pytest.mark.parametrize(
    ("payload", "expected_arguments"),
    [
        (
            {"league": "Лига"},
            {"pob_path": None, "league": "Лига", "divine_rate": None, "pob_path_set": False},
        ),
        (
            {"pobPath": None},
            {"pob_path": None, "league": None, "divine_rate": None, "pob_path_set": True},
        ),
    ],
    ids=["without-pob-path", "explicit-null-pob-path"],
)
def test_post_settings_reports_pob_path_presence_to_service(
    web_stack, payload, expected_arguments
):
    web_stack.ctx.calls.clear()

    response = web_stack.client.post("/api/settings", json=payload)

    assert response.status_code == 200
    assert response.json() == {"ok": True, "service": "settings.update"}
    calls = web_stack.ctx.calls_to("settings.update")
    assert len(calls) == 1
    _name, args, kwargs = calls[0]
    assert _canonical_call("settings.update", args, kwargs) == expected_arguments


def test_web_schemas_are_fourteen_request_models():
    from corepy.web import schemas

    models = {
        name: value
        for name, value in vars(schemas).items()
        if isinstance(value, type)
        and value is not BaseModel
        and issubclass(value, BaseModel)
        and value.__module__ == schemas.__name__
    }
    assert set(models) == set(EXPECTED_SCHEMA_FIELDS)
    assert len(models) == 14
    for name, fields in EXPECTED_SCHEMA_FIELDS.items():
        assert set(models[name].model_fields) == fields, name


def test_request_schema_defaults_stay_unchanged():
    from corepy.web import schemas

    assert schemas.OverlayRequest().model_dump() == {
        "verdict": "maybe",
        "label": "",
        "name": "",
        "reasons": [],
        "seconds": 9,
    }
    assert schemas.RefRequest().model_dump() == {"code": None, "path": None}
    assert schemas.SettingsRequest().model_dump() == {
        "pobPath": None,
        "league": None,
        "divineRate": None,
    }
    assert schemas.PriceRow(key="k", cat="c").model_dump() == {
        "key": "k",
        "cat": "c",
        "stats": [],
    }


def test_router_builders_return_api_routers_for_context_and_static():
    from corepy.web import (
        routes_build,
        routes_compare,
        routes_growth,
        routes_items,
        routes_overlay,
        routes_static,
        routes_system,
    )

    fake = FakeContext()
    for module in (
        routes_system,
        routes_overlay,
        routes_build,
        routes_items,
        routes_growth,
        routes_compare,
    ):
        parameters = inspect.signature(module.build_router).parameters
        assert "ctx" in parameters, module.__name__
        router = module.build_router(fake)
        assert isinstance(router, APIRouter)
        assert router.routes

    static_router = routes_static.build_router()
    assert isinstance(static_router, APIRouter)
    assert len(static_router.routes) == 5


def test_static_router_serves_ui_and_currency_icon_without_context(web_stack):
    client = web_stack.client

    index = client.get("/")
    assert index.status_code == 200
    assert index.headers["content-type"] == "text/html; charset=utf-8"
    assert "PoE2Pawn" in index.text

    script = client.get("/app.js")
    assert script.status_code == 200
    assert script.headers["content-type"] == "application/javascript; charset=utf-8"
    assert script.content

    module = client.get("/js/api.js")
    assert module.status_code == 200
    assert module.headers["content-type"] == "application/javascript; charset=utf-8"
    assert module.content

    styles = client.get("/styles.css")
    assert styles.status_code == 200
    assert styles.headers["content-type"] == "text/css; charset=utf-8"
    assert styles.content

    icon = client.get("/assets/currency/chaos.png")
    assert icon.status_code == 200
    assert icon.headers["content-type"] == "image/png"
    assert icon.content.startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.parametrize("name", ["no-such-icon.png", "chaos"])
def test_static_router_returns_404_json_for_bad_currency_icon(web_stack, name):
    response = web_stack.client.get(f"/assets/currency/{name}")

    assert response.status_code == 404
    assert response.json() == {"ok": False}


@pytest.mark.parametrize("path", ["/js/nope.js", "/js/..%5Capp.js"])
def test_static_router_returns_404_json_for_bad_js_module(web_stack, path):
    response = web_stack.client.get(path)

    assert response.status_code == 404
    assert response.json() == {"ok": False}
