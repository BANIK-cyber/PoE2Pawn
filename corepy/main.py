"""Точка сборки HTTP-приложения PoE2Pawn.

Здесь только создание FastAPI, стартовый лог, общий обработчик ошибок и
подключение роутеров из corepy.web; маршруты и бизнес-логика живут ниже.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .app.context import create_context
from .store import applog
from .web import (
    routes_build,
    routes_compare,
    routes_growth,
    routes_items,
    routes_overlay,
    routes_static,
    routes_system,
)


def create_app(ctx=None):
    """Создаёт приложение на готовом контексте сервисов или на новом."""
    context = ctx if ctx is not None else create_context()

    @asynccontextmanager
    async def lifespan(_app):
        # Стартовый лог не должен грузить Lua: путь PoB читается без движка.
        context.system.log_startup()
        yield

    app = FastAPI(title="PoE2Pawn core (python)", version="0.1", lifespan=lifespan)

    @app.exception_handler(Exception)
    async def _unhandled(request, exc):
        applog.log_exc(f"запрос {request.url.path}", exc)
        return JSONResponse({"ok": False, "error": f"внутренняя ошибка: {exc}"}, status_code=500)

    for builder in (
        routes_system.build_router,
        routes_overlay.build_router,
        routes_build.build_router,
        routes_items.build_router,
        routes_growth.build_router,
        routes_compare.build_router,
    ):
        app.include_router(builder(context))
    app.include_router(routes_static.build_router())
    app.state.ctx = context
    return app


app = create_app()
ctx = app.state.ctx
