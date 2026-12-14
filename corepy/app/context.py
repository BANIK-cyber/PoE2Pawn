"""Корень сценарного слоя: собирает движок, кэш и сервисы."""
from dataclasses import dataclass

from ..engine import pob as pob_engine
from .cache import HeavyCache
from .rates import RatesService
from .session import BuildSession
from .settings import SettingsService


@dataclass
class AppContext:
    engine: object
    cache: HeavyCache
    session: BuildSession
    rates: RatesService
    settings: SettingsService


def create_context(*, engine=None, cache=None) -> AppContext:
    """Собирает контекст без загрузки Lua и чтения пользовательских файлов."""
    if engine is None:
        engine = pob_engine
    if cache is None:
        cache = HeavyCache()
    return AppContext(
        engine=engine,
        cache=cache,
        session=BuildSession(engine=engine, cache=cache),
        rates=RatesService(),
        settings=SettingsService(engine=engine),
    )
