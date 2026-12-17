"""Skip lexsort only when Astropy's exact two sorting keys are already ordered."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType

import astropy
import numpy as np
from astropy.time import Time
from astropy.time.core import TimeBase

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_ORIGINAL = TimeBase.argsort
_SORT = np.lexsort
_RANGE = np.arange
_ORDERED = getattr(_native, "time_index_ordered", None)
_OWNER = ContextVar("rastropy_time_order", default=None)
_MIN = 4096


def _ready():
    return (
        threading.current_thread() is threading.main_thread()
        and acceleration_enabled()
        and astropy.__version__ == "7.2.4"
        and sys.byteorder == "little"
        and TimeBase.argsort is _ORIGINAL
        and np.lexsort is _SORT
        and np.arange is _RANGE
        and type(_ORDERED) is BuiltinFunctionType
        and _ORDERED.__self__ is _native
        and _ORDERED.__name__ == "time_index_ordered"
        and getattr(_native, "time_index_ordered", None) is _ORDERED
    )


def permutation(obj, axis):
    if axis is not None and (type(axis) is not int or axis not in (0, -1)):
        return None
    if not _ready():
        return None
    if Time.argsort is not _ORIGINAL and Time.argsort is not _OWNER.get():
        return None

    from rastropy.table._time_lookup import _parts
    from rastropy.table._time_lookup import _ready as lookup_ready

    parts = _parts(obj, type(obj), 1)
    if parts is None or len(parts[1]) < _MIN or not lookup_ready(type(obj)):
        return None
    _, days, fractions = parts
    if not _ORDERED(days, fractions):
        return None
    # Match lexsort's owning, writable, native-width integer permutation.
    result = _RANGE(len(days), dtype=np.intp)
    record_dispatch("time.argsort", "rust", "already ordered")
    return result


@contextmanager
def scope():
    """Guard Time.argsort and restore the inherited method on scope exit."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("time order requires the main thread")
    if not _ready() or _OWNER.get() is not None or "argsort" in vars(Time):
        yield
        return
    active = True

    @wraps(_ORIGINAL)
    def argsort(self, axis=-1, kind="stable"):
        if active and type(self) is Time and _OWNER.get() is argsort and Time.argsort is argsort:
            result = permutation(self, axis)
            if result is not None:
                return result
        return _ORIGINAL(self, axis, kind)

    token = _OWNER.set(argsort)
    try:
        Time.argsort = argsort
        yield
    finally:
        active = False
        if Time.argsort is argsort:
            del Time.argsort
        _OWNER.reset(token)
