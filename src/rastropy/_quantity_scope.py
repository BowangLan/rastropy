"""Batch collection on original Quantity objects inside an explicit scope."""

import functools
import sys
import threading
from contextvars import ContextVar
from types import MethodType

import astropy
import numpy as np
from astropy import units as u
from astropy.units import Quantity, Unit
from astropy.units import quantity as _quantity
from astropy.units.quantity_helper.function_helpers import FUNCTION_HELPERS
from astropy.units.utils import is_effectively_unity

from . import _native
from ._config import _backend, _dispatch, acceleration_enabled, record_dispatch

_CONTEXT = ContextVar("rastropy_quantities", default=None)
_ACTIVE = None
_ORIGINAL = Quantity.__array_function__
_NEW_DESCRIPTOR = vars(Quantity)["__new__"]
_NEW = Quantity.__new__
_COLLECT = getattr(_native, "quantity_collect", None)
_ROW = getattr(_native, "quantity_row", None)
_ITER = Quantity.__iter__
_VIEW = Quantity._new_view
_F32, _F64 = np.dtype(np.float32), np.dtype(np.float64)
_ARRAY = np.array
_SET_UNIT = Quantity._set_unit
_FINALIZE = Quantity.__array_finalize__
_UNIT = Quantity.unit
_UNIT_KEY = sys.intern("_unit")
_VALUE = Quantity.value
_SCALAR = Quantity.isscalar
_PLAIN_UNITS = (u.Unit, u.IrreducibleUnit, u.CompositeUnit, u.PrefixUnit)
_STACK = np.stack
_JOIN = np.concatenate
_VERTICAL = np.vstack
_HORIZONTAL = np.hstack
_COLUMN = np.column_stack
_FUNCTIONS = (_STACK, _JOIN, _VERTICAL, _HORIZONTAL, _COLUMN)
_JOIN_HELPER = FUNCTION_HELPERS[np.concatenate]
_METHODS = {
    name: getattr(Quantity, name)
    for name in (
        "unit",
        "_to_own_unit",
        "to_value",
        "to",
        "__array_finalize__",
        "_set_unit",
        "__getitem__",
        "__getattribute__",
        "view",
    )
}
# Mixed inputs need actual conversions. Allow only these ordinary, built-in
# unit objects. A common, identical unit needs no converter or scale lookup.
_SCALED = {
    id(unit): unit
    for unit in (
        u.one,
        u.percent,
        u.m,
        u.km,
        u.cm,
        u.mm,
        u.um,
        u.nm,
        u.AA,
        u.au,
        u.pc,
        u.kpc,
        u.Mpc,
        u.s,
        u.ms,
        u.us,
        u.min,
        u.h,
        u.d,
        u.yr,
        u.Hz,
        u.kHz,
        u.MHz,
        u.GHz,
        u.rad,
        u.deg,
        u.arcmin,
        u.arcsec,
        u.mas,
        u.hourangle,
        u.Jy,
        u.mJy,
        u.uJy,
        u.nJy,
        u.eV,
        u.keV,
        u.MeV,
        u.GeV,
        u.TeV,
        u.g,
        u.kg,
        u.K,
        u.J,
        u.erg,
        u.W,
    )
}
_BASE_TO = u.UnitBase._to


def _scale(data, units, labels):
    if any(_SCALED.get(id(x)) is not x for x in units):
        return False
    if u.UnitBase._to is not _BASE_TO or not _native.ephemeris_rounding_nearest():
        return False
    # Avoid changing warning count, exception order or underflow flags. Inspect
    # IEEE magnitude bits before any arithmetic (including on signaling NaNs).
    if data.dtype == np.float32:
        bits = data.view(np.uint32) & np.uint32(0x7FFF_FFFF)
        small, large, limit = 63 << 23, 191 << 23, 1e12
    else:
        bits = data.view(np.uint64) & np.uint64(0x7FFF_FFFF_FFFF_FFFF)
        small, large, limit = 423 << 52, 1623 << 52, 1e30
    if bits.max() >= large or np.any((bits != 0) & (bits < small)):
        return False
    factors = [1.0]
    for unit in units[1:]:
        if "_to" in vars(unit) or getattr(type(unit), "_to", None) is not _BASE_TO:
            return False
        try:
            scale = unit._to(units[0])
        except u.UnitConversionError:
            return False
        if type(scale) is not float or not 1.0 / limit < scale < limit:
            return False
        factors.append(1.0 if is_effectively_unity(scale) else scale)
    # One multiply per value with the actual Astropy scale. Reshape back to
    # per-input rows for concatenation, where the first dimension was merged.
    view = data.reshape(len(labels), -1)
    np.multiply(view, np.take(np.asarray(factors, dtype=data.dtype), labels)[:, None], out=view)
    return True


def _batch(function, args, kwargs):
    if not args or type(args[0]) not in (tuple, list) or not 2 <= len(args[0]) <= 2_000_000:
        return None
    axis = 0
    if function is _STACK or function is _JOIN:
        if len(args) == 1 and kwargs.keys() <= {"axis"}:
            axis = kwargs.get("axis", 0)
        elif len(args) == 2 and not kwargs:
            axis = args[1]
        else:
            return None
        if type(axis) is not int:
            return None
    elif len(args) != 1 or kwargs:
        return None

    seq = args[0]
    if (
        type(seq[0]) is not Quantity
        or not acceleration_enabled()
        or Quantity.to_value is not Quantity.value.fget
        or np.stack is not _STACK
        or np.concatenate is not _JOIN
        or FUNCTION_HELPERS.get(_JOIN) is not _JOIN_HELPER
        or _COLLECT is None
        or getattr(_native, "quantity_collect", None) is not _COLLECT
        or any(getattr(Quantity, k) is not v for k, v in _METHODS.items())
    ):
        return None
    ndim = seq[0].ndim
    join = (
        function is _JOIN
        or (function is _HORIZONTAL and ndim >= 1)
        or (function is _COLUMN and ndim >= 2)
        or (function is _VERTICAL and ndim >= 2)
    )
    if (function is _HORIZONTAL or function is _COLUMN) and ndim >= 2:
        axis = 1
    rank = ndim if join else ndim + 1
    if not -rank <= axis < rank:
        return None
    axis %= rank
    packed = _COLLECT(seq, Quantity, join and axis == 0)
    if packed is None:
        return None
    data, units, labels = packed
    unit = units[0]
    if type(unit) not in _PLAIN_UNITS:
        return None
    if labels is not None and not _scale(data, units, labels):
        return None
    if axis:
        # Keep a NumPy-owned C-order base even when the collection axis
        # is in the middle. Merge the two axes only for concatenation.
        moved = np.moveaxis(data, 0, axis)
        if join:
            shape = list(moved.shape)
            shape[axis] *= shape.pop(axis + 1)
            data = np.empty(shape, dtype=moved.dtype)
            data.reshape(moved.shape)[...] = moved
        else:
            data = moved.copy(order="C")
    elif ndim == 0 and function is _VERTICAL:
        data = data.reshape(len(seq), 1).copy(order="C")
    elif function is _COLUMN:
        if ndim == 0:
            data = data.reshape(1, len(seq)).copy(order="C")
        else:
            data = data.T.copy(order="C")
    result = data.view(Quantity)
    result._set_unit(unit)
    reason = "common unit" if labels is None else "scaled units"
    record_dispatch("Quantity." + function.__name__, "rust", reason)
    return result


_OPTIONS = {"unit", "dtype", "copy", "ndmin", "order", "subok"}
_UNIT_TYPES = (str, *_PLAIN_UNITS)


def _construct(scope, args, kwargs):
    """Use one checked walk for explicit units and ordinary numeric options."""
    if len(args) == 1 and "value" in kwargs:
        kwargs = kwargs.copy()
        seq = kwargs.pop("value")
    elif len(args) == 2 or (len(args) == 3 and "unit" not in kwargs):
        seq = args[1]
    else:
        return None
    if (
        type(seq) not in (tuple, list)
        or not 2 <= len(seq) <= 2_000_000
        or type(seq[0]) is not Quantity
        or not kwargs.keys() <= _OPTIONS
        or kwargs.get("subok", False) is not False
        or _quantity.Unit is not Unit
        or u.Unit is not Unit
        or np.array is not _ARRAY
        or not acceleration_enabled()
    ):
        return None
    dtype = kwargs.get("dtype")
    order = kwargs.get("order")
    ndmin = kwargs.get("ndmin", 0)
    unit = args[2] if len(args) == 3 else kwargs.get("unit")
    if (
        not any(dtype is t for t in (None, np.inexact, float, np.float32, np.float64))
        or (order is not None and type(order) is not str)
        or type(ndmin) is not int
        or (unit is not None and not any(type(unit) is cls for cls in _UNIT_TYPES))
    ):
        return None

    # Astropy parses the target before inspecting the remaining input. On a
    # decline, pass the resolved unit to Astropy so a string is parsed once.
    target = Unit(unit) if unit is not None else None
    stacked = _batch(_STACK, (seq,), {})
    if stacked is None:
        options = kwargs.copy()
        options["unit"] = target
        return _NEW(Quantity, seq, **options)

    scope.accepted += 1
    record_dispatch("Quantity.__new__", "rust", "collection options")
    # After np.stack, Quantity.__new__ overrides copy even if supplied by
    # the caller. Do dtype/order changes BEFORE converting the output unit.
    source = Unit(stacked.unit)
    convert = target is not None and target is not source
    value = np.array(
        stacked,
        dtype=None if dtype is np.inexact else dtype,
        copy=_quantity.COPY_IF_NEEDED if convert else False,
        order=order,
        subok=True,
        ndmin=ndmin,
    ).view(Quantity)
    value._set_unit(source)
    return value.to(target) if convert else value


def _iteration(scope, supported):
    owner = threading.get_ident()

    @functools.wraps(_VIEW)
    def row(source, item):
        # map may be consumed from a different thread or long after exit.
        if (
            _ACTIVE is scope
            and _CONTEXT.get() is scope
            and threading.get_ident() == owner
            and _backend.get() != "astropy"
            and Quantity.__iter__ is iterate
            and Quantity._set_unit is _SET_UNIT
            and Quantity.__array_finalize__ is _FINALIZE
            and Quantity.unit is _UNIT
        ):
            # Like _new_view, turn a NumPy scalar into an independent 0-d
            # array. Higher ranks are already ndarray views of source.value.
            array = item if type(item) is np.ndarray else _ARRAY(item, copy=None, subok=True)
            result = _ROW(source, array, Quantity, _PLAIN_UNITS)
            if result is not None:
                if _dispatch.get() is not None:
                    record_dispatch("Quantity.__iter__", "rust", "measurement")
                return result
        return _VIEW(source, item)

    @functools.wraps(_ITER)
    def iterate(self):
        if (
            supported
            and type(self) is Quantity
            and _ACTIVE is scope
            and _CONTEXT.get() is scope
            and threading.get_ident() == owner
            and Quantity.__iter__ is iterate
            and _ROW is not None
            and getattr(_native, "quantity_row", None) is _ROW
            and Quantity._new_view is _VIEW
            and Quantity.value is _VALUE
            and Quantity.isscalar is _SCALAR
            and Quantity.value.fget is Quantity.to_value
            and np.array is _ARRAY
            and all(getattr(Quantity, k) is v for k, v in _METHODS.items())
            and len(vars(self)) == 1
            and next(iter(vars(self))) is _UNIT_KEY
            and self.ndim
            and (self.dtype is _F64 or self.dtype is _F32)
            and acceleration_enabled()
        ):
            # Retain map's exact iteration, consumption and pickle protocol.
            return map(MethodType(row, self), self.value)
        return _ITER(self)

    return iterate


class QuantityScope:
    """Install reversible construction, iteration and NumPy hooks."""

    def __init__(self, *, scalars=False):
        if type(scalars) is not bool:
            raise TypeError("scalars must be a bool")
        self.scalars = scalars
        self.used = self.restored = False
        self.accepted = self.declined = 0

    def __enter__(self):
        global _ACTIVE
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("quantity collection requires main-thread entry")
        if self.used or _ACTIVE is not None:
            raise RuntimeError("nested or reused quantity scope")
        if Quantity.__array_function__ is not _ORIGINAL or (
            vars(Quantity).get("__new__") is not _NEW_DESCRIPTOR
            or Quantity.__iter__ is not _ITER
            or getattr(_ITER, "__module__", None) != "astropy.units.quantity"
            or getattr(_ITER, "__qualname__", None) != "Quantity.__iter__"
            or getattr(_NEW, "__module__", None) != "astropy.units.quantity"
            or getattr(_NEW, "__qualname__", None) != "Quantity.__new__"
            or getattr(_ORIGINAL, "__module__", None) != "astropy.units.quantity"
            or _ORIGINAL.__qualname__ != "Quantity.__array_function__"
        ):
            raise RuntimeError("Astropy Quantity dispatch binding has changed")
        supported = astropy.__version__ == "7.2.4" and np.__version__ == "2.5.5"
        self.used = True

        @functools.wraps(_ORIGINAL)
        def dispatch(obj, function, types, args, kwargs):
            if (
                supported
                and _ACTIVE is self
                and _CONTEXT.get() is self
                and type(obj) is Quantity
                and type(types) is tuple
                and len(types) == 1
                and types[0] is Quantity
                and any(function is f for f in _FUNCTIONS)
                and threading.current_thread() is threading.main_thread()
                and Quantity.__array_function__ is dispatch
            ):
                answer = _batch(function, args, kwargs)
                if answer is not None:
                    self.accepted += 1
                    return answer
                self.declined += 1
                record_dispatch("Quantity." + function.__name__, "astropy", "reference collection")
            return _ORIGINAL(obj, function, types, args, kwargs)

        @functools.wraps(_NEW)
        def build(*args, **kwargs):
            # Default Quantity(list) would first walk the entire sequence in
            # Python, then NumPy dispatch would iterate through it once more.
            # Gather validates every member and yields the same stack view.
            # Preserve the constructor's *second* Quantity view over it.
            if (
                1 <= len(args) <= 3
                and args[0] is Quantity
                and type(args[1] if len(args) > 1 else kwargs.get("value")) in (tuple, list)
                and supported
                and vars(Quantity).get("__new__") is self._builder
                and _ACTIVE is self
                and _CONTEXT.get() is self
                and Quantity.__array_function__ is dispatch
                and threading.current_thread() is threading.main_thread()
            ):
                if len(args) == 2 and not kwargs:
                    stacked = _batch(_STACK, (args[1],), {})
                    if stacked is not None:
                        self.accepted += 1
                        return stacked.view(Quantity)
                else:
                    value = _construct(self, args, kwargs)
                    if value is not None:
                        return value
            return _NEW(*args, **kwargs)

        if self.scalars:
            from ._quantity_scalar import wrap

            build = wrap(self, build)
        self._builder = staticmethod(build)
        self._wrapper = dispatch
        self._iterator = _iteration(self, supported)
        self._token = _CONTEXT.set(self)
        _ACTIVE = self
        Quantity.__array_function__ = dispatch
        try:
            Quantity.__new__ = self._builder
            Quantity.__iter__ = self._iterator
        except BaseException:
            if vars(Quantity).get("__new__") is self._builder:
                Quantity.__new__ = _NEW_DESCRIPTOR
            Quantity.__array_function__ = _ORIGINAL
            _CONTEXT.reset(self._token)
            _ACTIVE = None
            raise
        return self

    def __exit__(self, exc_type, exc, traceback):
        global _ACTIVE
        if _ACTIVE is not self or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("quantity scope owner mismatch")
        _CONTEXT.reset(self._token)
        _ACTIVE = None
        own_new = vars(Quantity).get("__new__") is self._builder
        own_dispatch = Quantity.__array_function__ is self._wrapper
        own_iter = Quantity.__iter__ is self._iterator
        if own_iter:
            Quantity.__iter__ = _ITER
        if own_new:
            Quantity.__new__ = _NEW_DESCRIPTOR
        if own_dispatch:
            Quantity.__array_function__ = _ORIGINAL
        if not own_new or not own_dispatch or not own_iter:
            raise RuntimeError("refusing to overwrite a replacement Quantity binding")
        self.restored = True
