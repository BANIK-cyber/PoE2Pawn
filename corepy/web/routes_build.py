"""Маршруты билда: просмотр, импорт, переключение и перезагрузка."""
from fastapi import APIRouter

from .schemas import ImportRequest, SwitchRequest


def build_router(ctx) -> APIRouter:
    """Собирает маршруты билда поверх контекста приложения."""
    router = APIRouter()

    @router.get("/api/build")
    def get_build():
        return ctx.builds.build()

    @router.get("/api/advice")
    def get_advice():
        return ctx.diagnostics.advice()

    @router.get("/api/plan")
    def get_plan():
        return ctx.plans.plan()

    @router.get("/api/analyze")
    def get_analyze():
        return ctx.diagnostics.analyze()

    @router.get("/api/moves")
    def get_moves():
        """Что конкретно сделать: связка диагностики с измерениями."""
        return ctx.diagnostics.moves()

    @router.post("/api/import")
    def post_import(req: ImportRequest):
        return ctx.builds.import_build(code=req.code, path=req.path)

    @router.get("/api/history")
    def get_history():
        return ctx.builds.history()

    @router.post("/api/switch")
    def post_switch(req: SwitchRequest):
        return ctx.builds.switch(req.path)

    @router.post("/api/reload")
    def post_reload():
        """Перечитать билд с диска и сбросить кэши (как F5 в старом окне)."""
        return ctx.builds.reload()

    return router
