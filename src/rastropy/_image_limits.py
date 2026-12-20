"""Accelerate Astropy display percentiles and ZScale sampling on image arrays."""

import hashlib
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from types import FunctionType

import astropy
import numpy as np
from astropy.visualization import interval

from . import _native, _zscale
from ._config import acceleration_enabled, record_dispatch

_BASE = interval.BaseInterval
_OWNER = interval.AsymmetricPercentileInterval
_CHILD = interval.PercentileInterval
_METHOD = _OWNER.get_limits
_PROCESS = _BASE._process_values
_OP = "visualization.AsymmetricPercentileInterval.get_limits"
_ACTIVE = ContextVar("rastropy_display_percentiles", default=None)
_NATIVE = getattr(_native, "image_limit_ranks", None)
_TYPES = {np.dtype(order + code): code for code in ("u1", "i2", "u2", "f4", "f8") for order in "<>"}
_DEFAULTS = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_ORIGINALS = [
    (o, k, getattr(o, k))
    for o, names in (
        (interval, ("np", "get_data_and_mask")),
        (np, ("asanyarray", "isfinite", "percentile", "true_divide")),
    )
    for k in names
]


def _standard():
    if astropy.__version__ != "7.2.4" or np.__version__ not in ("2.4.6", "2.5.5"):
        return False
    try:
        digest = hashlib.sha256(Path(interval.__file__).read_bytes()).hexdigest()
    except (OSError, TypeError, AttributeError):
        return False
    return (
        _NATIVE is not None
        and digest == "5f3e7775c5fb5ba56d7f7e1a0d03b45d6a1120ab0d1f9bdea5864c7edce200bd"
        and type(_METHOD) is FunctionType
        and _METHOD.__globals__ is vars(interval)
        and _METHOD.__qualname__ == "AsymmetricPercentileInterval.get_limits"
        and type(_PROCESS) is FunctionType
        and _PROCESS.__globals__ is vars(interval)
        and _PROCESS.__qualname__ == "BaseInterval._process_values"
    )


def _fast(self, values):
    if (type(self) is not _OWNER and type(self) is not _CHILD) or type(values) is not np.ndarray:
        return None
    state = vars(self)
    if (
        state.get("n_samples", False) is not None
        or "_process_values" in state
        or type(self)._process_values is not _PROCESS
        or values.ndim == 0
        or not 65536 <= values.size <= 1 << 28
        or not values.flags.c_contiguous
        or values.dtype.metadata is not None
        or any(getattr(o, k, None) is not f for o, k, f in _ORIGINALS)
        or getattr(_native, "image_limit_ranks", None) is not _NATIVE
        or np.geterr() != _DEFAULTS
        or np.geterrcall() is not None
        or not _native.short_stack_fp_supported()
    ):
        return None
    code = _TYPES.get(values.dtype)
    if code is None:
        return None
    percents = (state.get("lower_percentile"), state.get("upper_percentile"))
    for p in percents:
        if type(p) not in (int, float, np.float64) or not 0 <= p <= 100:
            return None
    # NumPy's tuple of percentiles uses strong binary64 promotion.
    q = np.true_divide(percents, 100)
    data = values.reshape(-1).view(np.uint8)
    little = values.dtype.byteorder == "<" or (values.dtype.byteorder == "=" and np.little_endian)
    result = _NATIVE(data, code, little, q.tolist())
    if result is None:
        return None
    count, brackets = result
    virtual = (count - 1) * q
    # NumPy uses -1 for both neighbors at the last sample. Keep its
    # interpolation and original subtraction dtype, even for signed i2.
    previous = np.where(virtual >= count - 1, -1, np.floor(virtual))
    bounds = np.asarray(brackets, dtype=code)
    from numpy.lib._function_base_impl import _lerp

    low, high = _lerp(bounds[::2], bounds[1::2], virtual - previous)
    return low, high


@contextmanager
def scope():
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or vars(_OWNER).get("get_limits") is not _METHOD
        or not _standard()
    ):
        yield
        return
    owner = object()

    @wraps(_METHOD)
    def get_limits(self, values):
        if (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and vars(_OWNER).get("get_limits") is get_limits
            and acceleration_enabled()
        ):
            result = _fast(self, values)
            if result is not None:
                record_dispatch(_OP, "rust")
                return result
            record_dispatch(_OP, "astropy", "reference")
        return _METHOD(self, values)

    token = _ACTIVE.set(owner)
    try:
        _OWNER.get_limits = get_limits
        with _zscale.scope(_ACTIVE, owner, _PROCESS):
            yield
    finally:
        _ACTIVE.reset(token)
        if vars(_OWNER).get("get_limits") is get_limits:
            _OWNER.get_limits = _METHOD
