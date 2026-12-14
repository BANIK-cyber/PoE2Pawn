"""Системные маршруты: состояние, настройки, журнал и пересборка."""
from fastapi import APIRouter

from .schemas import SettingsRequest


def build_router(ctx) -> APIRouter:
    """Собирает маршруты системной группы поверх контекста приложения."""
    router = APIRouter()

    @router.get("/api/status")
    def status():
        return ctx.system.status()

    @router.get("/api/debug-paths")
    def debug_paths():
        return ctx.system.debug_paths()

    @router.get("/api/debug-pob")
    def debug_pob():
        return ctx.system.debug_pob()

    @router.get("/api/settings")
    def get_settings():
        return ctx.settings.get()

    @router.post("/api/settings")
    def post_settings(req: SettingsRequest):
        return ctx.settings.update(
            pob_path=req.pobPath,
            league=req.league,
            divine_rate=req.divineRate,
            pob_path_set="pobPath" in req.model_fields_set,
        )

    @router.get("/api/log")
    def get_log():
        return ctx.system.log()

    @router.post("/api/rebuild")
    def post_rebuild():
        return ctx.system.rebuild()

    return router
