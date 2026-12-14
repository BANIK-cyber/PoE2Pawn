"""Unit-тесты AppContext/create_context: состав сервисов, общие зависимости, без Lua."""
import sys
from dataclasses import fields

import pytest

from corepy.app.cache import HeavyCache
from corepy.app.context import AppContext, create_context
from corepy.app.session import BuildSession

EXPECTED_FIELDS = {
    "engine",
    "cache",
    "session",
    "rates",
    "settings",
    "builds",
    "items",
    "overlay",
    "diagnostics",
    "plans",
    "comparison",
    "growth",
    "system",
}
SERVICE_SHARED_DEPENDENCIES = {
    "session": ("engine", "cache"),
    "settings": ("engine",),
    "builds": ("session",),
    "items": ("session", "engine"),
    "diagnostics": ("session", "cache", "engine"),
    "plans": ("session", "cache", "rates", "engine"),
    "comparison": ("session", "engine"),
    "growth": ("session", "cache", "rates", "engine"),
    "system": ("session", "cache", "engine"),
}


class FakeEngine:
    pass


class FakeCache:
    pass


def test_app_context_declares_all_service_fields():
    assert {field.name for field in fields(AppContext)} == EXPECTED_FIELDS


def test_create_context_returns_all_services_with_default_dependencies():
    ctx = create_context()

    assert isinstance(ctx, AppContext)
    for name in EXPECTED_FIELDS:
        assert getattr(ctx, name) is not None, name
    assert isinstance(ctx.cache, HeavyCache)
    assert isinstance(ctx.session, BuildSession)


def test_create_context_keeps_given_engine_and_cache():
    engine = FakeEngine()
    cache = FakeCache()

    ctx = create_context(engine=engine, cache=cache)

    assert ctx.engine is engine
    assert ctx.cache is cache


@pytest.mark.parametrize(
    ("service_name", "dependency_names"),
    SERVICE_SHARED_DEPENDENCIES.items(),
)
def test_context_services_share_engine_cache_session_and_rates(
    service_name,
    dependency_names,
):
    engine = FakeEngine()
    cache = FakeCache()
    ctx = create_context(engine=engine, cache=cache)
    shared = {
        "engine": ctx.engine,
        "cache": ctx.cache,
        "session": ctx.session,
        "rates": ctx.rates,
    }
    service = getattr(ctx, service_name)

    for dependency_name in dependency_names:
        dependency = shared[dependency_name]
        matching_attributes = [
            name for name, value in vars(service).items() if value is dependency
        ]
        assert matching_attributes, (
            f"{service_name} не использует общий {dependency_name}"
        )


def test_create_context_does_not_call_lua():
    fake_pob_calc = sys.modules["pob_calc"]
    calls_before = list(fake_pob_calc.calls)

    create_context()
    create_context(engine=FakeEngine(), cache=FakeCache())

    assert fake_pob_calc.calls == calls_before
