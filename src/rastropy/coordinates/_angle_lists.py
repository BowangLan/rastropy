"""Batch homogeneous scalar lists through the original Angle constructors."""

import sys
import threading
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from itertools import repeat, starmap

import astropy
import numpy as np
from astropy import units as u
from astropy.coordinates import Angle, Latitude, Longitude
from astropy.coordinates.angles import core
from astropy.units import Quantity, SpecificTypeQuantity
from astropy.units.quantity_helper.function_helpers import FUNCTION_HELPERS

from rastropy import _native, _quantity_scope
from rastropy._config import acceleration_enabled, record_dispatch
from rastropy._coordinate_text import _ANGLE_DESCRIPTOR

_ACTIVE = ContextVar("rastropy_angle_lists", default=None)
_NUMBERS = getattr(_native, "angle_numbers", None)
_COLLECT = getattr(_native, "quantity_collect", None)
_NORMALIZE = Angle._convert_unit_to_angle_unit
_ORIGINAL = _ANGLE_DESCRIPTOR
_NEW = getattr(_ORIGINAL, "__func__", None)
_WRAP = Longitude._default_wrap_angle
_SET_UNIT = Angle._set_unit
_DEG = u.deg
_ALLOWED = {
    "deg": u.deg,
    "degree": u.deg,
    "rad": u.rad,
    "hourangle": u.hourangle,
    "arcmin": u.arcmin,
    "arcsec": u.arcsec,
    "mas": u.mas,
}
_BINDINGS = (
    (Angle, "_convert_unit_to_angle_unit"),
    (Angle, "_set_unit"),
    (Longitude, "__new__"),
    (Longitude, "_wrap_at"),
    (Longitude, "wrap_angle"),
    (Latitude, "__new__"),
    (Latitude, "_validate_angles"),
    (SpecificTypeQuantity, "_set_unit"),
    (SpecificTypeQuantity, "__quantity_subclass__"),
    (Quantity, "_set_unit"),
    (u, "Unit"),
    (u, "get_current_unit_registry"),
    (np, "array"),
    (np, "stack"),
    (np, "concatenate"),
    (np, "iterable"),
    (np, "isfinite"),
    (np, "any"),
)
_CLASSES = (Angle, Latitude, Longitude)
_COMPONENTS = (
    "__getattribute__",
    "__array_finalize__",
    "__array_ufunc__",
    "__getitem__",
    "ndim",
    "view",
    "to",
    "to_value",
    "unit",
    "value",
    "_new_view",
)
_METHODS = tuple(
    (owner, key, getattr(owner, key))
    for owner, key in (*_BINDINGS, *((t, k) for t in (*_CLASSES, Quantity) for k in _COMPONENTS))
) + (
    # QuantityScope may already be active on first import. Verify the
    # bindings inherited by Angle against its saved unpatched methods.
    (Quantity, "__new__", _quantity_scope._NEW),
    *((t, "__array_function__", _quantity_scope._ORIGINAL) for t in (*_CLASSES, Quantity)),
    *((t, "__iter__", _quantity_scope._ITER) for t in (*_CLASSES, Quantity)),
    *((t, "_set_unit", _SET_UNIT) for t in (Latitude, Longitude)),
    *((t, "_convert_unit_to_angle_unit", _NORMALIZE) for t in (Latitude, Longitude)),
)
_JOIN = FUNCTION_HELPERS[np.concatenate]
_SUPPORTED = (
    sys.implementation.name == "cpython"
    and sys.version_info[:2] == (3, 12)
    and astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and sys.byteorder == "little"
    and getattr(_NEW, "__module__", None) == core.__name__
    and getattr(_NEW, "__qualname__", None) == "Angle.__new__"
    and not hasattr(_NEW, "__wrapped__")
    and _NUMBERS is not None
    and _COLLECT is not None
)
_OPTIONS = ("angle", "unit", "dtype", "copy")
_MIN = 32
_MAX = 2_000_000


def _live():
    return (
        _SUPPORTED
        and acceleration_enabled()
        and getattr(_native, "angle_numbers", None) is _NUMBERS
        and getattr(_native, "quantity_collect", None) is _COLLECT
        and _native.short_stack_fp_supported()
        and np.geterr() == dict(divide="warn", over="warn", under="ignore", invalid="warn")
        and all(getattr(owner, key, None) is fn for owner, key, fn in _METHODS)
        and FUNCTION_HELPERS.get(np.concatenate) is _JOIN
        and u.deg is _DEG
        and Longitude._default_wrap_angle is _WRAP
        and type(_WRAP) is Angle
        and _WRAP.unit is _DEG
        and _WRAP.shape == ()
        and _WRAP.value == 360.0
    )


def degree_pair(lon, lat):
    """The caller validates both degree ranges and creates owned frame arrays."""
    if (
        len(lon) != len(lat)
        or not _MIN <= len(lon) <= _MAX
        or vars(Angle).get("__new__") is not _ORIGINAL
        or not _live()
    ):
        return None
    x = _NUMBERS(lon)
    if x is None:
        return None
    y = _NUMBERS(lat)
    return None if y is None else (x, y)


def _unit(arg):
    if type(arg) is str:
        unit = _ALLOWED.get(arg)
        if unit is not None and u.get_current_unit_registry().registry.get(arg) is unit:
            return unit
    elif any(arg is u0 for u0 in _ALLOWED.values()):
        return arg
    return None


def _inside(cls, values, unit):
    # Outer Latitude/Longitude constructors still validate or wrap. The
    # skipped scalar constructors must have no failure or wrap of their own.
    if cls is Angle:
        return True
    if cls is Latitude:
        if unit is u.deg:
            return not (np.any(values < -90) or np.any(values > 90))
        if unit is u.rad:
            return not (np.any(values < -np.pi / 2) or np.any(values > np.pi / 2))
        return False
    if unit is u.deg:
        end = 360
    elif unit is u.rad:
        end = 2 * np.pi
    elif unit is u.hourangle:
        end = 24
    else:
        return False
    return not (np.any(values < 0) or np.any(values >= end))


def _prepare(cls, seq, arg):
    target = _unit(arg)
    if arg is not None and target is None:
        return None
    source = type(seq[0])
    if any(source is t for t in (Quantity, *_CLASSES)):
        if (cls is Latitude and source is Longitude) or (cls is Longitude and source is Latitude):
            return None
        if np.ndarray.ndim.__get__(seq[0]) != 0:
            return None
        wrap = _WRAP if source is Longitude else None
        group = _COLLECT(seq, source, False, wrap_angle=wrap)
        if group is None:
            return None
        values, units, labels = group
        if labels is not None or not np.isfinite(values).all():
            return None
        unit = units[0]
        if unit is None or (target is not None and unit is not target) or _unit(unit) is not unit:
            return None
        lookups = 1 if source is cls else 2
    else:
        if target is None:
            return None
        values = _NUMBERS(seq)
        if values is None:
            return None
        unit = target
        lookups = 3
    if not _inside(cls, values, unit):
        return None
    # On the supported domain, scalar construction is an identity on the
    # stored numbers. Match np.stack's ndarray -> angle -> angle view graph.
    _NORMALIZE(arg)
    stacked = _NEW(cls, values, unit, copy=False)
    answer = np.ndarray.view(stacked, type=cls)
    _SET_UNIT(answer, unit)
    # One original argument lookup above, then four accesses for the two
    # views. The reference makes lookups*n + 4 accesses in total.
    deque(starmap(_NORMALIZE, repeat((unit,), lookups * len(seq) - 1)), maxlen=0)
    record_dispatch(
        "coordinates." + cls.__name__, "rust", "numeric list" if lookups == 3 else "angle list"
    )
    return answer


def _build(args, kwargs):
    if not args or len(args) > 5 or not any(args[0] is t for t in _CLASSES):
        return None
    if len(args) > 1 and type(args[1]) is not list:
        return None
    if not all(type(k) is str for k in kwargs) or not kwargs.keys() <= set(
        _OPTIONS[len(args) - 1 :]
    ):
        return None
    options = dict(zip(_OPTIONS, args[1:], strict=False))
    options.update(kwargs)
    seq = options.get("angle")
    if (
        type(seq) is not list
        or not _MIN <= len(seq) <= _MAX
        or options.get("dtype", np.inexact) is not np.inexact
        or (options.get("copy") is not None and type(options["copy"]) is not bool)
        or not _live()
    ):
        return None
    return _prepare(args[0], seq, options.get("unit"))


@contextmanager
def scope():
    """Temporarily batch lists on existing Angle, Longitude and Latitude imports."""
    if (
        threading.current_thread() is not threading.main_thread()
        or _ACTIVE.get() is not None
        or vars(Angle).get("__new__") is not _ORIGINAL
        or not _SUPPORTED
        or not acceleration_enabled()
    ):
        yield
        return
    owner = object()

    @wraps(_NEW)
    def create(*args, **kwargs):
        if (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and vars(Angle).get("__new__") is descriptor
        ):
            result = _build(args, kwargs)
            if result is not None:
                return result
        return _NEW(*args, **kwargs)

    descriptor = staticmethod(create)
    token = _ACTIVE.set(owner)
    try:
        Angle.__new__ = descriptor
        yield
    finally:
        _ACTIVE.reset(token)
        if vars(Angle).get("__new__") is descriptor:
            Angle.__new__ = _ORIGINAL
