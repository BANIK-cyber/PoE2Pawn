"""Маршруты сравнения: эталон и примерка изменений."""
from fastapi import APIRouter

from .schemas import CompareRequest, RefRequest, WhatIfRequest


def build_router(ctx) -> APIRouter:
    """Собирает маршруты сравнения поверх контекста приложения."""
    router = APIRouter()

    @router.post("/api/compare")
    def post_compare(req: CompareRequest):
        return ctx.comparison.compare(
            my_xml=req.my_xml, ref_xml=req.ref_xml, ref_code=req.ref_code
        )

    @router.post("/api/whatif")
    def post_whatif(req: WhatIfRequest):
        """Примерка изменений на копии XML: было → стало."""
        return ctx.comparison.whatif(req.changes)

    @router.post("/api/ref")
    def post_ref(req: RefRequest):
        return ctx.comparison.ref(path=req.path, code=req.code)

    return router
