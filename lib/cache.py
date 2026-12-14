import time
from threading import Event, Lock


class _CacheValue(object):
    __slots__ = ["_value", "_modified"]

    def __init__(self, value):
        self._value = value
        self._modified = time.time()

    @property
    def modified(self):
        return self._modified

    @property
    def value(self):
        return self._value

    def expired(self, ttl):
        return time.time() - self._modified > ttl

    def update(self):
        self._modified = time.time()


class _PendingLoad(object):
    """A load in progress, whose outcome is shared with the threads waiting for it"""
    __slots__ = ["_done", "_value", "_error"]

    def __init__(self):
        self._done = Event()
        self._value = None
        self._error = None

    def set(self, value=None, error=None):
        self._value = value
        self._error = error
        self._done.set()

    def get(self):
        self._done.wait()
        if self._error is not None:
            raise self._error
        return self._value


class _HashedTuple(tuple):
    __hash_value = None

    def __hash__(self):
        hash_value = self.__hash_value
        if hash_value is None:
            self.__hash_value = hash_value = super(_HashedTuple, self).__hash__()
        return hash_value

    def __getstate__(self):
        return {}


def _make_key(args, kwargs, typed, kwd_mark=(_HashedTuple,), fast_types=(int, str)):
    """
    Make a cache key from optionally typed positional and keyword arguments

    The key is constructed in a way that is flat as possible rather than
    as a nested structure that would take more memory.

    If there is only a single argument and its data type is known to cache
    its hash value, then that argument is returned without a wrapper.  This
    saves space and improves lookup speed.
    """
    key = args
    sorted_kwargs = tuple(sorted(kwargs.items()))
    if sorted_kwargs:
        key += kwd_mark + sorted_kwargs
    if typed:
        key += tuple(type(v) for v in args)
        if sorted_kwargs:
            key += tuple(type(v) for _, v in sorted_kwargs)
    elif len(key) == 1 and type(key[0]) in fast_types:
        return key[0]
    return _HashedTuple(key)


class LoadingCache(object):
    """
    Thread-safe cache which loads missing or expired values with func. Values are loaded outside the
    lock, so a slow load only blocks the callers asking for the same key, which share its outcome.
    Failed loads are not cached.
    """
    __slots__ = ["_func", "_store", "_pending", "_generation", "_ttl", "_max_size", "_typed", "_lru", "_lock"]

    def __init__(self, func, ttl_seconds=60 * 60, max_size=128, typed=False, lru=False):
        if max_size < 1:
            raise ValueError("max_size must be at least 1")
        self._func = func
        self._store = {}
        self._pending = {}
        self._generation = 0
        self._ttl = ttl_seconds
        self._max_size = max_size
        self._typed = typed
        self._lru = lru
        self._lock = Lock()

    def get(self, *args, **kwargs):
        key = _make_key(args, kwargs, self._typed)
        with self._lock:
            cache_entry = self._store.get(key)  # type: _CacheValue
            if cache_entry is not None and not cache_entry.expired(self._ttl):
                if self._lru:
                    cache_entry.update()
                return cache_entry.value
            pending = self._pending.get(key)
            loading = pending is None
            if loading:
                pending = self._pending[key] = _PendingLoad()
            generation = self._generation

        if not loading:
            return pending.get()

        try:
            value = self._func(*args, **kwargs)
        except BaseException as e:
            self._finish_load(key, pending, generation, error=e)
            raise
        self._finish_load(key, pending, generation, value=value)
        return value

    def _finish_load(self, key, pending, generation, value=None, error=None):
        with self._lock:
            if self._pending.get(key) is pending:
                del self._pending[key]
            # A value loaded before a clear() may be stale, so it is returned but not stored
            if error is None and generation == self._generation:
                self._put(key, value)
        pending.set(value, error)

    def _put(self, key, value):
        if key not in self._store and len(self._store) >= self._max_size:
            min_key = min(self._store, key=lambda k: self._store[k].modified)
            del self._store[min_key]
        self._store[key] = _CacheValue(value)

    def clear(self):
        with self._lock:
            self._store.clear()
            # Loads in progress may be stale: callers from now on start new ones
            self._pending.clear()
            self._generation += 1
