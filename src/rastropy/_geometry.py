"""Spherical conversions, Cartesian transforms and longitude wrapping for Astropy."""

import operator
import os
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
from astropy.units.quantity_helper.helpers import (
    helper_invariant,
    helper_multiplication,
    helper_twoarg_invariant,
)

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
_COMBINE = _C._combine_operation
_TRANSLATE = getattr(_native, "cartesian_translate", None)
_LENGTHS = (u.mm, u.cm, u.m, u.km, u.au, u.lyr, u.pc, u.kpc, u.Mpc)
_TRANSLATION_BINDINGS = tuple(
    (cls, key, getattr(cls, key))
    for cls, keys in (
        (_C, ("x", "y", "z", "components", "to_cartesian", "_raise_if_has_differentials")),
        (_Q, ("__new__", "__array_finalize__", "_set_unit", "value", "__add__", "__sub__")),
        (Distance, ("__array_finalize__", "__quantity_subclass__", "_set_unit", "value")),
        (quantity, ("converters_and_unit",)),
        (np, ("add", "subtract", "broadcast_arrays")),
    )
    for key in keys
)
_WRAP = Angle._wrap_at
_RXP = erfa.ufunc.rxp
_NATIVE_ROTATE = getattr(_native, "cartesian_rows", None)
_PRODUCT = getattr(_native, "cartesian_product", None)
_PRODUCTS = {
    "norm": (_C.norm, "pm", erfa.ufunc.pm, helper_invariant),
    "dot": (_C.dot, "pdp", erfa.ufunc.pdp, helper_multiplication),
    "cross": (_C.cross, "pxp", erfa.ufunc.pxp, helper_multiplication),
}
_TO_CARTESIAN = _C.to_cartesian
_CHECK_DIFFS = _C._raise_if_has_differentials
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
    if not (_MIN <= value.size <= _MAX and value.dtype is _F64 and value.flags.aligned):
        return False
    if not 1 <= value.ndim <= 3 or value.strides[-1] not in (8, 24):
        return False
    # Consecutive values or a single column of packed xyz in row-major
    # order. Decline singleton axes with ambiguous output layout.
    stride = value.strides[-1]
    for size, actual in zip(reversed(value.shape), reversed(value.strides)):
        if size < 2 or actual != stride:
            return False
        stride *= size
    return True


def _flat(value):
    if value is None or value.ndim == 1:
        return value
    return np.asarray(value).reshape(-1)


def _standard_quantity(q):
    return (
        (type(q) is _Q or type(q) is Distance)
        and _plain(q)
        and len(vars(q)) == 1
        and type(next(iter(vars(q)))) is str
        and "_unit" in vars(q)
        and type(q.unit) in (Unit, CompositeUnit, IrreducibleUnit, PrefixUnit)
    )


def _components(rep, *, allow_packed=True):
    if type(rep) is not _C:
        return None
    state = vars(rep)
    if any(type(k) is not str for k in state):
        return None
    if "_xyz" in state:
        if not allow_packed:
            return None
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
            or not 2 <= owner.ndim <= 4
            or owner.shape[-1] != 3
            or min(owner.shape) < 2
            or not _MIN <= owner.size // 3 <= _MAX
            or owner.dtype is not _F64
            or not owner.flags.aligned
            or not owner.flags.c_contiguous
            or any(type(k) is not str for k in vars(owner))
            or vars(owner).keys() != {"_unit"}
            or type(owner.unit) not in (Unit, CompositeUnit, IrreducibleUnit, PrefixUnit)
        ):
            return None
        packed = np.asarray(owner)
        return owner, packed[..., 0], packed[..., 1], packed[..., 2]
    if (
        state.keys() != {"_x", "_y", "_z", "_differentials"}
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


def _product(operation, left, right, workers):
    _, name, func, helper = _PRODUCTS[operation]
    if (
        type(left) is not _C
        or type(right) is not _C
        or _PRODUCT is None
        or getattr(_native, "cartesian_product", None) is not _PRODUCT
        or getattr(cartesian.erfa_ufunc, name, None) is not func
        or dict.get(UFUNC_HELPERS, func) is not helper
        or _C.to_cartesian is not _TO_CARTESIAN
        or _C._raise_if_has_differentials is not _CHECK_DIFFS
        or _C.attr_classes is not _ATTRS
        or _ATTRS != {"x": _Q, "y": _Q, "z": _Q}
        or not _supported()
    ):
        return None
    # ERFA can read the packed cache directly. Splitting its columns and
    # validating each row tripled norm time on a 4096² SDO/AIA grid.
    a = _components(left, allow_packed=operation != "norm")
    b = a if left is right else _components(right)
    if a is None or b is None or a[1].shape != b[1].shape:
        return None
    # Mixed Distance/Quantity length products yield plain area quantities.
    # For other units the subclass chosen by np.stack can be significant.
    if operation != "norm" and (type(a[0]) is Distance or type(b[0]) is Distance):
        if not all(
            any(q.unit is unit for unit in (u.m, u.km, u.au, u.pc, u.kpc, u.Mpc))
            for q in (a[0], b[0])
        ):
            return None
    shape = a[1].shape
    out = np.empty((*shape, 3) if operation == "cross" else shape)
    values = tuple(_flat(x) for x in (*a[1:], *b[1:]))
    if not _PRODUCT(*values, out.reshape(-1), operation, workers):
        return None
    unit = a[0].unit if operation == "norm" else a[0].unit * b[0].unit
    result = a[0]._result_as_quantity(out, unit, None)
    # Match the reference constructor's default copy and its packed cache.
    return _C(result, xyz_axis=-1) if operation == "cross" else result


def _position(rep):
    # Addition reads the live components, even when a packed cache exists.
    state = vars(rep)
    keys = {"_x", "_y", "_z", "_differentials"}
    if (
        any(type(k) is not str for k in state)
        or state.keys() not in (keys, keys | {"_xyz", "_xyz_axis"})
        or type(state["_differentials"]) is not dict
        or state["_differentials"]
    ):
        return None
    values = tuple(state[k] for k in ("_x", "_y", "_z"))
    for q in values:
        if (
            (type(q) is not _Q and type(q) is not Distance)
            or q.dtype is not _F64
            or not q.flags.aligned
            or len(vars(q)) != 1
            or type(next(iter(vars(q)))) is not str
            or "_unit" not in vars(q)
            or q.shape != values[0].shape
            or (q.ndim and not _plain(q))
        ):
            return None
    return values


def _translate(left, right, subtract, workers):
    if (
        type(left) is not _C
        or type(right) is not _C
        or _TRANSLATE is None
        or getattr(_native, "cartesian_translate", None) is not _TRANSLATE
        or _C.attr_classes is not _ATTRS
        or _ATTRS != {"x": _Q, "y": _Q, "z": _Q}
        or dict.get(UFUNC_HELPERS, np.subtract if subtract else np.add)
        is not helper_twoarg_invariant
        or not _supported()
        or any(getattr(cls, key, None) is not obj for cls, key, obj in _TRANSLATION_BINDINGS)
    ):
        return None
    a = _position(left)
    b = a if left is right else _position(right)
    if a is None or b is None:
        return None
    shape = a[0].shape or b[0].shape
    if not shape or (b[0].ndim and b[0].shape != shape):
        return None
    scales, classes = [], []
    for x, y in zip(a, b, strict=True):
        unit, other = x.unit, y.unit
        # Distance takes precedence for this component only. A common
        # observer vector has two plain components and a Distance along z.
        cls = Distance if type(x) is Distance or type(y) is Distance else _Q
        if (
            cls is _Q
            and unit is other
            and type(unit) in (Unit, CompositeUnit, IrreducibleUnit, PrefixUnit)
        ):
            scales.append(1.0)
        elif all(any(v is allowed for allowed in _LENGTHS) for v in (unit, other)):
            scales.append(other._to(unit))
        else:
            return None
        classes.append(cls)

    # Astropy copies each sum into a Quantity owning its own storage.
    # Allocate that storage directly so there is no intermediate vector.
    out = tuple(np.ndarray.__new__(cls, shape, dtype=_F64) for cls in classes)
    for q, x in zip(out, a, strict=True):
        q._set_unit(x.unit)

    def flat(values):
        return tuple(np.asarray(v).reshape(-1) for v in values)

    if not _TRANSLATE(flat(a), flat(b), flat(out), scales, subtract, workers):
        return None
    return _C(*out, copy=False)


def _cartesian(rep, matrix, workers=1):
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
    output = np.empty((*x.shape, 3), dtype=_F64)
    if not _NATIVE_ROTATE(_flat(x), _flat(y), _flat(z), values, output.reshape(-1, 3), workers):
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


def _to_xyz(rep, kind, workers):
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
    out = np.empty((*a.shape, 3), dtype=_F64)
    if not _FORWARD(_flat(a), _flat(b), _flat(radius), scales, out.reshape(-1, 3), workers):
        return None
    p = a._result_as_quantity(out, u.one if unit_sphere else radius.unit, None)
    # Longitude.__array_ufunc__ strips its subclass on angular output.
    # A spherical distance can itself be an angle.
    if type(p) is Longitude:
        p = p.view(Angle)
    return _C(p, xyz_axis=-1, copy=False)


def _from_xyz(cls, cart, workers):
    if (
        type(cart) is not _C
        or _INVERSE is None
        or getattr(_native, "polar_rows", None) is not _INVERSE
        or not _converter_ready("c2s" if cls is _U else "p2s")
    ):
        return None
    data = _components(cart)
    if data is None:
        return None
    owner, x, y, z = data
    shape = x.shape
    a, b = np.empty(shape), np.empty(shape)
    r = None if cls is _U else np.empty(shape)
    if not _INVERSE(_flat(x), _flat(y), _flat(z), _flat(a), _flat(b), _flat(r), workers):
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
    return _NATIVE_WRAP(angle.view(np.ndarray).reshape(-1), upper, period)


def _limit(workers):
    if workers is not None:
        return workers
    limit = 8
    for name in ("OMP_NUM_THREADS", "RAYON_NUM_THREADS"):
        value = os.environ.get(name, "").split(",")[0].strip()
        if value.isascii() and value.isdecimal() and len(value) < 10 and int(value) > 0:
            limit = min(limit, int(value))
    return limit


@contextmanager
def scope(workers=None):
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
        or any(
            vars(_C).get(key) is not method or method.__module__ != cartesian.__name__
            for key, (method, *_) in _PRODUCTS.items()
        )
    ):
        yield
        return
    owner = object()
    limit = _limit(workers)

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
            result = _cartesian(self, matrix, limit)
            if result is not None:
                record_dispatch("coordinates.CartesianRepresentation.transform", "rust", "matrix")
                return result
            record_dispatch("coordinates.CartesianRepresentation.transform", "astropy", "reference")
        return _TRANSFORM(self, matrix)

    @wraps(_COMBINE)
    def combine(self, op, other, reverse=False):
        if (
            (op is operator.add or op is operator.sub)
            and type(reverse) is bool
            and active()
            and _C._combine_operation is combine
        ):
            left, right = (other, self) if reverse else (self, other)
            result = _translate(left, right, op is operator.sub, limit)
            if result is not None:
                record_dispatch("coordinates.CartesianRepresentation." + op.__name__, "rust", "xyz")
                return result
        return _COMBINE(self, op, other, reverse=reverse)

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
                result = _to_xyz(self, kind, limit)
                if result is not None:
                    record_dispatch(name + ".to_cartesian", "rust", "spherical")
                    return result
                record_dispatch(name + ".to_cartesian", "astropy", "reference")
            return to(self)

        @classmethod
        @wraps(original)
        def inverse(cls, cart):
            if active() and cls is kind and vars(kind).get("from_cartesian") is inverse:
                result = _from_xyz(cls, cart, limit)
                if result is not None:
                    record_dispatch(name + ".from_cartesian", "rust", "polar")
                    return result
                record_dispatch(name + ".from_cartesian", "astropy", "reference")
            return original(cls, cart)

        return forward, inverse

    def product(key, original):
        name = "coordinates.CartesianRepresentation." + key

        def attempt(left, right):
            if active() and vars(_C).get(key) is wrapper:
                answer = _product(key, left, right, limit)
                if answer is not None:
                    record_dispatch(name, "rust", "components")
                    return answer
                record_dispatch(name, "astropy", "reference")
            return None

        if key == "norm":

            @wraps(original)
            def wrapper(self):
                answer = attempt(self, self)
                return original(self) if answer is None else answer
        else:

            @wraps(original)
            def wrapper(self, other):
                answer = attempt(self, other)
                return original(self, other) if answer is None else answer

        return wrapper

    products = [(key, f, product(key, f)) for key, (f, *_) in _PRODUCTS.items()]
    pairs = [(kind, to, fr, *conversions(kind, to, fr)) for kind, to, fr in _METHODS]
    from . import _sky_offsets

    sky = _sky_offsets.SkyCoord
    offsets = _sky_offsets.wrapper(active, limit, pairs)
    original_match = sky.match_to_catalog_sky

    @wraps(original_match)
    def match_to_catalog_sky(self, catalogcoord, nthneighbor=1):
        if active() and sky.match_to_catalog_sky is match_to_catalog_sky:
            from .coordinates.matching import _fresh_match

            result = _fresh_match(self, catalogcoord, nthneighbor, "_kdtree_sky", limit)
            if result is not None:
                return result
        return original_match(self, catalogcoord, nthneighbor=nthneighbor)

    token = _ACTIVE.set(owner)
    try:
        if (
            getattr(original_match, "__module__", None) == sky.__module__
            and getattr(getattr(original_match, "__code__", None), "co_name", None)
            == "match_to_catalog_sky"
        ):
            sky.match_to_catalog_sky = match_to_catalog_sky
        if _sky_offsets._STANDARD and sky.spherical_offsets_to is _sky_offsets._ORIGINAL:
            sky.spherical_offsets_to = offsets
        if _C._combine_operation is _COMBINE and _COMBINE.__module__ == cartesian.__name__:
            _C._combine_operation = combine
        _C.transform = transform
        Angle._wrap_at = wrap
        for key, _, wrapper in products:
            setattr(_C, key, wrapper)
        for kind, _, _, forward, inverse in pairs:
            kind.to_cartesian = forward
            kind.from_cartesian = inverse
        yield
    finally:
        _ACTIVE.reset(token)
        if sky.match_to_catalog_sky is match_to_catalog_sky:
            sky.match_to_catalog_sky = original_match
        if sky.spherical_offsets_to is offsets:
            sky.spherical_offsets_to = _sky_offsets._ORIGINAL
        for key, original, wrapper in products:
            if vars(_C).get(key) is wrapper:
                setattr(_C, key, original)
        for kind, to, fr, forward, inverse in pairs:
            if vars(kind).get("to_cartesian") is forward:
                kind.to_cartesian = to
            if vars(kind).get("from_cartesian") is inverse:
                kind.from_cartesian = fr
        if _C._combine_operation is combine:
            _C._combine_operation = _COMBINE
        if _C.transform is transform:
            _C.transform = _TRANSFORM
        if Angle._wrap_at is wrap:
            Angle._wrap_at = _WRAP
