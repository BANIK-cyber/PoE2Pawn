"""Маршруты оверлея: показ подсказки и его настройки."""
from fastapi import APIRouter

from .schemas import OverlayRequest, OverlaySettings


def build_router(ctx) -> APIRouter:
    """Собирает маршруты оверлея поверх контекста приложения."""
    router = APIRouter()

    @router.post("/api/overlay")
    def post_overlay(req: OverlayRequest):
        return ctx.overlay.launch({
            "verdict": req.verdict, "label": req.label, "name": req.name,
            "reasons": req.reasons, "seconds": req.seconds,
        })

    @router.get("/api/overlay/settings")
    def get_overlay_settings():
        return {"ok": True, **ctx.overlay.state()}

    @router.post("/api/overlay/settings")
    def set_overlay_settings(req: OverlaySettings):
        return {"ok": True, **ctx.overlay.update(enabled=req.enabled, locked=req.locked)}

    return router
