"""Корень сценарного слоя: собирает движок, кэш и сервисы."""
from dataclasses import dataclass

from ..engine import pob as pob_engine
from .builds import BuildsService
from .cache import HeavyCache
from .comparison import ComparisonService
from .diagnostics import DiagnosticsService
from .growth import GrowthService
from .items import ItemsService
from .overlay import OverlayService
from .plans import PlanService
from .rates import RatesService
from .session import BuildSession
from .settings import SettingsService
from .system import SystemService


@dataclass
class AppContext:
    engine: object
    cache: HeavyCache
    session: BuildSession
    rates: RatesService
    settings: SettingsService
    builds: BuildsService
    items: ItemsService
    overlay: OverlayService
    diagnostics: DiagnosticsService
    plans: PlanService
    comparison: ComparisonService
    growth: GrowthService
    system: SystemService


def create_context(*, engine=None, cache=None) -> AppContext:
    """Собирает контекст без загрузки Lua и чтения пользовательских файлов."""
    if engine is None:
        engine = pob_engine
    if cache is None:
        cache = HeavyCache()
    session = BuildSession(engine=engine, cache=cache)
    rates = RatesService()
    return AppContext(
        engine=engine,
        cache=cache,
        session=session,
        rates=rates,
        settings=SettingsService(engine=engine),
        builds=BuildsService(session=session),
        items=ItemsService(session=session, engine=engine),
        overlay=OverlayService(),
        diagnostics=DiagnosticsService(session=session, cache=cache, engine=engine),
        plans=PlanService(session=session, cache=cache, rates=rates, engine=engine),
        comparison=ComparisonService(session=session, engine=engine),
        growth=GrowthService(session=session, cache=cache, rates=rates, engine=engine),
        system=SystemService(session=session, cache=cache, engine=engine),
    )
