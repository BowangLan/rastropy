"""Default CCDData operations for the locked Astropy 7.2.4 implementation."""

import copy
import weakref
from collections import OrderedDict
from functools import wraps
from hashlib import sha256
from pathlib import Path
from types import BuiltinFunctionType, FunctionType

import numpy as np
from astropy import units as u
from astropy.nddata import CCDData, StdDevUncertainty, ccddata, compat, nddata
from astropy.nddata.mixins import ndarithmetic
from astropy.utils.decorators import sharedmethod

from . import _native
from ._config import record_dispatch
from ._uncertainty import _ALLOWED, _DTYPE, _EMPTY, _ERRORS, _FACTOR, _plane

_SOURCES = {
    ccddata: "1496f0693b9915b42033fc72b54959e63e0c9522bd3d922b96b25d5b1cb8fc8a",
    nddata: "3109b546bd8eb47f1439de7397554fff0ad847ae68eb28a6666bdcb1fe9a613e",
    compat: "1b8361185a80898e6a07206b31756939c446ba64a126065eb4d777abd454db2a",
    ndarithmetic: "c6ede2b3b44d0e3898a9756a260b205d72883b94556099fa2af8b4aa3a6ad42c",
}
_OPS = ("add", "subtract", "multiply", "divide")
_ORIGINALS = {name: vars(CCDData).get(name) for name in (*_OPS, "copy")}
_PREPARE = "_prepare_then_do_arithmetic"
_MIXIN = ndarithmetic.NDArithmeticMixin
_PREPARATION = vars(_MIXIN).get(_PREPARE)
_META_TYPES = (str, bytes, int, float, bool, type(None))
_KERNEL = getattr(_native, "ccd_arithmetic", None)
_GUARDS = tuple(
    (owner, key, getattr(owner, key))
    for owner, names in (
        (
            CCDData,
            (
                "__init__",
                "data",
                "unit",
                "mask",
                "flags",
                "uncertainty",
                "wcs",
                "psf",
                "_arithmetic",
                "_arithmetic_data",
                "_arithmetic_mask",
                "_arithmetic_uncertainty",
            ),
        ),
        (StdDevUncertainty, ("__init__", "propagate", "parent_nddata", "unit", "array")),
        (u.Quantity, ("__array_ufunc__", "value", "unit")),
        (u.UnitBase, ("__deepcopy__", "__mul__", "__truediv__")),
        (np, ("logical_or", "power", "square", "sqrt", "asarray", *_OPS)),
        (copy, ("deepcopy",)),
        (nddata, ("deepcopy",)),
        (_native, ("stddev_factor",)),
    )
    for key in names
)
_FIELDS = frozenset(("_data", "_mask", "_wcs", "_meta", "_unit", "_uncertainty", "_psf", "_flags"))
_SIGMA = frozenset(("_array", "_unit", "_parent_nddata"))
_MISSING = object()


def _compatible():
    if (
        type(_KERNEL) is not BuiltinFunctionType
        or _KERNEL.__self__ is not _native
        or getattr(_native, "ccd_arithmetic", None) is not _KERNEL
        or type(_PREPARATION) is not sharedmethod
        or _PREPARATION.__func__.__globals__ is not vars(ndarithmetic)
        or getattr(CCDData.__init__, "__globals__", None) is not vars(ccddata)
    ):
        return False
    for name, item in _ORIGINALS.items():
        if vars(CCDData).get(name) is not item:
            return False
        if name == "copy":
            if (
                getattr(item, "__globals__", None) is not vars(ccddata)
                or item.__qualname__ != "CCDData.copy"
            ):
                return False
        elif (
            type(item) is not sharedmethod
            or type(item.__func__) is not FunctionType
            or item.__func__.__globals__ is not vars(ccddata)
            or (
                item.__func__.__qualname__ != "_arithmetic.<locals>.decorator.<locals>.inner"
                or not item.__func__.__closure__
                or item.__func__.__closure__[0].cell_contents is not getattr(np, name)
            )
        ):
            return False
    try:
        return all(
            sha256(Path(m.__file__).read_bytes()).hexdigest() == h for m, h in _SOURCES.items()
        )
    except (OSError, TypeError, AttributeError):
        return False


def _ordinary(unit):
    if unit is None:
        return False
    if _ALLOWED.get(id(unit)) is unit:
        return True
    if type(unit) is not u.CompositeUnit:
        return False
    state = vars(unit)
    bases, powers = state.get("_bases"), state.get("_powers")
    return (
        type(state.get("_scale")) is float
        and state["_scale"] == 1.0
        and type(bases) is list
        and type(powers) is list
        and len(bases) == len(powers) <= 3
        and all(b is not None and _ALLOWED.get(id(b)) is b for b in bases)
        and all(type(p) is int and -4 <= p <= 4 for p in powers)
    )


def _parts(frame, *, copying=False):
    if type(frame) is not CCDData:
        return None
    d = vars(frame)
    if (
        d.keys() != _FIELDS
        or d["_wcs"] is not None
        or d["_psf"] is not None
        or not _ordinary(d["_unit"])
    ):
        return None
    a = d["_data"]
    if (
        type(a) is not np.ndarray
        or a.ndim != 2
        or a.dtype is not _DTYPE
        or not 256 <= a.size <= 16_777_216
        or not a.flags.aligned
        or not (copying or a.flags.c_contiguous)
    ):
        return None
    mask = d["_mask"]
    if mask is np.ma.nomask:
        mask = None
    elif type(mask) is not np.ndarray or mask.dtype is not np.dtype(bool) or mask.shape != a.shape:
        return None
    flags = d["_flags"]
    if flags is not None and (type(flags) is not np.ndarray or flags.shape != a.shape):
        return None
    err = d["_uncertainty"]
    sigma = None
    if err is not None:
        if type(err) is not StdDevUncertainty or vars(err).keys() != _SIGMA:
            return None
        ref = err._parent_nddata
        if (
            type(ref) is not weakref.ReferenceType
            or ref() is not frame
            or err._unit is not d["_unit"]
        ):
            return None
        sigma = err._array
        if not _plane(sigma, a.shape) and not (
            copying
            and type(sigma) is np.ndarray
            and sigma.shape == a.shape
            and sigma.dtype is _DTYPE
        ):
            return None
    return a, d["_unit"], mask, sigma


def _assemble(data, unit, mask, sigma, meta, flags=None):
    # The exact field order and alias relationships of NDDataArray matter.
    # No constructor callbacks are reachable on the admitted plain values.
    out = object.__new__(CCDData)
    out._data = data
    out._mask = np.ma.nomask if mask is None else mask
    out._wcs = None
    out._meta = meta
    out._unit = unit
    err = None
    if sigma is not None:
        err = object.__new__(StdDevUncertainty)
        err._unit = unit
        err._array = sigma
        err._parent_nddata = weakref.ref(out)
    out._uncertainty = err
    out._psf = None
    out._flags = flags
    return out


def _copy(frame):
    parts = _parts(frame, copying=True)
    if parts is None:
        return None
    a, unit, mask, sigma = parts
    meta = frame._meta
    if type(meta) not in (dict, OrderedDict) or (type(meta) is OrderedDict and vars(meta)):
        return None
    # A custom deepcopy hook may modify the frame or its peers. Ordinary
    # CCDProc history uses strings and (value, description) tuples.
    if any(
        type(k) is not str
        or not (
            type(v) in _META_TYPES or (type(v) is tuple and all(type(x) in _META_TYPES for x in v))
        )
        for k, v in meta.items()
    ):
        return None
    # Copy all the planes independently, even when an input shares memory.
    data = a.copy(order="K")
    if mask is not None:
        mask = mask.copy(order="K")
    meta = meta.copy()
    if sigma is not None:
        sigma = sigma.copy(order="K")
    # NDDataArray takes flags from the original *after* the NDData copy.
    return _assemble(data, unit, mask, sigma, meta, frame._flags)


def _calculate(frame, operand, op):
    first = _parts(frame)
    if first is None:
        return None
    a, ua, ma, sa = first
    mb = sb = None
    if type(operand) is CCDData:
        other = _parts(operand)
        if other is None:
            return None
        b, ub, mb, sb = other
        if b.shape != a.shape:
            return None
    elif type(operand) is u.Quantity and operand.ndim == 0 and operand.dtype is _DTYPE:
        ub = operand.unit
        if not _ordinary(ub):
            return None
        b = operand.value
    elif type(operand) in (float, int, np.float64):
        if type(operand) is int and operand.bit_length() > 52:
            return None
        ub = u.one
        b = operand if type(operand) is np.float64 else np.asarray(operand, dtype=_DTYPE)
    else:
        return None
    if op < 2 and not (ua is ub or ua == ub):
        return None
    rhs = np.asarray(b).reshape(-1)
    square = 1.0
    fourth = _EMPTY
    if op >= 2 and (sa is not None or sb is not None):
        # Preserve the difference between NumPy scalar powers and array
        # powers. Check the range before invoking any numeric operation.
        if (rhs.size == 1 or op == 3) and not _FACTOR(rhs, op == 3):
            return None
        if rhs.size == 1:
            square = float(b**2)
        if op == 3:
            fourth = np.asarray(b**4).reshape(-1)
    result = _KERNEL(
        a.reshape(-1),
        rhs,
        sa.reshape(-1) if sa is not None else _EMPTY,
        sb.reshape(-1) if sb is not None else _EMPTY,
        fourth,
        a.shape,
        op,
        square,
    )
    if result is None:
        return None
    # Same unit rules as Astropy's ufunc helpers, without a rescaling.
    unit = ua
    if op == 2:
        unit = ua * ub
    elif op == 3:
        unit = u.one if ua is ub else ua / ub
    if ma is None or mb is None:
        mask = ma if mb is None else mb
        if mask is not None:
            mask = mask.copy(order="K")
    else:
        mask = np.logical_or(ma, mb)
    pixels, errors = result
    # NDData takes a view of the result Quantity's owning ndarray.
    return _assemble(pixels.view(), unit, mask, errors, OrderedDict())


def bindings(scope, active):
    if not _compatible():
        return []

    def bind(name, descriptor):
        copying = name == "copy"
        op = None if copying else _OPS.index(name)
        original = descriptor if copying else descriptor.__func__
        code = original.__code__

        @wraps(original)
        def dispatch(*args, **kw):
            if (
                not kw
                and len(args) == (1 if copying else 2)
                and type(args[0]) is CCDData
                and active()
                and vars(CCDData).get(name) is bound
                and original.__code__ is code
                and _PREPARE not in vars(CCDData)
                and vars(_MIXIN).get(_PREPARE) is _PREPARATION
                and ccddata._config_ccd_requires_unit is True
                and getattr(_native, "ccd_arithmetic", None) is _KERNEL
                and all(getattr(owner, key, _MISSING) is fn for owner, key, fn in _GUARDS)
                and all(vars(StdDevUncertainty).get(k) is v for k, v, _ in scope.hooks)
                and np.geterr() == _ERRORS
                and np.geterrcall() is None
            ):
                result = _copy(*args) if copying else _calculate(*args, op)
                if result is not None:
                    if copying:
                        scope.copies += 1
                        record_dispatch("CCDData.copy", "python", "plain frame")
                    else:
                        scope.arithmetic += 1
                        scope.propagated += int(result._uncertainty is not None)
                        record_dispatch("CCDData." + name, "rust", "pixels and errors")
                    return result
            return original(*args, **kw)

        bound = dispatch if copying else sharedmethod(dispatch)
        return name, bound, descriptor

    return [bind(k, v) for k, v in _ORIGINALS.items()]
