"""Delete-one estimates using the original Astropy summary and private Rust rows.

The bias, error and interval expressions follow astropy.stats.jackknife
(Astropy, BSD-3-Clause, see LICENSE). Never change jackknife_resampling.
"""

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy import stats as _stats
from astropy.stats import jackknife as _source

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

__all__ = list(_source.__all__)
_ORIGINAL = _source.jackknife_stats
_RESAMPLE = _source.jackknife_resampling
_KERNEL = getattr(_native, "jackknife_rows", None)
_OP = "stats.jackknife_stats"
_OWNER = ContextVar("jackknife_scope", default=None)
_ERRORS = dict(divide="warn", invalid="warn", under="ignore", over="warn")
_FUNCTIONS = {
    name: getattr(np, name)
    for name in (
        "mean",
        "average",
        "sum",
        "median",
        "std",
        "var",
        "apply_along_axis",
        "delete",
        "empty",
        "require",
        "sqrt",
        "array",
        "partition",
        "isfinite",
    )
}


def __getattr__(name):
    return getattr(_source, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_source)))


def _admit(data, statistic, level):
    return (
        acceleration_enabled()
        and type(data) is np.ndarray
        and data.ndim == 1
        and 2 <= data.size <= 2**24
        and data.dtype.kind in "fiu"
        and data.dtype.itemsize in ((4, 8) if data.dtype.kind == "f" else (1, 2, 4, 8))
        and data.dtype.metadata is None
        and type(level) in (float, np.float64, np.float32)
        and 0 < level < 1
        and any(statistic is f for f in (np.mean, np.average, np.sum, np.median, np.std, np.var))
        and (data.size <= 65536 or (statistic is not np.std and statistic is not np.var))
        and astropy.__version__ == "7.2.4"
        and np.__version__ == "2.5.5"
        and _KERNEL is not None
        and getattr(_native, "jackknife_rows", None) is _KERNEL
        and _source.jackknife_resampling is _RESAMPLE
        and _source.np is np
        and all(getattr(np, k, None) is v for k, v in _FUNCTIONS.items())
        and np.geterr() == _ERRORS
        and np.geterrcall() is None
        and np.getbufsize() == 8192
        and _native.short_stack_fp_supported()
    )


def _call(data, statistic, confidence_level):
    if _admit(data, statistic, confidence_level):
        variance = statistic is np.std or statistic is np.var
        # The original table is always native float64. The statistic on
        # the full sample, however, observes its original dtype and strides.
        if (
            data.dtype.kind == "f"
            and data.itemsize == 4
            and (not np.isfinite(data).all() or np.any(np.abs(data) > (1e14 if variance else 1e29)))
        ):
            record_dispatch(_OP, "astropy", "reference statistic")
            return _ORIGINAL(data, statistic, confidence_level)
        values = np.require(data, dtype=np.float64, requirements=["A", "C"])
        rows = _KERNEL(values, statistic is np.median, variance)
        if rows is not None:
            from scipy.special import erfinv

            n = data.shape[0]
            stat_data = statistic(data)
            if statistic is np.mean or statistic is np.average:
                rows /= n - 1
            elif statistic is np.std:
                np.sqrt(rows, out=rows)
            mean = np.mean(rows, axis=0)
            bias = (n - 1) * (mean - stat_data)
            error = np.sqrt((n - 1) * np.mean((rows - mean) * (rows - mean), axis=0))
            estimate = stat_data - bias
            z = np.sqrt(2.0) * erfinv(confidence_level)
            interval = estimate + z * np.array((-error, error))
            record_dispatch(_OP, "rust", statistic.__name__)
            return estimate, bias, error, interval
    record_dispatch(_OP, "astropy", "reference statistic")
    return _ORIGINAL(data, statistic, confidence_level)


@wraps(_ORIGINAL, assigned=("__doc__", "__annotations__"))
def jackknife_stats(data, statistic, confidence_level=0.95):
    return _call(data, statistic, confidence_level)


@contextmanager
def scope():
    """Route module lookups in the calling main-thread context."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("Jackknife acceleration requires the main thread")
    if (
        _OWNER.get() is not None
        or _stats.jackknife_stats is not _ORIGINAL
        or _source.jackknife_stats is not _ORIGINAL
    ):
        yield
        return
    owner = object()

    @wraps(_ORIGINAL)
    def scoped(data, statistic, confidence_level=0.95):
        if (
            _OWNER.get() is owner
            and threading.current_thread() is threading.main_thread()
            and _stats.jackknife_stats is scoped
            and _source.jackknife_stats is scoped
        ):
            return _call(data, statistic, confidence_level)
        return _ORIGINAL(data, statistic, confidence_level)

    token = _OWNER.set(owner)
    try:
        _stats.jackknife_stats = _source.jackknife_stats = scoped
        yield
    finally:
        if _source.jackknife_stats is scoped:
            _source.jackknife_stats = _ORIGINAL
        if _stats.jackknife_stats is scoped:
            _stats.jackknife_stats = _ORIGINAL
        _OWNER.reset(token)
