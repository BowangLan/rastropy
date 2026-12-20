"""Batch unit-spherical representation changes while Astropy owns epoch propagation."""

import sys
import threading
import weakref
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache, wraps
from hashlib import sha256
from pathlib import Path
from types import BuiltinFunctionType, FunctionType

import astropy
import erfa
import numpy as np
from astropy import units as u
from astropy.coordinates import (
    Angle,
    CartesianRepresentation,
    Latitude,
    Longitude,
    SphericalCosLatDifferential,
    SphericalDifferential,
    SphericalRepresentation,
    UnitSphericalCosLatDifferential,
    UnitSphericalRepresentation,
)
from astropy.coordinates.representation import base, cartesian, spherical
from astropy.units.quantity_helper import erfa as erfa_helpers
from astropy.units.quantity_helper.converters import UFUNC_HELPERS, UfuncHelpers
from astropy.units.quantity_helper.helpers import (
    get_converters_and_unit,
    helper_division,
    helper_invariant,
    helper_multiplication,
    helper_radian_to_dimensionless,
)

from rastropy import _geometry, _native, _quantity_scope
from rastropy._config import acceleration_enabled, record_dispatch
from rastropy._coordinate_text import _ANGLE_DESCRIPTOR
from rastropy._unit_system import _equivalencies

_UNIT = UnitSphericalRepresentation
_SPH = SphericalRepresentation
_PAIR = UnitSphericalCosLatDifferential
_PLAIN = SphericalDifferential
_COS = SphericalCosLatDifferential
_QUANTITY = u.Quantity
_ORIGINAL = _UNIT.represent_as
_NATIVE = getattr(_native, "motion_components", None)
_NAME = "coordinates.UnitSphericalRepresentation.represent_as"
_ACTIVE = ContextVar("rastropy_space_motion", default=None)
_MIN = 1024
_MAX = 1 << 24
_F64 = np.dtype("f8")
_METHODS = tuple(
    (owner, key, getattr(owner, key))
    for owner, names in (
        (_UNIT, ("unit_vectors", "scale_factors", "to_cartesian", "_re_represent_differentials")),
        (_SPH, ("unit_vectors", "scale_factors", "represent_as")),
        (_PAIR, ("to_cartesian", "represent_as", "d_lon_coslat", "d_lat")),
        (_PLAIN, ("__init__", "represent_as", "d_lon", "d_lat", "d_distance")),
        (_COS, ("__init__", "represent_as", "d_lon_coslat", "d_lat", "d_distance")),
        (base.BaseRepresentation, ("represent_as", "_re_represent_differentials")),
        (base.BaseDifferential, ("to_cartesian", "represent_as")),
        (CartesianRepresentation, ("dot", "to_cartesian", "__add__", "__mul__", "__truediv__")),
        (Longitude, ("__new__", "_wrap_at", "_default_wrap_angle")),
        (Latitude, ("__new__", "_validate_angles")),
        (Angle, ("_wrap_at",)),
        (spherical, ("erfa_ufunc", "CartesianRepresentation")),
        (cartesian, ("erfa_ufunc",)),
        (np, ("sin", "cos", "negative", "multiply", "add", "divide", "asarray")),
        (u, ("deg", "rad", "mas", "yr", "one", "Quantity", "get_current_unit_registry")),
        (erfa.ufunc, ("s2c", "p2s", "pdp")),
        (UfuncHelpers, ("__missing__", "import_module")),
    )
    for key in names
) + (
    (Angle, "__new__", getattr(_ANGLE_DESCRIPTOR, "__func__", None)),
    (_QUANTITY, "__new__", _quantity_scope._NEW),
    (_QUANTITY, "__array_function__", _quantity_scope._ORIGINAL),
)
_CLASS_METHODS = tuple(
    (owner, key, getattr(getattr(owner, key), "__func__", None))
    for owner, key in (
        (_PAIR, "_get_base_vectors"),
        (_PLAIN, "_get_base_vectors"),
        (_SPH, "from_cartesian"),
        (_PLAIN, "from_cartesian"),
        (base.BaseDifferential, "from_cartesian"),
    )
)
_FIELDS = tuple(
    (cls, tuple(cls.attr_classes.items())) for cls in (_UNIT, _SPH, _PAIR, _PLAIN, _COS)
)


def _pinned():
    sources = (
        (base, "06f48eddccd9e0fb0b12fcb7e4bbba327816797941b57e142176c9b31c0974ed"),
        (spherical, "6d48627174e6b86a0a5da4d753fb93fbaa8b0d62375e00a2a0726871438e73e9"),
        (cartesian, "47926c82a9ae0033fef8c5c97de3ad58cc1d31c1d71ff7f2a320f5242248c218"),
    )
    try:
        return all(sha256(Path(x.__file__).read_bytes()).hexdigest() == h for x, h in sources)
    except (OSError, TypeError):
        return False


_SUPPORTED = (
    sys.implementation.name == "cpython"
    and sys.version_info[:2] == (3, 12)
    and sys.byteorder == "little"
    and astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and erfa.__version__ == "2.0.1.5"
    and erfa.version.erfa_version == "2.0.1"
    and type(_NATIVE) is BuiltinFunctionType
    and _NATIVE.__self__ is _native
    and _NATIVE.__name__ == "motion_components"
    and type(_ORIGINAL) is FunctionType
    and _ORIGINAL.__module__ == spherical.__name__
    and _ORIGINAL.__qualname__ == "UnitSphericalRepresentation.represent_as"
    and not hasattr(_ORIGINAL, "__wrapped__")
    and _pinned()
)


def _live():
    return (
        acceleration_enabled()
        and getattr(_native, "motion_components", None) is _NATIVE
        and _geometry._supported()
        and threading.current_thread() is threading.main_thread()
        and _equivalencies() is not None
        and all(getattr(owner, key, None) is fn for owner, key, fn in _METHODS)
        and all(
            fn is not None and getattr(getattr(owner, key, None), "__func__", None) is fn
            for owner, key, fn in _CLASS_METHODS
        )
        and all(
            type(cls.attr_classes) is dict and tuple(cls.attr_classes.items()) == fields
            for cls, fields in _FIELDS
        )
        and u.deg._to(u.rad) == float.fromhex("0x1.1df46a2529d39p-6")
        and Longitude._default_wrap_angle.unit is u.deg
        and Longitude._default_wrap_angle.value == 360.0
        and dict.get(UFUNC_HELPERS, np.add) is get_converters_and_unit
        and dict.get(UFUNC_HELPERS, np.multiply) is helper_multiplication
        and dict.get(UFUNC_HELPERS, np.divide) is helper_division
        and dict.get(UFUNC_HELPERS, np.negative) is helper_invariant
        and dict.get(UFUNC_HELPERS, np.sin) is helper_radian_to_dimensionless
        and dict.get(UFUNC_HELPERS, np.cos) is helper_radian_to_dimensionless
    )


def _helpers():
    # A valid representation change always starts with this s2c lookup.
    # Let the normal lazy importer run, then check all three converters.
    if erfa.ufunc.s2c not in UFUNC_HELPERS:
        modules = UFUNC_HELPERS.modules
        spec = modules.get("erfa.ufunc")
        if (
            type(UFUNC_HELPERS) is not UfuncHelpers
            or next(iter(modules), None) != "erfa.ufunc"
            or type(spec) is not dict
            or spec.get("importer") is not erfa_helpers.get_erfa_helpers
            or "s2c" not in spec.get("names", ())
            or erfa.ufunc.s2c in UFUNC_HELPERS.UNSUPPORTED
        ):
            return False
        UFUNC_HELPERS[erfa.ufunc.s2c]
    return (
        _geometry._converter_ready("s2c")
        and _geometry._converter_ready("p2s")
        and dict.get(UFUNC_HELPERS, erfa.ufunc.pdp) is helper_multiplication
    )


def _vector(q, cls, n):
    return (
        type(q) is cls
        and q.dtype is _F64
        and q.shape == (n,)
        and q.strides == (8,)
        and q.flags.aligned
        and vars(q).keys() == ({"_unit", "_wrap_angle"} if cls is Longitude else {"_unit"})
    )


def _rate(value, n):
    if not _vector(value, _QUANTITY, n):
        return False
    unit = value.unit
    if type(unit) is not u.CompositeUnit:
        return False
    return (
        unit.scale == 1.0
        and len(unit.bases) == 2
        and unit.bases[0] is u.mas
        and unit.bases[1] is u.yr
        and unit.powers == [1, -1]
    )


def _materialize(arrays, rate):
    x, y, z = arrays[:3]
    rep = _SPH(x << u.rad, y << u.rad, z << u.one, copy=False)
    if rate is not None:
        # Keep the two angular units distinct as in the two dot products.
        velocity = rate / u.rad
        rep._differentials = {
            "s": _PLAIN(
                arrays[3] << (velocity * u.rad),
                arrays[4] << (velocity * u.rad),
                arrays[5] << (velocity * u.one),
                copy=False,
            ),
        }
    return rep


@cache
def _math_matches():
    """Check local trigonometry, cartesian round trips and the tangent basis."""
    lon = np.linspace(0.0, 359.75, 257)
    lat = np.linspace(-89.95, 89.95, lon.size)
    lon[:5] = [-0.0, 0.0, 90.0, 180.0, 270.0]
    lat[:5] = [0.0, -0.0, 0.0, 45.0, -45.0]
    p = np.linspace(-723.0, 523.0, lon.size)
    q = np.linspace(815.75, -406.5, lon.size)
    p[:3], q[:3] = [-0.0, 0.0, 1.25], [0.0, -0.0, -1.75]
    rate = u.mas / u.yr
    for flag, unit in ((True, u.deg), (False, u.rad)):
        a, b = (lon, lat) if flag else (np.deg2rad(lon), np.deg2rad(lat))
        vel = _PAIR(p << rate, q << rate)
        original = _UNIT(a << unit, b << unit, differentials=vel)
        ref = _ORIGINAL(original, _SPH, _PLAIN)
        raw = _NATIVE(a, b, flag, p, q)
        if raw is None:
            return False
        trial = _materialize(raw, rate)
        for x, y in ((ref, trial), (ref.differentials["s"], trial.differentials["s"])):
            for key in x.components:
                if np.asarray(getattr(x, key)).tobytes() != np.asarray(getattr(y, key)).tobytes():
                    return False
    return True


def _convert(obj, target):
    v = vars(obj)
    if v.keys() != {"_lon", "_lat", "_differentials"}:
        return None
    lon, lat, diffs = v["_lon"], v["_lat"], v["_differentials"]
    if type(lon) is not Longitude or lon.ndim != 1 or type(diffs) is not dict:
        return None
    n = lon.size
    if (
        not _MIN <= n <= _MAX
        or not _vector(lon, Longitude, n)
        or not _vector(lat, Latitude, n)
        or lon.unit is not lat.unit
        or (lon.unit is not u.rad and lon.unit is not u.deg)
        or type(lon.wrap_angle) is not Angle
        or lon.wrap_angle.unit is not u.deg
        or lon.wrap_angle.ndim != 0
        or lon.wrap_angle.value != 360.0
        or diffs.keys() != {"s"}
    ):
        return None
    diff = diffs["s"]
    rates, unit = (), None
    if type(diff) is _PAIR and target is _PLAIN:
        fields = vars(diff)
        if fields.keys() != {"_d_lon_coslat", "_d_lat"}:
            return None
        p, q = fields["_d_lon_coslat"], fields["_d_lat"]
        if not _rate(p, n) or not _rate(q, n):
            return None
        rates, unit = (np.asarray(p), np.asarray(q)), p.unit
    elif (type(diff) is _PLAIN or type(diff) is _COS) and target is _COS:
        components = (
            "_d_lon" if type(diff) is _PLAIN else "_d_lon_coslat",
            "_d_lat",
            "_d_distance",
        )
        if lon.unit is not u.rad or vars(diff).keys() != set(components):
            return None
        if not all(_vector(vars(diff)[k], _QUANTITY, n) for k in components):
            return None
    else:
        return None
    if not _helpers() or not _math_matches():
        return None
    arrays = _NATIVE(np.asarray(lon), np.asarray(lat), lon.unit is u.deg, *rates)
    if arrays is None:
        return None
    result = _materialize(arrays, unit)
    if not rates:
        # The original differential method decides whether to convert the
        # velocity or preserve the original object and its aliases.
        result._differentials = obj._re_represent_differentials(result, target)
    return result


@contextmanager
def scope():
    """Replace only UnitSphericalRepresentation.represent_as for synchronous calls."""
    if (
        not _SUPPORTED
        or _UNIT.represent_as is not _ORIGINAL
        or _ACTIVE.get() is not None
        or not _native.short_stack_fp_supported()
        or not _live()
    ):
        yield
        return
    owner = object()

    @wraps(_ORIGINAL)
    def represent_as(*args, **kwargs):
        if (
            len(args) == 3
            and not kwargs
            and type(args[0]) is _UNIT
            and args[1] is _SPH
            and (args[2] is _PLAIN or args[2] is _COS)
            and _ACTIVE.get() is owner
            and _UNIT.represent_as is current()
            and _live()
        ):
            result = _convert(args[0], args[2])
            if result is not None:
                reason = "position and rates" if args[2] is _PLAIN else "position"
                record_dispatch(_NAME, "rust", reason)
                return result
            record_dispatch(_NAME, "astropy", "outside fast domain")
        return _ORIGINAL(*args, **kwargs)

    current = weakref.ref(represent_as)
    token = _ACTIVE.set(owner)
    try:
        _UNIT.represent_as = represent_as
        yield
    finally:
        if _UNIT.represent_as is represent_as:
            _UNIT.represent_as = _ORIGINAL
        _ACTIVE.reset(token)
