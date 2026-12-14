import threading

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


def test_lru_entries_still_expire_after_ttl(clock):
    loader = Loader()
    cache = LoadingCache(loader, ttl_seconds=10, lru=True)
    assert cache.get("a") == 1
    clock.now += 6
    assert cache.get("a") == 1
    clock.now += 6
    assert cache.get("a") == 2


def test_clear(clock):
    loader = Loader()
    cache = LoadingCache(loader)
    cache.get("a")
    cache.clear()
    cache.get("a")
    assert len(loader.calls) == 2


def run_in_thread(func, *args):
    results = []
    thread = threading.Thread(target=lambda: results.append(func(*args)))
    thread.start()
    return thread, results


def test_slow_load_does_not_block_other_keys():
    fast_loaded = threading.Event()
    cache = LoadingCache(lambda key: fast_loaded.wait(5) if key == "slow" else key)

    thread, results = run_in_thread(cache.get, "slow")
    assert cache.get("fast") == "fast"
    fast_loaded.set()
    thread.join(5)
    assert results == [True]  # False if the wait timed out


def test_concurrent_gets_share_one_load():
    started, release = threading.Event(), threading.Event()
    calls = []

    def load(key):
        calls.append(key)
        started.set()
        release.wait(5)
        return key

    cache = LoadingCache(load)
    threads = [run_in_thread(cache.get, "a") for _ in range(3)]
    started.wait(5)
    release.set()
    for thread, results in threads:
        thread.join(5)
        assert results == ["a"]
    assert calls == ["a"]


def test_failed_loads_are_not_cached():
    outcomes = [RuntimeError("boom"), "value"]

    def load(key):
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    cache = LoadingCache(load)
    with pytest.raises(RuntimeError):
        cache.get("a")
    assert cache.get("a") == "value"


def test_clear_during_load_starts_a_new_load():
    started, release = [threading.Event(), threading.Event()], threading.Event()
    calls = []

    def load(key):
        calls.append(key)
        call = len(calls)
        started[call - 1].set()
        release.wait(5)
        return call

    cache = LoadingCache(load)
    before, before_results = run_in_thread(cache.get, "a")
    started[0].wait(5)
    cache.clear()
    after, after_results = run_in_thread(cache.get, "a")
    started[1].wait(5)
    release.set()
    before.join(5)
    after.join(5)
    assert (before_results, after_results) == ([1], [2])
    assert cache.get("a") == 2  # the value loaded before clear() was not stored


def test_max_size_must_be_positive():
    with pytest.raises(ValueError):
        LoadingCache(Loader(), max_size=0)
