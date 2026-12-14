"""Маршруты развития: измерения, дерево, экономика, советы, курс (`/api/rates`) и цены."""
from fastapi import APIRouter

from .schemas import PricesRequest


def build_router(ctx) -> APIRouter:
    """Собирает маршруты развития поверх контекста приложения."""
    router = APIRouter()

    @router.get("/api/dev")
    def get_dev():
        return ctx.growth.dev()

    @router.get("/api/tree")
    def get_tree():
        return ctx.growth.tree()

    @router.get("/api/steps")
    def get_steps():
        """Пошаговый план: каждый шаг считается после применения предыдущих."""
        return ctx.plans.steps()

    @router.get("/api/economy")
    def get_economy():
        """Этап 3.1: сколько урона даёт апгрейд за свою цену."""
        return ctx.growth.economy()

    @router.get("/api/rates")
    def get_rates():
        """Текущий курс Divine из настроек или кэша, без запроса в сеть."""
        return {"ok": True, **ctx.rates.status()}

    @router.get("/api/advisor")
    def get_advisor(budget: float | None = None, currency: str = "divine", mode: str = "value"):
        """Этап 3.3: тройка лучших апгрейдов в рамках бюджета."""
        return ctx.growth.advisor(budget=budget, currency=currency, mode=mode)

    @router.get("/api/doctor")
    def get_doctor(deep: int = 0, budget: float = 1.0):
        """Build Doctor: сводка здоровья билда и три главных действия."""
        return ctx.growth.doctor(deep=deep, budget=budget)

    @router.post("/api/prices")
    def post_prices(req: PricesRequest):
        return ctx.growth.prices([row.model_dump() for row in req.rows])

    return router
