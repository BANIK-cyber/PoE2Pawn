"""Корень сценарного слоя: собирает движок, кэш и сервисы."""
from dataclasses import dataclass

from ..engine import pob as pob_engine
from .builds import BuildsService
from .cache import HeavyCache
from .items import ItemsService
from .overlay import OverlayService
from .rates import RatesService
from .session import BuildSession
from .settings import SettingsService


@dataclass
class AppContext:
    engine: object
    cache: HeavyCache
    session: BuildSession
    builds: BuildsService
    rates: RatesService
    settings: SettingsService
    items: ItemsService
    overlay: OverlayService


def create_context(*, engine=None, cache=None) -> AppContext:
    """Собирает контекст без загрузки Lua и чтения пользовательских файлов."""
    if engine is None:
        engine = pob_engine
    if cache is None:
        cache = HeavyCache()
    session = BuildSession(engine=engine, cache=cache)
    return AppContext(
        engine=engine,
        cache=cache,
        session=session,
        builds=BuildsService(session=session),
        rates=RatesService(),
        settings=SettingsService(engine=engine),
        items=ItemsService(session=session, engine=engine),
        overlay=OverlayService(),
    )
