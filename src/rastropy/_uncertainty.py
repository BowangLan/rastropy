"""Opt-in propagation for independent StdDevUncertainty planes."""

import hashlib
import threading
import weakref
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType, FunctionType

import astropy
import numpy as np
from astropy import units as u
from astropy.nddata import CCDData, NDDataRef, StdDevUncertainty, nduncertainty

from . import _native
from ._config import acceleration_enabled, record_dispatch

_OPS = ("add", "subtract", "multiply", "divide")
_OWNER = StdDevUncertainty
_FUNCTIONS = {name: vars(_OWNER)["_propagate_" + name] for name in _OPS}
_MIXIN = nduncertainty._VariancePropagationMixin
_MIXED = ("_propagate_add_sub", "_propagate_multiply_divide")
_BINDINGS = tuple(
    (target, key, getattr(target, key))
    for target, names in (
        (_OWNER, ("array", "unit", "parent_nddata")),
        (_MIXIN, _MIXED),
        (CCDData, ("data", "unit")),
        (NDDataRef, ("data", "unit")),
        (u.Quantity, ("value", "unit")),
        (nduncertainty, ("np", "Quantity")),
        (np, ("square", "sqrt", "power", "asarray")),
    )
    for key in names
)
_CODES = tuple(
    (f, f.__code__)
    for f in (*_FUNCTIONS.values(), *(getattr(_MIXIN, n) for n in _MIXED))
    if type(f) is FunctionType
)
_ALLOWED = {
    id(unit): unit
    for unit in (
        None,
        u.one,
        u.adu,
        u.electron,
        u.ct,
        u.photon,
        u.Jy,
        u.mJy,
        u.uJy,
        u.nJy,
        u.K,
        u.m,
        u.cm,
        u.mm,
        u.nm,
        u.AA,
        u.pc,
        u.kpc,
        u.Mpc,
        u.s,
        u.d,
        u.Hz,
        u.GHz,
        u.eV,
        u.keV,
        u.erg,
        u.W,
        u.rad,
        u.deg,
        u.arcsec,
        u.pix,
    )
}
_KERNEL = getattr(_native, "independent_stddev", None)
_FACTOR = getattr(_native, "stddev_factor", None)
_DTYPE = np.dtype("f8")
_ERRORS = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_EMPTY = np.empty(0, dtype=_DTYPE)
_EMPTY.flags.writeable = False
_ACTIVE = None
_CONTEXT = ContextVar("rastropy_standard_deviations", default=None)


# Only the five pinned Astropy modules can populate this cache. Re-read
# every byte on every entry, even across same-size, same-mtime edits.
_VERIFIED = {}
_UNCERTAINTY_SHA = "c360af031ef408a18c56ea4939f78ba23f10651212048b20b55330a0177fe604"


def _matches_source(module, digest):
    try:
        filename = module.__file__
        if type(filename) is not str:
            return False
        with open(filename, "rb") as stream:
            source = stream.read()
    except (OSError, TypeError, AttributeError, ValueError):
        return False
    qualified = _VERIFIED.get(digest)
    if qualified is not None:
        return qualified == source
    if hashlib.sha256(source).hexdigest() != digest:
        return False
    _VERIFIED[digest] = source
    return True


def _standard():
    if (
        astropy.__version__ != "7.2.4"
        or np.__version__ not in ("2.4.6", "2.5.5")
        or len(_CODES) != len(_OPS) + len(_MIXED)
        or any(
            type(f) is not BuiltinFunctionType or f.__self__ is not _native
            for f in (_KERNEL, _FACTOR)
        )
    ):
        return False
    return _matches_source(nduncertainty, _UNCERTAINTY_SHA) and all(
        f.__globals__ is vars(nduncertainty)
        and f.__code__.co_qualname == "StdDevUncertainty._propagate_" + op
        and vars(_OWNER).get("_propagate_" + op) is f
        for op, f in _FUNCTIONS.items()
    )


def _plane(a, shape):
    return (
        type(a) is np.ndarray
        and a.shape == shape
        and a.dtype is _DTYPE
        and a.flags.c_contiguous
        and a.flags.aligned
    )


def _simple_unit(unit):
    if _ALLOWED.get(id(unit)) is unit:
        return True
    if type(unit) is not u.CompositeUnit:
        return False
    # Gain correction can retain the product (electron / adu) * adu
    # as a scale-one composite with one base and exponent one.
    state = vars(unit)
    bases, powers = state.get("_bases"), state.get("_powers")
    return (
        type(state.get("_scale")) is float
        and state["_scale"] == 1.0
        and type(bases) is list
        and len(bases) == 1
        and bases[0] is not None
        and _ALLOWED.get(id(bases[0])) is bases[0]
        and type(powers) is list
        and len(powers) == 1
        and type(powers[0]) is int
        and powers[0] == 1
    )


def _operand(error, shape, result_unit, additive):
    state = vars(error)
    parent = state.get("_parent_nddata")
    if type(parent) is not weakref.ReferenceType:
        return None
    data = parent()
    if type(data) is not CCDData and type(data) is not NDDataRef:
        return None
    owner = vars(data)
    sigma, unit = state.get("_array"), state.get("_unit")
    if owner.get("_uncertainty") is not error or "_array" not in state or "_unit" not in state:
        return None
    if sigma is not None and (
        not _plane(sigma, shape)
        or unit is not owner.get("_unit")
        or not _simple_unit(unit)
        or (additive and result_unit is not unit)
    ):
        return None
    values = owner.get("_data")
    if not _plane(values, shape) and not (
        sigma is None and (type(values) is np.float64 or _plane(values, ()))
    ):
        return None
    return sigma, values


def _factor(values, divide):
    # Retain the actual scalar power and NumPy's fourth-power evaluation.
    # Two successive multiplications can differ from x**4 by a last bit.
    a = np.asarray(values).reshape(-1)
    if (divide or a.size == 1) and not _FACTOR(a, divide):
        return None
    if a.size == 1:
        a = np.asarray(values**2).reshape(-1)
    d = np.asarray(values**4).reshape(-1) if divide else _EMPTY
    return a, d


def _propagate(op, left, right, result, correlation):
    if (
        type(left) is not _OWNER
        or type(right) is not _OWNER
        or (type(correlation) is not int and type(correlation) is not float)
        or correlation != 0
        or (type(result) is not u.Quantity and type(result) is not np.ndarray)
        or not 1 <= result.ndim <= 3
        or not 4096 <= result.size <= 16_777_216
        or any(getattr(obj, key, None) is not fn for obj, key, fn in _BINDINGS)
        or any(f.__code__ is not code for f, code in _CODES)
        or getattr(_native, "independent_stddev", None) is not _KERNEL
        or getattr(_native, "stddev_factor", None) is not _FACTOR
        or np.geterr() != _ERRORS
        or np.geterrcall() is not None
    ):
        return None
    shape = result.shape
    additive = op in ("add", "subtract")
    unit = vars(result).get("_unit") if type(result) is u.Quantity else None
    a = _operand(left, shape, unit, additive)
    b = _operand(right, shape, unit, additive)
    if a is None or b is None:
        return None
    sa, va = a
    sb, vb = b
    if sa is None and sb is None:
        return None
    x = y = d = _EMPTY
    if not additive:
        if sa is not None or op == "divide":
            factor = _factor(vb, op == "divide")
            if factor is None:
                return None
            if sa is not None:
                x = factor[0]
            d = factor[1]
        if sb is not None:
            factor = _factor(va, False)
            if factor is None:
                return None
            y = factor[0]
    return _KERNEL(
        _EMPTY if sa is None else sa.reshape(-1),
        _EMPTY if sb is None else sb.reshape(-1),
        x,
        y,
        d,
        shape,
    )


def _wrapper(scope, name, op, original):
    @wraps(original)
    def execute(*args, **kwargs):
        if (
            _CONTEXT.get() is scope
            and _ACTIVE is scope
            and threading.current_thread() is threading.main_thread()
            and vars(_OWNER).get(name) is execute
            and acceleration_enabled()
        ):
            answer = _propagate(op, *args) if len(args) == 4 and not kwargs else None
            if answer is not None:
                scope.accepted += 1
                record_dispatch("StdDevUncertainty." + op, "rust")
                return answer
            scope.declined += 1
            record_dispatch("StdDevUncertainty." + op, "astropy", "reference")
        return original(*args, **kwargs)

    return execute


class UncertaintyScope:
    """Synchronous main-thread scope, single use with conflict detection."""

    def __init__(self, *, ccd_arithmetic=False):
        self._ccd_arithmetic = ccd_arithmetic
        self.arithmetic = self.propagated = self.copies = 0
        self.used = self.restored = False
        self.accepted = self.declined = 0

    def __enter__(self):
        global _ACTIVE
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("uncertainty propagation requires main-thread entry")
        if self.used or _ACTIVE is not None:
            raise RuntimeError("uncertainty scope already used or active")
        self.used = True
        self.hooks = []
        self.ccd_hooks = []
        if _standard():
            for op, original in _FUNCTIONS.items():
                name = "_propagate_" + op
                self.hooks.append((name, _wrapper(self, name, op, original), original))
            if self._ccd_arithmetic:
                from . import _ccd_arithmetic

                self.ccd_hooks = _ccd_arithmetic.bindings(
                    self,
                    lambda: (
                        _CONTEXT.get() is self
                        and _ACTIVE is self
                        and threading.current_thread() is threading.main_thread()
                        and acceleration_enabled()
                    ),
                )
        self.token = _CONTEXT.set(self)
        _ACTIVE = self
        for name, wrapper, _ in self.hooks:
            setattr(_OWNER, name, wrapper)
        for name, wrapper, _ in self.ccd_hooks:
            setattr(CCDData, name, wrapper)
        return self

    def __exit__(self, exc_type, exc, traceback):
        global _ACTIVE
        if _ACTIVE is not self or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("uncertainty scope owner mismatch")
        _CONTEXT.reset(self.token)
        _ACTIVE = None
        conflict = False
        for name, wrapper, original in self.hooks:
            if vars(_OWNER).get(name) is wrapper:
                setattr(_OWNER, name, original)
            else:
                conflict = True
        for name, wrapper, original in self.ccd_hooks:
            if vars(CCDData).get(name) is wrapper:
                setattr(CCDData, name, original)
            else:
                conflict = True
        self.ccd_hooks.clear()
        self.hooks.clear()
        if conflict:
            raise RuntimeError("refusing to overwrite a replacement uncertainty method")
        self.restored = True
