"""Guard the EarthLocation classmethod without replacing its result class."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache, wraps

import astropy
import erfa
import numpy as np
from astropy import units as u
from astropy.coordinates import Angle, EarthLocation, Latitude, Longitude, earth
from astropy.coordinates.representation import geodetic

from rastropy import _native, _quantity_scope
from rastropy._config import acceleration_enabled, record_dispatch
from rastropy._coordinate_text import _ANGLE_DESCRIPTOR
from rastropy._unit_system import _equivalencies

_ACTIVE = ContextVar("rastropy_geodetic", default=None)
_ORIGINAL = vars(EarthLocation).get("from_geodetic")
_FROM = getattr(_ORIGINAL, "__func__", None)
_XYZ = getattr(_native, "geodetic_xyz", None)
_NAME = "coordinates.EarthLocation.from_geodetic"
_MAX_ROWS = 1 << 24
_PARAMETERS = ("lon", "lat", "height", "ellipsoid")
_MODELS = {
    "WGS84": (0, geodetic.WGS84GeodeticRepresentation, 6378137.0, 1 / 298.257223563),
    "GRS80": (1, geodetic.GRS80GeodeticRepresentation, 6378137.0, 1 / 298.257222101),
    "WGS72": (2, geodetic.WGS72GeodeticRepresentation, 6378135.0, 1 / 298.26),
}
_DTYPE = EarthLocation._location_dtype
_WRAP = Longitude._default_wrap_angle
_UNIT = u.Quantity
_ASARRAY = np.asarray
_NATIVE = np.dtype("f8")
_ERRORS = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_METHODS = tuple(
    (owner, key, getattr(owner, key))
    for owner, names in (
        (earth, ("_check_ellipsoid", "ELLIPSOIDS", "Angle", "Latitude")),
        (Angle, ("wrap_at", "_wrap_at")),
        (Longitude, ("__new__", "_wrap_at", "_default_wrap_angle")),
        (Latitude, ("__new__", "_validate_angles")),
        (_UNIT, ("__array_finalize__", "__array_ufunc__", "to", "to_value", "value")),
        (EarthLocation, ("__array_finalize__", "reshape", "view", "_location_dtype")),
        (u, ("Quantity", "m", "km", "deg", "degree", "rad", "get_current_unit_registry")),
        (geodetic, ("erfa", "Longitude", "Latitude", "CartesianRepresentation")),
        (geodetic.CartesianRepresentation, ("get_xyz", "__init__")),
        (erfa, ("gd2gce",)),
        (erfa.ufunc, ("gd2gce",)),
        (np, ("asarray", "ascontiguousarray", "deg2rad")),
    )
    for key in names
) + (
    # The module may first be imported from inside the angle-list or
    # quantity scope. Never retain those temporary bindings as originals.
    (Angle, "__new__", getattr(_ANGLE_DESCRIPTOR, "__func__", None)),
    (_UNIT, "__new__", _quantity_scope._NEW),
    (_UNIT, "__array_function__", _quantity_scope._ORIGINAL),
)
_INIT = geodetic.BaseGeodeticRepresentation.__init__
_CARTESIAN = geodetic.BaseGeodeticRepresentation.to_cartesian
_FIELDS = {name: (cls.lon, cls.lat, cls.height) for name, (_, cls, _, _) in _MODELS.items()}
_SUPPORTED = (
    sys.implementation.name == "cpython"
    and sys.version_info[:2] == (3, 12)
    and sys.byteorder == "little"
    and astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and erfa.__version__ == "2.0.1.5"
    and erfa.version.erfa_version == "2.0.1"
    and type(_ORIGINAL) is classmethod
    and getattr(_FROM, "__module__", None) == earth.__name__
    and getattr(_FROM, "__qualname__", None) == "EarthLocation.from_geodetic"
    and not hasattr(_FROM, "__wrapped__")
    and _XYZ is not None
)


@cache
def _math_matches():
    """Check the local math library on a small probe before the first native result."""
    lon = np.array([0.0, -0.0, -1e-18, 0.125, -155.47, -180.0, 250.0, -360.0])
    lat = np.array([-0.0, -90.0, 90.0, 0.0, 19.82, 35.51, -12.45, 67.2])
    h = np.array([0.0, 123.0, -999.0, 8.0, 4139.0, 200.0, 535815.75, 12345.6])
    angle = np.array([0.0, 0.0, 0.0, 0.125, -155.47 + 360, 180.0, 250.0, 0.0])
    for model, _, radius, flattening in _MODELS.values():
        ref, status = erfa.ufunc.gd2gce(radius, flattening, np.deg2rad(angle), np.deg2rad(lat), h)
        test = _XYZ(lon, lat, h, model, 0)
        if test is None or status.any() or ref.tobytes() != test.tobytes():
            return False
    return True


def _constant(q, unit, value):
    return (
        type(q) is _UNIT
        and q.unit is unit
        and q.shape == ()
        and q.dtype == _NATIVE
        and q.value == value
    )


def _live(name, cls, radius, flattening):
    # The registry can change at run time, including the attributes of
    # the selected ellipsoid. A nonstandard conversion belongs to Astropy.
    return (
        acceleration_enabled()
        and getattr(_native, "geodetic_xyz", None) is _XYZ
        and np.geterr() == _ERRORS
        and all(getattr(owner, key, None) is fn for owner, key, fn in _METHODS)
        # Cosmology registers a redshift-only identity on import. It has
        # no effect on angle or length scales. Other equivalencies delegate.
        and _equivalencies() is not None
        and earth.ELLIPSOIDS.get(name) is cls
        and cls.__init__ is _INIT
        and cls.to_cartesian is _CARTESIAN
        and _ordinary_fields(name, cls)
        and _constant(getattr(cls, "_equatorial_radius", None), u.m, radius)
        and _constant(getattr(cls, "_flattening", None), u.one, flattening)
        and type(_WRAP) is Angle
        and _WRAP.unit is u.deg
        and _WRAP.shape == ()
        and _WRAP.value == 360.0
        and _DTYPE.names == ("x", "y", "z")
    )


def _ordinary_fields(name, cls):
    # The field constructors are held in a mutable mapping. An extension
    # may change one on the existing class without replacing the class.
    fields = getattr(cls, "attr_classes", None)
    lon, lat, height = _FIELDS[name]
    return (
        type(fields) is dict
        and tuple(fields) == ("lon", "lat", "height")
        and fields["lon"] is Longitude
        and fields["lat"] is Latitude
        and fields["height"] is _UNIT
        and vars(cls).get("lon") is lon
        and vars(cls).get("lat") is lat
        and vars(cls).get("height") is height
    )


def _array(value, standard, alternate, bit):
    cls = type(value)
    mode = 0
    if cls is _UNIT:
        state = vars(value)
        if len(state) != 1 or "_unit" not in state:
            return None
        unit = value.unit
        if unit is alternate:
            mode = bit
        elif unit is not standard:
            return None
        a = _ASARRAY(value)
    elif cls is np.ndarray or cls is float or cls is np.float64:
        a = _ASARRAY(value)
    elif cls is int and -(1 << 53) <= value <= 1 << 53:
        a = _ASARRAY(value, dtype=_NATIVE)
    else:
        return None
    if (
        a.dtype != _NATIVE
        or a.dtype.metadata is not None
        or a.ndim > 1
        or not 1 <= a.size <= _MAX_ROWS
        or not a.flags.aligned
    ):
        return None
    if not a.flags.c_contiguous:
        a = np.ascontiguousarray(a)
    return a, mode


def _convert(lon, lat, height=0.0, ellipsoid=None):
    name = EarthLocation._ellipsoid if ellipsoid is None else ellipsoid
    if type(name) is not str or name not in _MODELS:
        return None
    model, cls, radius, flattening = _MODELS[name]
    if not _live(name, cls, radius, flattening) or not _math_matches():
        return None
    x = _array(lon, u.deg, u.rad, 1)
    if x is None:
        return None
    y = _array(lat, u.deg, u.rad, 2)
    if y is None:
        return None
    h = _array(height, u.m, u.km, 4)
    if h is None:
        return None
    xyz = _XYZ(x[0], y[0], h[0], model, x[1] | y[1] | h[1])
    if xyz is None:
        return None
    # Preserve the Quantity and EarthLocation views leading back to
    # an independent NumPy owner, including the scalar (3,) layout.
    vector = xyz.view(_UNIT)
    vector._unit = u.km if h[1] else u.m
    location = vector.view(_DTYPE, EarthLocation).reshape(xyz.shape[:-1])
    location._ellipsoid = name
    return location


def _call(args, kwargs):
    if not 3 <= len(args) + len(kwargs) <= 5:
        return None
    if kwargs:
        if not all(type(k) is str and k in _PARAMETERS[len(args) - 1 :] for k in kwargs):
            return None
        if (len(args) < 2 and "lon" not in kwargs) or (len(args) < 3 and "lat" not in kwargs):
            return None
    return _convert(*args[1:], **kwargs)


@contextmanager
def scope():
    """Use Rust for compatible geodetic conversions made through the original class."""
    if (
        not _SUPPORTED
        or not acceleration_enabled()
        or not _native.short_stack_fp_supported()
        or threading.current_thread() is not threading.main_thread()
        or vars(EarthLocation).get("from_geodetic") is not _ORIGINAL
    ):
        yield
        return

    owner = object()

    @wraps(_FROM)
    def create(*args, **kwargs):
        if (
            args
            and args[0] is EarthLocation
            and _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and vars(EarthLocation).get("from_geodetic") is descriptor
        ):
            result = _call(args, kwargs)
            if result is not None:
                record_dispatch(_NAME, "rust", "ellipsoid")
                return result
            record_dispatch(_NAME, "astropy", "outside fast domain")
        return _FROM(*args, **kwargs)

    descriptor = classmethod(create)
    token = _ACTIVE.set(owner)
    try:
        EarthLocation.from_geodetic = descriptor
        yield
    finally:
        _ACTIVE.reset(token)
        if vars(EarthLocation).get("from_geodetic") is descriptor:
            EarthLocation.from_geodetic = _ORIGINAL
