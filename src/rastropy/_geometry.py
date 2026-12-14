"""Spherical conversions, Cartesian transforms and longitude wrapping for Astropy."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import erfa
import numpy as np
from astropy import units as u
from astropy.coordinates import (
    Angle,
    CartesianRepresentation,
    Distance,
    Latitude,
    Longitude,
    SphericalRepresentation,
    UnitSphericalRepresentation,
)
from astropy.coordinates.representation import cartesian, spherical
from astropy.units import quantity
from astropy.units.core import CompositeUnit, IrreducibleUnit, PrefixUnit, Unit
from astropy.units.quantity_helper import erfa as erfa_helpers
from astropy.units.quantity_helper.converters import UFUNC_HELPERS
from astropy.units.quantity_helper.helpers import helper_multiplication

from . import _native
from ._config import acceleration_enabled, record_dispatch

_ACTIVE = ContextVar("rastropy_geometry", default=None)
_C = CartesianRepresentation
_S, _U = SphericalRepresentation, UnitSphericalRepresentation
_METHODS = tuple((cls, vars(cls)["to_cartesian"], vars(cls)["from_cartesian"]) for cls in (_S, _U))
_CONVERTERS = {
    name: (getattr(erfa.ufunc, name), getattr(erfa_helpers, "helper_" + name))
    for name in ("s2c", "s2p", "p2s", "c2s")
}
_FORWARD = getattr(_native, "spherical_rows", None)
_INVERSE = getattr(_native, "polar_rows", None)
_INTS = tuple(np.dtype(code) for code in ("i1", "i2", "i4", "i8", "u1", "u2", "u4", "u8"))
_Q = u.Quantity
_TRANSFORM = _C.transform
_WRAP = Angle._wrap_at
_RXP = erfa.ufunc.rxp
_NATIVE_ROTATE = getattr(_native, "cartesian_rows", None)
_NATIVE_WRAP = getattr(_native, "wrap_longitudes", None)
_ATTRS = _C.attr_classes
_STACK = np.stack
_CONCAT = np.concatenate
_HELPER = dict.get(quantity.FUNCTION_HELPERS, _CONCAT)
_F64 = np.dtype("f8")
_DEFAULT = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_BINDINGS = tuple(
    (cls, key, getattr(cls, key))
    for cls, keys in (
        (_C, ("get_xyz", "_xyz", "__init__", "with_differentials", "differentials")),
        (
            _Q,
            (
                "__array_function__",
                "__array_ufunc__",
                "_result_as_quantity",
                "_new_view",
                "to_value",
                "unit",
            ),
        ),
        (u.UnitBase, ("to", "_to", "get_converter")),
        (np, ("empty", "stack", "concatenate", "asarray", "any", "moveaxis")),
        (Angle, ("view", "to_value", "unit")),
        (Longitude, ("view", "to_value", "unit", "__array_ufunc__", "_result_as_quantity")),
        (Latitude, ("view", "unit", "__array_ufunc__")),
        (
            Distance,
            (
                "view",
                "unit",
                "__array_ufunc__",
                "__array_function__",
                "_new_view",
                "_result_as_quantity",
            ),
        ),
        (_S, ("__init__", "lon", "lat", "distance")),
        (_U, ("__init__", "lon", "lat")),
    )
    for key in keys
)
_MIN = 4096
_MAX = 1 << 26


def _supported():
    return (
        astropy.__version__ == "7.2.4"
        and np.__version__ == "2.5.5"
        and erfa.__version__ == "2.0.1.5"
        and sys.byteorder == "little"
        and np.geterr() == _DEFAULT
        and np.geterrcall() is None
        and np.getbufsize() == 8192
        and all(getattr(cls, name, None) is obj for cls, name, obj in _BINDINGS)
    )


def _plain(value):
    return (
        value.ndim == 1
        and _MIN <= value.size <= _MAX
        and value.dtype is _F64
        and value.flags.aligned
        and value.strides[0] in (8, 24)
    )


def _standard_quantity(q):
    return (
        (type(q) is _Q or type(q) is Distance)
        and _plain(q)
        and len(vars(q)) == 1
        and type(next(iter(vars(q)))) is str
        and "_unit" in vars(q)
        and type(q.unit) in (Unit, CompositeUnit, IrreducibleUnit, PrefixUnit)
    )


def _components(rep):
    if type(rep) is not _C:
        return None
    state = vars(rep)
    if (
        any(type(k) is not str for k in state)
        or state.keys() != {"_x", "_y", "_z", "_differentials"}
        or type(state["_differentials"]) is not dict
        or state["_differentials"]
    ):
        return None
    x, y, z = (state[k] for k in ("_x", "_y", "_z"))
    if (
        not all(_standard_quantity(q) for q in (x, y, z))
        or x.shape != y.shape
        or x.shape != z.shape
        or y.unit is not x.unit
        or z.unit is not x.unit
        or _STACK not in quantity.SUBCLASS_SAFE_FUNCTIONS
        or dict.get(quantity.FUNCTION_HELPERS, _CONCAT) is not _HELPER
    ):
        return None
    # np.stack dispatches to the most specific Quantity subclass. Its
    # subsequent ERFA call uses that subclass for the returned length unit.
    owner = next((q for q in (x, y, z) if type(q) is Distance), x)
    return owner, x, y, z


def _cartesian(rep, matrix):
    if (
        type(matrix) is not np.ndarray
        or matrix.shape != (3, 3)
        or not matrix.flags.aligned
        or not _supported()
        or _NATIVE_ROTATE is None
        or getattr(_native, "cartesian_rows", None) is not _NATIVE_ROTATE
        or cartesian.erfa_ufunc.rxp is not _RXP
        or dict.get(UFUNC_HELPERS, _RXP) is not helper_multiplication
        or _C.attr_classes is not _ATTRS
        or _ATTRS != {"x": _Q, "y": _Q, "z": _Q}
    ):
        return None
    if matrix.dtype is _F64:
        values = matrix.ravel().tolist()
    elif any(matrix.dtype is dt for dt in _INTS):
        values = matrix.ravel().tolist()
        if any(abs(v) > 2**53 for v in values):
            return None
    else:
        return None
    data = _components(rep)
    if data is None:
        return None
    owner, x, y, z = data
    output = np.empty((x.size, 3), dtype=_F64)
    if not _NATIVE_ROTATE(x, y, z, values, output):
        return None
    p = owner._result_as_quantity(output, owner.unit, None)
    return _C(p, xyz_axis=-1, copy=False).with_differentials({})


def _converter_ready(name):
    # Never register helpers on a probe. A genuine conversion must first
    # initialize the lazy ERFA helpers in this interpreter.
    ufunc, helper = _CONVERTERS[name]
    return (
        getattr(spherical.erfa_ufunc, name, None) is ufunc
        and dict.get(UFUNC_HELPERS, ufunc) is helper
        and _supported()
    )


def _to_xyz(rep, kind):
    if (
        type(rep) is not kind
        or _FORWARD is None
        or getattr(_native, "spherical_rows", None) is not _FORWARD
    ):
        return None
    state = vars(rep)
    unit_sphere = kind is _U
    keys = {"_lon", "_lat", "_differentials"}
    if not unit_sphere:
        keys.add("_distance")
    if (
        any(type(k) is not str for k in state)
        or state.keys() != keys
        or type(state["_differentials"]) is not dict
        or state["_differentials"]
    ):
        return None
    a, b = state["_lon"], state["_lat"]
    if (
        type(a) is not Longitude
        or type(b) is not Latitude
        or not _plain(a)
        or not _plain(b)
        or a.shape != b.shape
        or any(type(k) is not str for k in (*vars(a), *vars(b)))
        or vars(a).keys() != {"_unit", "_wrap_angle"}
        or vars(b).keys() != {"_unit"}
        or not _converter_ready("s2c" if unit_sphere else "s2p")
    ):
        return None
    radius = None if unit_sphere else state["_distance"]
    if not unit_sphere and (not _standard_quantity(radius) or radius.shape != a.shape):
        return None
    scales = []
    for q in (a, b):
        if q.unit is not u.rad and q.unit is not u.deg and q.unit is not u.arcsec:
            return None
        scales.append(q.unit._to(u.rad))
    out = np.empty((a.size, 3), dtype=_F64)
    if not _FORWARD(a, b, radius, scales, out):
        return None
    p = a._result_as_quantity(out, u.one if unit_sphere else radius.unit, None)
    # Longitude.__array_ufunc__ strips its subclass on angular output.
    # A spherical distance can itself be an angle.
    if type(p) is Longitude:
        p = p.view(Angle)
    return _C(p, xyz_axis=-1, copy=False)


def _from_xyz(cls, cart):
    if (
        type(cart) is not _C
        or _INVERSE is None
        or getattr(_native, "polar_rows", None) is not _INVERSE
        or not _converter_ready("c2s" if cls is _U else "p2s")
    ):
        return None
    state = vars(cart)
    if any(type(k) is not str for k in state):
        return None
    if "_xyz" in state:
        # For packed storage Astropy reads the cache, even if individual
        # components were replaced. Read the same source of truth.
        owner = state["_xyz"]
        if (
            state.keys() != {"_xyz", "_xyz_axis", "_x", "_y", "_z", "_differentials"}
            or type(state["_differentials"]) is not dict
            or state["_differentials"]
            or type(state["_xyz_axis"]) is not int
            or state["_xyz_axis"] != -1
            or (type(owner) is not _Q and type(owner) is not Distance)
            or owner.ndim != 2
            or owner.shape[1] != 3
            or not _MIN <= len(owner) <= _MAX
            or owner.dtype is not _F64
            or not owner.flags.aligned
            or not owner.flags.c_contiguous
            or any(type(k) is not str for k in vars(owner))
            or vars(owner).keys() != {"_unit"}
            or type(owner.unit) not in (Unit, CompositeUnit, IrreducibleUnit, PrefixUnit)
        ):
            return None
        x, y, z = np.asarray(owner).T
    else:
        data = _components(cart)
        if data is None:
            return None
        owner, x, y, z = data
    a, b = np.empty(x.size), np.empty(x.size)
    r = None if cls is _U else np.empty(x.size)
    if not _INVERSE(x, y, z, a, b, r):
        return None
    values = (a, b) if r is None else (a, b, r)
    units = (u.rad, u.rad) if r is None else (u.rad, u.rad, owner.unit)
    return cls(*owner._result_as_quantity(values, units, None), copy=False)


def _longitude(angle, limit):
    if (
        type(angle) not in (Longitude, Angle)
        or not _plain(angle)
        or not angle.flags.writeable
        or not angle.flags.c_contiguous
        or type(limit) not in (Angle, Longitude, _Q)
        or limit.ndim != 0
        or limit.dtype is not _F64
        or _NATIVE_WRAP is None
        or getattr(_native, "wrap_longitudes", None) is not _NATIVE_WRAP
        or not _supported()
    ):
        return False
    for unit in (angle.unit, limit.unit):
        if unit is not u.deg and unit is not u.rad and unit is not u.arcsec:
            return False
    # Converting a signaling NaN or an extreme scalar here could emit a
    # warning twice on fallback. Inspect the binary64 encoding first. All
    # admitted limits in the three units are between 1 and 2**21, inclusive.
    bits = int.from_bytes(np.ndarray.tobytes(limit), "little")
    if not (0x3FF0000000000000 <= bits <= 0x4140000000000000):
        return False
    period = u.degree.to(angle.unit, 360.0)
    upper = float(limit.to_value(angle.unit))
    if period not in (360.0, 1296000.0, 2 * np.pi) or upper not in (period, period * 0.5):
        return False
    return _NATIVE_WRAP(angle.view(np.ndarray), upper, period)


@contextmanager
def scope():
    """Limit the installation to an owning main-thread context."""
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or getattr(_TRANSFORM, "__module__", None) != cartesian.__name__
        or getattr(_WRAP, "__module__", None) != Angle.__module__
        or any(
            vars(cls).get("to_cartesian") is not to
            or vars(cls).get("from_cartesian") is not fr
            or getattr(to, "__module__", None) != spherical.__name__
            or type(fr) is not classmethod
            or fr.__func__.__module__ != spherical.__name__
            for cls, to, fr in _METHODS
        )
        or _C.transform is not _TRANSFORM
        or Angle._wrap_at is not _WRAP
    ):
        yield
        return
    owner = object()

    def active():
        return (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and _C.transform is transform
            and Angle._wrap_at is wrap
            and acceleration_enabled()
        )

    @wraps(_TRANSFORM)
    def transform(self, matrix):
        if active():
            result = _cartesian(self, matrix)
            if result is not None:
                record_dispatch("coordinates.CartesianRepresentation.transform", "rust", "matrix")
                return result
            record_dispatch("coordinates.CartesianRepresentation.transform", "astropy", "reference")
        return _TRANSFORM(self, matrix)

    @wraps(_WRAP)
    def wrap(self, wrap_angle):
        if active():
            if _longitude(self, wrap_angle):
                record_dispatch("coordinates.Angle._wrap_at", "rust", "single turn")
                return None
            record_dispatch("coordinates.Angle._wrap_at", "astropy", "reference")
        return _WRAP(self, wrap_angle)

    def conversions(kind, to, fr):
        name = "coordinates." + kind.__name__
        original = fr.__func__

        @wraps(to)
        def forward(self):
            if active() and vars(kind).get("to_cartesian") is forward:
                result = _to_xyz(self, kind)
                if result is not None:
                    record_dispatch(name + ".to_cartesian", "rust", "spherical")
                    return result
                record_dispatch(name + ".to_cartesian", "astropy", "reference")
            return to(self)

        @classmethod
        @wraps(original)
        def inverse(cls, cart):
            if active() and cls is kind and vars(kind).get("from_cartesian") is inverse:
                result = _from_xyz(cls, cart)
                if result is not None:
                    record_dispatch(name + ".from_cartesian", "rust", "polar")
                    return result
                record_dispatch(name + ".from_cartesian", "astropy", "reference")
            return original(cls, cart)

        return forward, inverse

    pairs = [(kind, to, fr, *conversions(kind, to, fr)) for kind, to, fr in _METHODS]
    token = _ACTIVE.set(owner)
    try:
        _C.transform = transform
        Angle._wrap_at = wrap
        for kind, _, _, forward, inverse in pairs:
            kind.to_cartesian = forward
            kind.from_cartesian = inverse
        yield
    finally:
        _ACTIVE.reset(token)
        for kind, to, fr, forward, inverse in pairs:
            if vars(kind).get("to_cartesian") is forward:
                kind.to_cartesian = to
            if vars(kind).get("from_cartesian") is inverse:
                kind.from_cartesian = fr
        if _C.transform is transform:
            _C.transform = _TRANSFORM
        if Angle._wrap_at is wrap:
            Angle._wrap_at = _WRAP
