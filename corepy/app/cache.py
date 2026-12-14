"""Потокобезопасный кэш успешных тяжёлых расчётов."""
import threading
from collections import OrderedDict


class HeavyCache:
    """LRU-кэш словарей-результатов, где успех помечен ключом ``ok``."""

    def __init__(self, limit: int = 32):
        self._limit = limit
        self._lock = threading.RLock()
        self._items: OrderedDict = OrderedDict()

    def peek(self, key):
        """Возвращает закэшированное значение или None, не вычисляя его."""
        with self._lock:
            if key is None or key not in self._items:
                return None
            self._items.move_to_end(key)
            return self._items[key]

    def get(self, key):
        """То же, что peek: значение из кэша или None."""
        return self.peek(key)

    def get_or_compute(self, key, compute):
        """Берёт значение из кэша, иначе вычисляет и кэширует только успешное."""
        if key is not None:
            cached = self.peek(key)
            if cached is not None:
                return cached
        value = compute()
        if key is not None and isinstance(value, dict) and value.get("ok"):
            with self._lock:
                self._items[key] = value
                self._items.move_to_end(key)
                while len(self._items) > self._limit:
                    self._items.popitem(last=False)
        return value

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
