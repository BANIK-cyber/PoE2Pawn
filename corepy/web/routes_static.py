"""Статические файлы интерфейса: HTML, JS, CSS и иконки валюты."""
import os

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse

from ..store import paths


def build_router() -> APIRouter:
    """Собирает маршруты статики; контекст сервисов им не нужен."""
    router = APIRouter()

    @router.get("/")
    def index():
        return FileResponse(paths.ui_file("index.html"), media_type="text/html; charset=utf-8")

    @router.get("/app.js")
    def app_js():
        return FileResponse(paths.ui_file("app.js"), media_type="application/javascript; charset=utf-8")

    @router.get("/styles.css")
    def styles():
        return FileResponse(paths.ui_file("styles.css"), media_type="text/css; charset=utf-8")

    @router.get("/assets/currency/{name}")
    def currency_icon(name: str):
        safe = os.path.basename(name)
        if not safe.endswith(".png"):
            return JSONResponse({"ok": False}, status_code=404)
        path = paths.asset("currency", safe)
        if not os.path.exists(path):
            return JSONResponse({"ok": False}, status_code=404)
        return FileResponse(path, media_type="image/png")

    return router
