"""Reversible acceleration of the original Astropy box least squares periodogram."""

import functools
import os
import threading
from contextvars import ContextVar
from types import BuiltinFunctionType

import numpy as np
from astropy.timeseries.periodograms.bls import _impl, methods

from . import _native
from ._config import detailed_dispatch, record_dispatch
from ._timeseries_checks import arm_bls_issue, runtime_issue

_CONTEXT = ContextVar("rastropy_bls", default=None)
_ACTIVE = None
_ORIGINAL = _impl.bls_impl
_KERNEL = getattr(_native, "bls_likelihood", None)
_CHUNK = 100_000  # Maximum number of periods in one Rust search.


def _input_issue(args):
    if len(args) != 7 or type(args[6]) is not bool or type(args[5]) is not int:
        return "unsupported call to the internal Astropy BLS kernel"
    if not 1 <= args[5] <= 64:
        return "oversample must be between 1 and 64"
    fields = ("times", "values", "inverse variances", "periods", "durations")
    for name, a in zip(fields, args[:5], strict=True):
        if (
            type(a) is not np.ndarray
            or a.ndim != 1
            or a.dtype != np.dtype("float64")
            or a.dtype.metadata is not None
        ):
            return f"prepared {name} must be a plain one-dimensional float64 array"
        if not a.flags.c_contiguous or not a.flags.aligned:
            return f"prepared {name} must be contiguous and aligned"
    t, y, weights, periods, durations = args[:5]
    if not 32 <= len(t) <= 2_000_000:
        return "BLS requires 32 to 2,000,000 observations"
    if not len(t) == len(y) == len(weights):
        return "observations and inverse variances must match the times"
    if not 8 <= len(periods) <= np.iinfo(np.intc).max:
        return "BLS requires at least 8 periods and a count that fits a C int"
    if not 1 <= len(durations) <= 32:
        return "BLS requires 1 to 32 durations"
    return None


def _search(kernel, args, limit):
    periods = args[3]
    if len(periods) <= _CHUNK:
        answer = kernel(*args, limit, True)
        if answer is None:
            return None
        values, used = answer
        return tuple(a.copy() for a in values), used

    # Astropy's Cython implementation returns seven independent empty_like
    # arrays. Fill them in place so only one native block is needed at a time.
    # Snapshot shared inputs before the first GIL release.
    t, y, weights, periods, durations = (a.copy() for a in args[:5])
    result = tuple(np.empty_like(periods) for _ in range(7))
    used = 0
    for start in range(0, len(periods), _CHUNK):
        block = slice(start, start + _CHUNK)
        answer = kernel(t, y, weights, periods[block], durations, *args[5:], limit, True)
        if answer is None:
            return None  # Discard the partial result before calling Astropy.
        values, workers = answer
        used = max(used, workers)
        for dest, source in zip(result, values, strict=True):
            dest[block] = source
        del answer, values, source
    return result, used


class _TransitSearch:
    """Single-use scope. Context copies inherit the opt-in until the owner exits."""

    def __init__(self, workers=None):
        if workers is not None and (type(workers) is not int or not 1 <= workers <= 8):
            raise ValueError("workers must be None or an integer between 1 and 8")
        self.workers = workers
        self.last_workers = 0
        self.used = self.restored = False
        self.accepted = self.declined = 0

    def __enter__(self):
        global _ACTIVE
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("transit search requires main-thread entry")
        if self.used or _ACTIVE is not None:
            raise RuntimeError("nested or reused transit search scope")
        if (
            methods.bls_impl is not _ORIGINAL
            or _impl.bls_impl is not _ORIGINAL
            or getattr(_ORIGINAL, "__module__", None) != _impl.__name__
            or getattr(_ORIGINAL, "__name__", None) != "bls_impl"
        ):
            raise RuntimeError("Astropy BLS binding has changed")
        self.used = True
        original = _ORIGINAL
        kernel = _KERNEL
        limit = self.workers
        if limit is None:
            limit = 8
            for name in ("OMP_NUM_THREADS", "RAYON_NUM_THREADS"):
                value = os.environ.get(name, "").split(",")[0].strip()
                if value and value.isascii() and value.isdecimal() and len(value) < 10:
                    if int(value) > 0:
                        limit = min(limit, int(value))

        @functools.wraps(original)
        def wrapper(*args, **kwargs):
            if (
                _ACTIVE is not self
                or _CONTEXT.get() is not self
                or threading.current_thread() is not threading.main_thread()
            ):
                return original(*args, **kwargs)
            reason = "unexpected keywords for internal BLS" if kwargs else runtime_issue()
            if reason is None and not (
                type(kernel) is BuiltinFunctionType
                and kernel.__self__ is _native
                and kernel.__name__ == "bls_likelihood"
                and getattr(_native, "bls_likelihood", None) is kernel
                and _impl.bls_impl is original
                and methods.bls_impl is wrapper
            ):
                reason = "BLS kernel or Astropy bindings changed"
            if reason is None:
                reason = arm_bls_issue(_native, _impl)
            if reason is None:
                reason = _input_issue(args)
            if reason is None:
                answer = _search(kernel, args, limit)
                if answer is not None:
                    result, used = answer
                    self.accepted += 1
                    self.last_workers = used
                    reason = "fast likelihood grid" if args[6] else "fast snr grid"
                    record_dispatch("BoxLeastSquares.power", "rust", reason)
                    return result
                reason = "BLS numeric, floating-point or phase-grid limit"
            self.last_workers = 0
            self.declined += 1
            if not detailed_dispatch():
                reason = "reference BLS"
            record_dispatch("BoxLeastSquares.power", "astropy", reason)
            return original(*args, **kwargs)

        self._wrapper = wrapper
        self._original = original
        self._token = _CONTEXT.set(self)
        _ACTIVE = self
        methods.bls_impl = wrapper
        return self

    def __exit__(self, exc_type, exc, traceback):
        global _ACTIVE
        if _ACTIVE is not self or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("transit search scope owner mismatch")
        # Reset first. A foreign Context cannot consume the owner's token.
        _CONTEXT.reset(self._token)
        _ACTIVE = None
        if methods.bls_impl is not self._wrapper:
            raise RuntimeError("refusing to overwrite a replacement BLS binding")
        methods.bls_impl = self._original
        self.restored = True
