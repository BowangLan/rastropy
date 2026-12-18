"""Copy standard WCS component trees without replacing Python's frame dispatch."""

import copy
import copyreg
from abc import ABCMeta
from contextlib import nullcontext
from types import BuiltinFunctionType, FunctionType

from astropy import units as u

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


def _intact():
    table = bridge._DISPATCH
    return (
        type(_KERNEL) is BuiltinFunctionType
        and getattr(_native, "wcs_components_copy", None) is _KERNEL
        and copy.dispatch_table is copyreg.dispatch_table
        and copyreg._slotnames is _SLOTNAMES
        and all(table.get(t) is bridge._ATOMIC for t in _ATOMS)
        and all(t not in table and t not in copy.dispatch_table for t in (*_FRAMES, *_UNITS))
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
            for t in _FRAMES
        )
    )


def _components(cache, memo):
    if bridge._enabled() and _intact():
        copied = _KERNEL(cache, memo, _KINDS)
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
