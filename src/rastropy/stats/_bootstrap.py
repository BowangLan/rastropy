"""Batched Astropy resampling for the standard NumPy legacy generator."""

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy import stats as _stats
from astropy.stats import funcs as _source

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_ORIGINAL = _source.bootstrap
_KERNEL = getattr(_native, "bootstrap_rows", None)
_OWNER = ContextVar("bootstrap_scope", default=None)
_OP = "stats.bootstrap"
_MAX_BLOCK = 1 << 19
_RANDINT = np.random.randint
_GET_BIT_GENERATOR = np.random.get_bit_generator
_REDUCERS = ("mean", "sum", "median", "var", "std")
_FUNCTIONS = {
    name: getattr(np, name)
    for name in (*_REDUCERS, "empty", "require", "partition", "sqrt", "isfinite", "abs", "random")
}
_ERRORS = dict(divide="warn", invalid="warn", under="ignore", over="warn")


def _prepare(data, bootnum, samples, bootfunc):
    if not (
        type(data) is np.ndarray
        and data.ndim == 1
        and 1 <= data.size <= 2**24
        and data.dtype.metadata is None
        and (data.dtype.kind in "iu" or data.dtype.kind == "f" and data.itemsize in (4, 8))
        and type(bootnum) is int
        and 32 <= bootnum <= 2**24
        and (samples is None or type(samples) is int)
        and acceleration_enabled()
        and threading.current_thread() is threading.main_thread()
        and _KERNEL is not None
        and getattr(_native, "bootstrap_rows", None) is _KERNEL
        and astropy.__version__ == "7.2.4"
        and np.__version__ == "2.5.5"
        and _source.np is np
        and all(getattr(np, k, None) is v for k, v in _FUNCTIONS.items())
        and np.random.randint is _RANDINT
        and getattr(_RANDINT, "__self__", None) is np.random.mtrand._rand
        and np.random.get_bit_generator is _GET_BIT_GENERATOR
        and type(_GET_BIT_GENERATOR()) is np.random.MT19937
        and np.geterr() == _ERRORS
        and np.geterrcall() is None
        and np.getbufsize() == 8192
        and _native.short_stack_fp_supported()
    ):
        return None
    width = data.size if samples is None else samples
    if not 1 <= width <= 65536:
        return None
    name = "raw"
    if bootfunc is not None:
        name = next((k for k in _REDUCERS if bootfunc is _FUNCTIONS[k]), None)
        if name is None:
            return None
        # Astropy passes the *original* dtype to each reducer.
        if data.dtype.kind == "f":
            if data.itemsize != 8:
                return None
        # A sum of at most 65536 such integers has magnitude below 2**48.
        # Every intermediate is exact in both float64 and the widened
        # integer accumulator. This includes default NumPy integer arrays.
        elif data.itemsize > 4 and (int(data.min()) < -(2**31) or int(data.max()) >= 2**32):
            return None
    elif width * bootnum > 2**26:
        return None
    if data.dtype.kind == "f" and (
        not np.isfinite(data).all() or (name != "raw" and (np.abs(data) > 1e100).any())
    ):
        return None
    return np.require(data, dtype=np.float64, requirements=["A", "C"]), width, name


@wraps(_ORIGINAL, assigned=("__doc__", "__annotations__"))
def bootstrap(data, bootnum=100, samples=None, bootfunc=None):
    prepared = _prepare(data, bootnum, samples, bootfunc)
    if prepared is None:
        record_dispatch(_OP, "astropy", "reference bootstrap")
        return _ORIGINAL(data, bootnum, samples, bootfunc)

    values, width, name = prepared
    shape = (bootnum, width) if name == "raw" else (bootnum,)
    result = np.empty(shape)
    step = _MAX_BLOCK // width
    # The default int64 randint fill consumes one continuous MT19937 stream.
    # Never retry with Astropy once any of that stream has been consumed.
    for start in range(0, bootnum, step):
        out = result[start : start + step]
        draws = _RANDINT(low=0, high=values.size, size=len(out) * width)
        out.reshape(-1)[:] = _KERNEL(values, draws, width, name)
    record_dispatch(_OP, "rust", name)
    return result


@contextmanager
def scope():
    """Intercept Astropy module lookups only in the owning main-thread context."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("Bootstrap acceleration requires the main thread")
    if (
        _OWNER.get() is not None
        or _stats.bootstrap is not _ORIGINAL
        or _source.bootstrap is not _ORIGINAL
    ):
        yield
        return
    owner = object()

    @wraps(_ORIGINAL)
    def scoped(*args, **kwargs):
        if (
            _OWNER.get() is owner
            and threading.current_thread() is threading.main_thread()
            and _stats.bootstrap is scoped
            and _source.bootstrap is scoped
        ):
            return bootstrap(*args, **kwargs)
        return _ORIGINAL(*args, **kwargs)

    token = _OWNER.set(owner)
    try:
        _stats.bootstrap = _source.bootstrap = scoped
        yield
    finally:
        if _source.bootstrap is scoped:
            _source.bootstrap = _ORIGINAL
        if _stats.bootstrap is scoped:
            _stats.bootstrap = _ORIGINAL
        _OWNER.reset(token)
