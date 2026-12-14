"""Unit-тесты HeavyCache сценарного слоя app: без FastAPI, сети и реального PoB."""
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

# Кэш сценарного слоя.
from corepy.app.cache import HeavyCache


def test_get_or_compute_returns_cached_ok_value_without_recompute():
    cache = HeavyCache()
    calls = []

    def compute():
        calls.append(1)
        return {"ok": True, "value": 1}

    first = cache.get_or_compute(("dev", 1), compute)
    second = cache.get_or_compute(("dev", 1), compute)

    assert first == {"ok": True, "value": 1}
    assert second == first
    assert calls == [1]


def test_peek_and_get_return_cached_value_without_compute():
    cache = HeavyCache()
    calls = []

    def compute():
        calls.append(1)
        return {"ok": True, "value": 1}

    cache.get_or_compute(("dev",), compute)

    assert cache.peek(("dev",)) == {"ok": True, "value": 1}
    assert cache.get(("dev",)) == {"ok": True, "value": 1}
    assert calls == [1]


def test_peek_and_get_miss_return_none():
    cache = HeavyCache()

    assert cache.peek(("missing",)) is None
    assert cache.get(("missing",)) is None


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        "text",
        {},
        {"ok": False},
        {"value": 1},
    ],
)
def test_get_or_compute_does_not_cache_non_ok_result(value):
    cache = HeavyCache()
    calls = []

    def compute():
        calls.append(1)
        return value

    assert cache.get_or_compute("key", compute) == value
    assert cache.get_or_compute("key", compute) == value
    assert calls == [1, 1]
    assert cache.peek("key") is None


def test_get_or_compute_with_none_key_is_not_cached():
    cache = HeavyCache()
    calls = []

    def compute():
        calls.append(1)
        return {"ok": True}

    assert cache.get_or_compute(None, compute) == {"ok": True}
    assert cache.get_or_compute(None, compute) == {"ok": True}
    assert calls == [1, 1]
    assert cache.peek(None) is None


def test_get_or_compute_propagates_compute_error_and_does_not_cache():
    cache = HeavyCache()
    calls = []

    def boom():
        calls.append(1)
        raise RuntimeError("расчёт упал")

    with pytest.raises(RuntimeError, match="расчёт упал"):
        cache.get_or_compute("key", boom)

    assert cache.peek("key") is None
    assert cache.get_or_compute("key", lambda: {"ok": True}) == {"ok": True}
    assert calls == [1]


def test_cache_evicts_least_recently_used_after_limit():
    cache = HeavyCache(limit=2)
    cache.get_or_compute("a", lambda: {"ok": True, "name": "a"})
    cache.get_or_compute("b", lambda: {"ok": True, "name": "b"})
    assert cache.get("a") == {"ok": True, "name": "a"}

    cache.get_or_compute("c", lambda: {"ok": True, "name": "c"})

    assert cache.peek("a") == {"ok": True, "name": "a"}
    assert cache.peek("b") is None
    assert cache.peek("c") == {"ok": True, "name": "c"}


def test_peek_updates_lru_order():
    cache = HeavyCache(limit=2)
    cache.get_or_compute("a", lambda: {"ok": True, "name": "a"})
    cache.get_or_compute("b", lambda: {"ok": True, "name": "b"})
    assert cache.peek("a") == {"ok": True, "name": "a"}

    cache.get_or_compute("c", lambda: {"ok": True, "name": "c"})

    assert cache.peek("a") is not None
    assert cache.peek("b") is None
    assert cache.peek("c") is not None


def test_default_limit_keeps_32_entries_and_evicts_oldest():
    cache = HeavyCache()
    for index in range(33):
        cache.get_or_compute(index, lambda index=index: {"ok": True, "index": index})

    assert cache.peek(0) is None
    assert sum(cache.peek(index) is not None for index in range(1, 33)) == 32


def test_clear_removes_all_entries():
    cache = HeavyCache()
    cache.get_or_compute("a", lambda: {"ok": True})
    cache.get_or_compute("b", lambda: {"ok": True})

    cache.clear()

    assert cache.peek("a") is None
    assert cache.peek("b") is None
    cache.get_or_compute("a", lambda: {"ok": True, "again": True})
    assert cache.peek("a") == {"ok": True, "again": True}


def test_cache_is_thread_safe():
    cache = HeavyCache(limit=8)
    barrier = threading.Barrier(8)

    def worker(index):
        barrier.wait(timeout=5)
        for iteration in range(20):
            key = ("cache", index, iteration % 4)
            cache.get_or_compute(key, lambda: {"ok": True, "value": index})
            cache.peek(key)
            cache.get(key)
        return index

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(worker, index) for index in range(8)]
        results = [future.result(timeout=10) for future in futures]

    assert results == list(range(8))
    stored = [
        cache.peek(("cache", index, iteration))
        for index in range(8)
        for iteration in range(4)
    ]
    assert sum(value is not None for value in stored) == 8
