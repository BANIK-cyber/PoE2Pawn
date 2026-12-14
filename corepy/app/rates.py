"""Курс Divine и лига из настроек пользователя."""
from ..market import rates as default_rates
from ..market import trade as default_trade
from ..store import config as default_config


class RatesService:
    """Единственное место чтения настроек для курса и лиги."""

    def __init__(self, *, config=default_config, rates=default_rates, trade=default_trade):
        self._config = config
        self._rates = rates
        self._trade = trade

    def divine_rate(self, cfg=None) -> float:
        """Сколько хаоса в одном Divine.

        Ручной divineRate из настроек важнее; если его нет — берём авто-курс
        (кэш 2 часа, при ошибке сети 0).
        """
        if cfg is None:
            cfg = self._config.load()
        try:
            value = float(cfg.get("divineRate") or 0)
        except (TypeError, ValueError):
            value = 0
        manual = value if value > 0 else None
        if manual is not None:
            return manual
        try:
            league = cfg.get("league") or self._trade.DEFAULT_LEAGUE
            return self._rates.get_rate(manual_rate=manual, league=league)
        except Exception:  # noqa: BLE001  (сеть подвела — курс недоступен, как раньше)
            return 0.0

    def league(self, cfg=None) -> str:
        if cfg is None:
            cfg = self._config.load()
        return cfg.get("league") or self._trade.DEFAULT_LEAGUE

    def status(self, cfg=None) -> dict:
        """Текущий курс для показа: без сети, только ручной курс или кэш.

        Ручной divineRate из настроек важнее кэша; остальное — состояние
        курса из домена. ``cfg`` можно передать, чтобы не читать настройки
        повторно и не обращаться к файлу.
        """
        if cfg is None:
            cfg = self._config.load()
        try:
            value = float(cfg.get("divineRate") or 0)
        except (TypeError, ValueError):
            value = 0
        manual = value if value > 0 else None
        return self._rates.status(manual_rate=manual)

    def rate_and_league(self, cfg=None) -> tuple[float, str]:
        if cfg is None:
            cfg = self._config.load()
        return self.divine_rate(cfg), self.league(cfg)
