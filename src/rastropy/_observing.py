"""Reuse exact ERFA date rows for original Astropy observing calculations."""

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType, FunctionType

import astropy
import erfa
import numpy as np

from . import _native
from ._config import acceleration_enabled, record_dispatch

_ACTIVE = ContextVar("rastropy_observing", default=None)
_INDEX = getattr(_native, "epoch_rows", None)
_FP = _native.short_stack_fp_supported
_NAMES = ("epv00", "pnm06a", "c2i06a", "moon98")
_CORE = erfa.core
_UFUNCS = erfa.ufunc
_ORIGINAL = {name: getattr(_CORE, name) for name in _NAMES}
_UFUNC = {name: getattr(_UFUNCS, name) for name in _NAMES}
_CHECK = _CORE.check_errwarn
_CODE = {k: getattr(f, "__code__", None) for k, f in _ORIGINAL.items()}
_CHECK_CODE = getattr(_CHECK, "__code__", None)
_TAKE = np.take
_CAT = np.concatenate
_ANY = np.any
_EMPTY = np.empty(0, dtype=np.float64)
_ERRORS = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
_LIMIT = 65536


def _ready():
    return (
        acceleration_enabled()
        and astropy.__version__ == "7.2.4"
        and erfa.__version__ == "2.0.1.5"
        and erfa.version.erfa_version == "2.0.1"
        and np.__version__ in ("2.4.6", "2.5.5")
        and type(_INDEX) is BuiltinFunctionType
        and _INDEX.__self__ is _native
        and _INDEX.__name__ == "epoch_rows"
        and getattr(_native, "epoch_rows", None) is _INDEX
        and getattr(_native, "short_stack_fp_supported", None) is _FP
        and _FP()
        and np.geterr() == _ERRORS
        and np.take is _TAKE
        and np.concatenate is _CAT
        and np.any is _ANY
        and erfa.core is _CORE
        and erfa.ufunc is _UFUNCS
        and _CORE.ufunc is _UFUNCS
        and _CORE.np is np
        and _CORE.check_errwarn is _CHECK
        and type(_CHECK) is FunctionType
        and _CHECK.__code__ is _CHECK_CODE
    )


def _standard(name, fn):
    return (
        getattr(_CORE, name, None) is fn
        and type(fn) is FunctionType
        and fn.__code__ is _CODE[name]
        and fn.__module__ == "erfa.core"
        and fn.__name__ == name
        and fn.__globals__ is vars(_CORE)
        and type(_UFUNC[name]) is np.ufunc
        and _UFUNC[name].__name__ == name
        and getattr(_UFUNCS, name, None) is _UFUNC[name]
    )


def _array(a):
    return (
        type(a) is np.ndarray
        and a.dtype == np.float64
        and a.dtype.metadata is None
        and a.flags.c_contiguous
        and a.flags.aligned
        and 1 <= a.ndim <= 3
        and 3 <= a.size <= 4194304
    )


def _evaluate(name, fn, a, b, cache, *, projected=False):
    # The first part and the fraction must match independently in the SAME
    # scale. Never reuse a position as a matrix, or a matrix of a different kind.
    shape = a.shape
    day, part = a.ravel(), b.ravel()
    old_day, old_part, old = cache.get(name, (_EMPTY, _EMPTY, ()))
    # Avoid scanning a large previous table on behalf of tiny grid requests.
    if old_day.size > max(1024, day.size * 8):
        old_day, old_part, old = _EMPTY, _EMPTY, ()
    plan = _INDEX(day, part, old_day, old_part)
    if plan is None:
        record_dispatch("observing." + name, "astropy", "date or capacity")
        return fn(a, b)

    first, labels = plan
    if first.size == day.size:
        # All cold. The real full result goes to the caller. Retain only
        # private copies, so even changes through a field view cannot leak in.
        result = fn(a, b)
        rows = result if name == "epv00" else (result,)
        packed = tuple(row.reshape((a.size, *row.shape[a.ndim :])).copy() for row in rows)
        new_day, new_part = day.copy(), part.copy()
        if projected:
            record_dispatch("observing." + name, "rust", "subset")
        else:
            record_dispatch("observing." + name, "astropy", "cold")
    elif first.size:
        new_day, new_part = day[first], part[first]
        compact = fn(new_day, new_part)
        packed = compact if name == "epv00" else (compact,)
        result = None
    else:
        # Keep a genuine ERFA call even for a completely warm batch. No
        # cached floating-point or errno state is loaded into a different invocation.
        fn(day[:1], part[:1])
        packed = old
        result = None

    if first.size:
        next_batch = (new_day, new_part, packed)
        if old:
            packed = tuple(_CAT((x, y)) for x, y in zip(old, packed, strict=True))
            if old_day.size + first.size <= _LIMIT:
                next_batch = (_CAT((old_day, new_day)), _CAT((old_part, new_part)), packed)
        # The union may exceed the retained budget. Expand against the
        # full temporary union this time, retaining just new keys next time.
        cache[name] = next_batch
    if result is not None:
        return result
    indices = labels.reshape(shape)
    gathered = tuple(_TAKE(row, indices, axis=0) for row in packed)
    record_dispatch("observing." + name, "rust", "subset" if first.size else "reuse")
    return gathered if name == "epv00" else gathered[0]


def _projected_epv(day, part, cache):
    """The Rust exposure map has already reduced the requested rows."""
    if cache is None or day.size < 3:
        record_dispatch("observing.epv00", "rust", "subset")
        return _ORIGINAL["epv00"](day, part)
    return _evaluate("epv00", _ORIGINAL["epv00"], day, part, cache, projected=True)


def _wrapper(name, fn, owner, cache):
    @wraps(fn)
    def call(*args, **kwargs):
        if (
            len(args) == 2
            and not kwargs
            and threading.current_thread() is threading.main_thread()
            and _ACTIVE.get() is owner
            and owner.get(name) is call
            and getattr(erfa, name, None) is call
            and _array(args[0])
            and _array(args[1])
            and args[0].shape == args[1].shape
            and _ready()
            and _standard(name, fn)
        ):
            return _evaluate(name, fn, *args, cache)
        return fn(*args, **kwargs)

    return call


@contextmanager
def scope():
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("observing acceleration requires the main thread")
    if (
        _ACTIVE.get() is not None
        or not _ready()
        or any(
            getattr(erfa, name, None) is not fn or not _standard(name, fn)
            for name, fn in _ORIGINAL.items()
        )
    ):
        yield
        return
    # These lazy guards capture original ERFA references at first import.
    # Load them before installing any wrappers, even if their public API is
    # first requested from within this scope.
    from . import _apparent, _bodies, _ephemeris, _precession_nutation  # noqa: F401
    from .time import _observer  # noqa: F401

    owner = {}
    cache = {}
    token = _ACTIVE.set(owner)
    try:
        for name, fn in _ORIGINAL.items():
            owner[name] = _wrapper(name, fn, owner, cache)
            setattr(erfa, name, owner[name])
        with _apparent.attach(owner, cache), _bodies.attach(owner):
            yield
    finally:
        try:
            for name, wrapped in owner.items():
                if getattr(erfa, name, None) is wrapped:
                    setattr(erfa, name, _ORIGINAL[name])
        finally:
            cache.clear()
            owner.clear()
            _ACTIVE.reset(token)
