"""Маршруты предметов: разбор, сравнение, применение и снятие."""
from fastapi import APIRouter

from .schemas import ApplyRequest, CompareItemsRequest, ItemRequest, UnapplyRequest


def build_router(ctx) -> APIRouter:
    """Собирает маршруты предметов поверх контекста приложения."""
    router = APIRouter()

    @router.post("/api/item")
    def item(req: ItemRequest):
        return ctx.items.item(req.text)

    @router.post("/api/is-item")
    def is_item(req: ItemRequest):
        return ctx.items.is_item(req.text)

    @router.post("/api/compare-items")
    def post_compare_items(req: CompareItemsRequest):
        return ctx.items.compare_items(req.a, req.b, req.slot)

    @router.get("/api/applied")
    def get_applied():
        return ctx.items.applied()

    @router.post("/api/apply")
    def post_apply(req: ApplyRequest):
        return ctx.items.apply(req.text, req.slot)

    @router.post("/api/unapply")
    def post_unapply(req: UnapplyRequest):
        return ctx.items.unapply(req.slot)

    return router
