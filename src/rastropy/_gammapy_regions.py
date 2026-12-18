"""Private copies of ordinary sky regions when slicing Gammapy map geometries."""

import copy
import copyreg
import hashlib
import operator
import sys
import threading
from abc import ABCMeta
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from types import BuiltinFunctionType

import astropy
import gammapy
import regions
from astropy import units as u
from astropy.coordinates import (
    ICRS,
    Angle,
    Galactic,
    Latitude,
    Longitude,
    SkyCoord,
    UnitSphericalRepresentation,
)
from gammapy.maps import RegionGeom, geom
from regions import CircleSkyRegion, CompoundSkyRegion, RegionMeta, RegionVisual

from . import _native
from ._config import acceleration_enabled, record_dispatch

_PLAIN = (CircleSkyRegion, CompoundSkyRegion, SkyCoord, ICRS, Galactic, UnitSphericalRepresentation)
_ANGLES = (Longitude, Latitude, Angle)
_UNITS = (u.Unit, u.CompositeUnit, u.IrreducibleUnit)
_META = (RegionMeta, RegionVisual)
_KINDS = (
    _PLAIN,
    _ANGLES,
    _UNITS,
    _META,
    defaultdict,
    (operator.or_, operator.and_, operator.xor),
    ABCMeta,
    object.__new__,
)
_ACTIVE = ContextVar("rastropy_gammapy_regions", default=None)
_NATIVE = getattr(_native, "region_copy", None)
_INIT = geom.Geom._init_copy
_CONSTRUCTOR = RegionGeom.__init__
_OP = "gammapy.RegionGeom._init_copy"
_TYPES = (*_PLAIN, *_ANGLES, *_UNITS, *_META, defaultdict, set, ABCMeta)
_DISPATCH = copy._deepcopy_dispatch
_DEEP = copy.deepcopy
_ATOMIC = copy._deepcopy_atomic
_BINDINGS = (
    (geom, "copy", copy),
    (copy, "deepcopy", _DEEP),
    (copy, "_deepcopy_dispatch", _DISPATCH),
    (copy, "dispatch_table", copyreg.dispatch_table),
    (copy, "_reconstruct", copy._reconstruct),
    (geom.Geom, "_init_copy", _INIT),
    (RegionGeom, "__init__", _CONSTRUCTOR),
    (RegionGeom, "__getattribute__", object.__getattribute__),
    (copyreg, "__newobj__", copyreg.__newobj__),
    (_native, "region_copy", _NATIVE),
    *(
        (cls, name, getattr(cls, name, None))
        for cls in _META + _ANGLES + _UNITS
        for name in ("__deepcopy__", "copy", "__reduce__", "__reduce_ex__", "__setitem__")
    ),
)
_CONTAINERS = {kind: _DISPATCH[kind] for kind in (dict, list, tuple)}


def _standard():
    return (
        sys.implementation.name == "cpython"
        and sys.version_info[:2] == (3, 12)
        and astropy.__version__ == "7.2.4"
        and regions.__version__ == "0.13"
        and gammapy.__version__ == "2.2"
        and _NATIVE is not None
        and _INIT.__globals__ is vars(geom)
        and _INIT.__qualname__ == "Geom._init_copy"
        and RegionGeom._init_copy is _INIT
        and "_init_copy" not in vars(RegionGeom)
        and _CONSTRUCTOR.__qualname__ == "RegionGeom.__init__"
        and _CONSTRUCTOR.__code__.co_varnames[:5] == ("self", "region", "axes", "wcs", "binsz_wcs")
        and all(t.__deepcopy__ is u.Quantity.__deepcopy__ for t in _ANGLES)
        and all(t.__deepcopy__ is u.UnitBase.__deepcopy__ for t in _UNITS)
        and hashlib.sha256(Path(geom.__file__).read_bytes()).hexdigest()
        == "0c03ec660f3b918fe5f4fe66c308ce276a15f93ceea7e31bf19c08fe33117d15"
    )


def _plain_intact(kinds):
    return all(
        t.__new__ is object.__new__
        and t.__getattribute__ is object.__getattribute__
        and t.__reduce__ is object.__reduce__
        and t.__reduce_ex__ is object.__reduce_ex__
        and t.__getstate__ is object.__getstate__
        and not hasattr(t, "__getnewargs__")
        and not hasattr(t, "__getnewargs_ex__")
        and not hasattr(t, "__setstate__")
        and not hasattr(t, "__deepcopy__")
        for t in kinds
    )


def _intact():
    return (
        all(getattr(obj, name, None) is value for obj, name, value in _BINDINGS)
        and all(
            _DISPATCH.get(t) is _ATOMIC
            for t in (str, int, type, float, bool, type(None), BuiltinFunctionType)
        )
        and all(_DISPATCH.get(t) is fn for t, fn in _CONTAINERS.items())
        and all(t not in _DISPATCH and t not in copy.dispatch_table for t in _TYPES)
        and _plain_intact(_PLAIN)
        and all(
            t.__new__ is dict.__new__
            and not hasattr(t, "__setstate__")
            and not hasattr(t, "__deepcopy__")
            and t.__getstate__ is object.__getstate__
            for t in _META
        )
    )


@contextmanager
def scope():
    """Keep the original geometry constructor and all non-region arguments."""
    owner = threading.current_thread()
    try:
        admitted = owner is threading.main_thread() and _standard() and _intact()
    except (AttributeError, OSError, TypeError):
        admitted = False
    if not admitted:
        yield
        return

    @wraps(_INIT)
    def prepare(*args, **kw):
        # _init_copy deep-copies each missing argument with an independent
        # memo. Supply only the first one and let Gammapy handle the rest.
        if (
            len(args) == 1
            and type(args[0]) is RegionGeom
            and "region" not in kw
            and "self" not in kw
            and "__init__" not in vars(args[0])
            and threading.current_thread() is owner
            and _ACTIVE.get() is prepare
            and RegionGeom._init_copy is prepare
            and acceleration_enabled()
            and _intact()
        ):
            region = vars(args[0]).get("_region")
            if type(region) is CircleSkyRegion or type(region) is CompoundSkyRegion:
                result = _NATIVE(region, _KINDS)
                if result is not None:
                    record_dispatch(_OP, "rust", type(region).__name__)
                    return _INIT(*args, region=result, **kw)
                record_dispatch(_OP, "gammapy", "region")
        return _INIT(*args, **kw)

    token = _ACTIVE.set(prepare)
    try:
        RegionGeom._init_copy = prepare
        yield
    finally:
        if vars(RegionGeom).get("_init_copy") is prepare:
            del RegionGeom._init_copy
        _ACTIVE.reset(token)
