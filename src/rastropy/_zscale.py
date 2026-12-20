"""Limit the temporary storage for ZScale without replacing Astropy's fit."""

import math
import threading
from contextlib import contextmanager
from functools import wraps
from types import FunctionType

import numpy as np
from astropy.utils.masked.core import MaskedNDArray
from astropy.visualization import interval

from . import _native
from ._config import acceleration_enabled, record_dispatch

_OWNER = interval.ZScaleInterval
_ORIGINAL = _OWNER.get_limits
_GATHER = getattr(_native, "zscale_sample", None)
_OP = "visualization.ZScaleInterval.get_limits"
_TYPES = {
    np.dtype(endian + code): code
    for code in ("i1", "u1", "i2", "u2", "i4", "u4", "i8", "u8", "f4", "f8")
    for endian in "<>"
}
_BINDINGS = tuple(
    (obj, key, getattr(obj, key))
    for obj, keys in (
        (interval, ("np", "get_data_and_mask", "ZScaleInterval")),
        (
            np,
            (
                "asanyarray",
                "ndarray",
                "frombuffer",
                "isfinite",
                "polyfit",
                "poly1d",
                "convolve",
                "median",
            ),
        ),
    )
    for key in keys
)
_DEFAULTS = dict(divide="warn", over="warn", under="ignore", invalid="warn")


def _sample(self, values, process):
    if type(self) is not _OWNER or (
        type(values) is not np.ndarray
        and type(values) is not np.ma.MaskedArray
        and type(values) is not MaskedNDArray
    ):
        return None
    state = vars(self)
    n = state.get("n_samples")
    if (
        type(n) is not int
        or not 1 <= n <= 65536
        or type(state.get("max_iterations")) is not int
        or type(state.get("min_npixels")) is not int
        or "_process_values" in state
        or _OWNER._process_values is not process
        or not 65536 <= values.size <= 1 << 30
        or not values.flags.c_contiguous
        or values.dtype.metadata is not None
        or getattr(_native, "zscale_sample", None) is not _GATHER
        or any(getattr(obj, key, None) is not func for obj, key, func in _BINDINGS)
        or np.geterr() != _DEFAULTS
        or np.geterrcall() is not None
        or not _native.short_stack_fp_supported()
    ):
        return None
    for key in ("contrast", "max_reject", "krej"):
        x = state.get(key)
        if type(x) is not int and (type(x) not in (float, np.float64) or not math.isfinite(x)):
            return None
    code = _TYPES.get(values.dtype)
    if code is None:
        return None
    data, mask = interval.get_data_and_mask(values)
    if type(data) is not np.ndarray or data.dtype != values.dtype or data.shape != values.shape:
        return None
    if not data.flags.c_contiguous:
        return None
    flags = None
    if mask is not None and mask is not np.ma.nomask:
        if (
            type(mask) is not np.ndarray
            or mask.dtype != np.bool_
            or mask.shape != data.shape
            or not mask.flags.c_contiguous
        ):
            return None
        flags = mask.reshape(-1).view("u1")
    little = data.dtype.byteorder == "<" or (data.dtype.byteorder == "=" and np.little_endian)
    payload = _GATHER(data.reshape(-1).view("u1"), code, little, n, flags)
    if payload is None:
        return None
    return np.frombuffer(payload, dtype=data.dtype)


@contextmanager
def scope(active, owner, process):
    """Share the image-limits owner and its Astropy module version checks."""
    if (
        _GATHER is None
        or type(_ORIGINAL) is not FunctionType
        or _ORIGINAL.__globals__ is not vars(interval)
        or _ORIGINAL.__qualname__ != "ZScaleInterval.get_limits"
        or vars(_OWNER).get("get_limits") is not _ORIGINAL
    ):
        yield
        return

    @wraps(_ORIGINAL)
    def get_limits(self, values):
        if (
            active.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and vars(_OWNER).get("get_limits") is get_limits
        ):
            samples = _sample(self, values, process)
            if samples is not None:
                # At most n_samples valid values remain. The original method
                # takes a fresh boolean-indexed copy, uses unit stride and
                # performs the sort and the entire rejection fit unchanged.
                record_dispatch(_OP, "rust", "sample")
                return _ORIGINAL(self, samples)
            record_dispatch(_OP, "astropy", "reference")
        return _ORIGINAL(self, values)

    try:
        _OWNER.get_limits = get_limits
        yield
    finally:
        if vars(_OWNER).get("get_limits") is get_limits:
            _OWNER.get_limits = _ORIGINAL
