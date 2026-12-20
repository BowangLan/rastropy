"""Copy standard WCS component trees without replacing Python's frame dispatch."""

import copy
import copyreg
from abc import ABCMeta
from contextlib import nullcontext
from types import BuiltinFunctionType, FunctionType

import numpy as np
from astropy import units as u
from astropy.coordinates import FK5
from astropy.time import Time
from astropy.time.formats import TimeJulianEpoch

from . import _frame_copy as bridge
from . import _native
from ._config import record_dispatch

_KERNEL = getattr(_native, "wcs_components_copy", None)
_FRAMES = bridge._FRAMES
_UNITS = (u.Unit, u.CompositeUnit, u.IrreducibleUnit, u.PrefixUnit)
_KINDS = (_FRAMES, _UNITS, FunctionType, ABCMeta, object.__new__)
_ATOMS = (int, bool, float, FunctionType, type)
_SLOTNAMES = copyreg._slotnames
_RECORD = "wcs.deepcopy", "rust", "celestial components"


_EPOCH_COPY = Time.__deepcopy__
_TIME_COPY = Time.copy
_TIME_APPLY = Time._apply


def _epoch(value):
    """Copy a plain scalar FK5 epoch with the original astropy.time method."""
    if (
        type(value) is not Time
        or Time in bridge._DISPATCH
        or Time.__deepcopy__ is not _EPOCH_COPY
        or Time.copy is not _TIME_COPY
        or Time._apply is not _TIME_APPLY
        or Time.__getattribute__ is not object.__getattribute__
        or Time.FORMATS.get("jyear") is not TimeJulianEpoch
    ):
        return None
    state = vars(value)
    if (
        not all(type(k) is str for k in state)
        or state.keys() - {"_location", "_format", "_time", "SCALES", "cache"}
        or state.get("_location") is not None
        or type(state.get("_format")) is not str
        or state["_format"] != "jyear"
        or type(state.get("_time")) is not TimeJulianEpoch
    ):
        return None
    raw = vars(state["_time"])
    if (
        not all(type(k) is str for k in raw)
        or raw.keys() != {"_scale", "_precision", "_in_subfmt", "_out_subfmt", "_jd1", "_jd2"}
        or any(type(raw[k]) is not str for k in ("_scale", "_in_subfmt", "_out_subfmt"))
        or type(raw["_precision"]) is not int
        or any(
            type(a) is not np.ndarray or a.shape or a.dtype != np.float64
            for a in (raw["_jd1"], raw["_jd2"])
        )
    ):
        return None
    # Time.__deepcopy__ ignores memo and delegates to copy(). Rust reserves
    # the memo entry before this call and updates both copies of the frame state.
    return _EPOCH_COPY(value, {})


_AXIS_KINDS = ((*_FRAMES, FK5), *_KINDS[1:], FK5, Time, _epoch)


def _intact(frames=_FRAMES):
    table = bridge._DISPATCH
    return (
        type(_KERNEL) is BuiltinFunctionType
        and getattr(_native, "wcs_components_copy", None) is _KERNEL
        and copy.dispatch_table is copyreg.dispatch_table
        and copyreg._slotnames is _SLOTNAMES
        and all(table.get(t) is bridge._ATOMIC for t in _ATOMS)
        and all(t not in table and t not in copy.dispatch_table for t in (*frames, *_UNITS))
        and all(t.__deepcopy__ is bridge._UNIT_COPY for t in _UNITS)
        and all(
            t.__new__ is object.__new__
            and t.__getattribute__ is object.__getattribute__
            and t.__getstate__ is object.__getstate__
            and t.__reduce_ex__ is object.__reduce_ex__
            and t.__reduce__ is object.__reduce__
            and not hasattr(t, "__deepcopy__")
            and not hasattr(t, "__getnewargs__")
            and not hasattr(t, "__getnewargs_ex__")
            and not hasattr(t, "__setstate__")
            and not hasattr(t, "__del__")
            and (
                "__slotnames__" not in vars(t)
                or (type(vars(t)["__slotnames__"]) is list and not vars(t)["__slotnames__"])
            )
            for t in frames
        )
    )


def axis_components(cache, memo):
    """Also allow one guarded FK5 equinox inside a private celestial copy."""
    return _components(cache, memo, _AXIS_KINDS)


def _components(cache, memo, kinds=_KINDS):
    if bridge._enabled() and _intact(kinds[0]):
        copied = _KERNEL(cache, memo, kinds)
        if copied is not None:
            result, frame = copied
            # CPython's slotless object.__reduce_ex__(4) initializes this
            # class cache before copying an instance for the first time.
            if "__slotnames__" not in vars(frame):
                _SLOTNAMES(frame)
            record_dispatch(*_RECORD)
            return result
    return bridge._COPY(cache, memo)


def scope():
    if not bridge._SUPPORTED or not _intact():
        return nullcontext()
    return bridge.scope(components=_components)
