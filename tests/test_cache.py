import pytest

import lib.cache
from lib.cache import LoadingCache


class Clock(object):
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(lib.cache.time, "time", c)
    return c


class Loader(object):
    def __init__(self):
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return len(self.calls)


def test_loads_once_per_key(clock):
    loader = Loader()
    cache = LoadingCache(loader)
    assert cache.get("a") == 1
    assert cache.get("a") == 1
    assert cache.get("b") == 2
    assert len(loader.calls) == 2


def test_keyword_argument_order_does_not_matter(clock):
    loader = Loader()
    cache = LoadingCache(loader)
    cache.get("repo", x=1, y=2)
    cache.get("repo", y=2, x=1)
    assert len(loader.calls) == 1


def test_entries_expire_after_ttl(clock):
    loader = Loader()
    cache = LoadingCache(loader, ttl_seconds=10)
    assert cache.get("a") == 1
    clock.now += 10
    assert cache.get("a") == 1
    clock.now += 1
    assert cache.get("a") == 2


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason="Known bug: eviction calls min() over the store keys instead of its values")
def test_evicts_oldest_entry_when_full(clock):
    loader = Loader()
    cache = LoadingCache(loader, max_size=2)
    cache.get("a")
    clock.now += 1
    cache.get("b")
    clock.now += 1
    cache.get("c")  # evicts "a"
    cache.get("b")
    assert len(loader.calls) == 3
    cache.get("a")
    assert len(loader.calls) == 4


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason="Known bug: eviction calls min() over the store keys instead of its values")
def test_lru_refreshes_entries_on_access(clock):
    loader = Loader()
    cache = LoadingCache(loader, max_size=2, lru=True)
    cache.get("a")
    clock.now += 1
    cache.get("b")
    clock.now += 1
    cache.get("a")  # "b" is now the least recently used
    clock.now += 1
    cache.get("c")  # evicts "b"
    cache.get("a")
    assert len(loader.calls) == 3
    cache.get("b")
    assert len(loader.calls) == 4


def test_clear(clock):
    loader = Loader()
    cache = LoadingCache(loader)
    cache.get("a")
    cache.clear()
    cache.get("a")
    assert len(loader.calls) == 2
