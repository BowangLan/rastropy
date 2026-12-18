"""Copy the region and energy axis of an ordinary Gammapy spectrum together."""

import copy
import hashlib
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.wcs import WCS
from gammapy.maps import Map, MapAxes, MapAxis, RegionGeom, RegionNDMap, axes, core
from gammapy.maps.axes import AxisCoordInterpolator
from gammapy.maps.region import geom, ndmap
from gammapy.utils.interpolation import LinearScale, LogScale

from . import _gammapy_regions as regions
from ._config import acceleration_enabled, record_dispatch

_OP = "gammapy.RegionNDMap._init_copy"
_ACTIVE = ContextVar("rastropy_gammapy_maps", default=None)
_INIT = Map._init_copy
_CTOR = RegionNDMap.__init__
_ARRAYS = (np.ndarray, u.Quantity)
_AXIS = (MapAxes, MapAxis, AxisCoordInterpolator, LinearScale, LogScale)
_KINDS = (
    regions._PLAIN + _AXIS,
    regions._ANGLES,
    (*regions._UNITS, u.PrefixUnit),
    *regions._KINDS[3:],
)
_TYPES = (*_AXIS, *_ARRAYS, u.PrefixUnit, RegionGeom)
_BINDINGS = (
    (Map, "_init_copy", _INIT),
    (RegionNDMap, "__init__", _CTOR),
    (RegionNDMap, "__getattribute__", object.__getattribute__),
    (core, "copy", copy),
    (u.PrefixUnit, "__deepcopy__", u.UnitBase.__deepcopy__),
    (u.Quantity, "copy", np.ndarray.copy),
    (u.Quantity, "__deepcopy__", u.Quantity.__deepcopy__),
)
_HASHES = (
    (core, "160dd76d71de6a0c810cab707363a32702578e30bdaf878fafa29314171865d0"),
    (axes, "5267eac8b8529cb3eaedb4d4758608ae6e003129db322ae9d883990efbf4d0a1"),
    (ndmap, "a6dd48c4022b91c187261f4df4a6f7b62d98659f47e10fd5ea993b024bf2a63c"),
    (geom, "8e15af396e3d462ca9588ee6ac318ad1efb1f9d45063e056dcdde9024ed3fa51"),
)
_MAP_FIELDS = ("_geom", "_data", "_meta", "_unit")
_GEOM_FIELDS = ("_region", "_axes", "_binsz_wcs", "_wcs", "ndim")
_WCS_FIELDS = frozenset(
    (
        "_preserve_units",
        "_pixel_bounds",
        "_alt_wcskey",
        "_init_kwargs",
        "naxis",
        "_naxis",
        "_components_and_classes_cache",
    )
)


def _intact():
    return (
        regions._intact()
        and all(getattr(obj, key, None) is fn for obj, key, fn in _BINDINGS)
        and all(t not in copy._deepcopy_dispatch and t not in copy.dispatch_table for t in _TYPES)
        and regions._plain_intact((*_AXIS, RegionGeom))
        and all(
            "__slotnames__" not in vars(t)
            or (type(vars(t)["__slotnames__"]) is list and not vars(t)["__slotnames__"])
            for t in _KINDS[0]
        )
    )


def _standard():
    return (
        regions._standard()
        and np.__version__ == "2.5.5"
        and RegionNDMap._init_copy is _INIT
        and "_init_copy" not in vars(RegionNDMap)
        and _INIT.__globals__ is vars(core)
        and _INIT.__qualname__ == "Map._init_copy"
        and _CTOR.__globals__ is vars(ndmap)
        and _CTOR.__qualname__ == "RegionNDMap.__init__"
        and _CTOR.__code__.co_varnames[:6] == ("self", "geom", "data", "dtype", "meta", "unit")
        and all(hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() == h for m, h in _HASHES)
        and _intact()
    )


def _fields(x, expected):
    keys = tuple(vars(x))
    return all(type(k) is str for k in keys) and keys == expected


def _seed(source):
    if not _fields(source, _MAP_FIELDS):
        return None
    g = source._geom
    if type(g) is not RegionGeom or not _fields(g, _GEOM_FIELDS):
        return None
    if (
        type(g._region) is not regions.CircleSkyRegion
        or type(g._axes) is not MapAxes
        or type(g._binsz_wcs) is not u.Quantity
        or type(g.ndim) is not int
        or type(g._wcs) is not WCS
        or not all(type(k) is str and k in _WCS_FIELDS for k in vars(g._wcs))
        or not _intact()
    ):
        return None
    return regions._NATIVE((g._region, g._axes, g._binsz_wcs), _KINDS, map_arrays=_ARRAYS)


@contextmanager
def scope():
    owner = threading.current_thread()
    try:
        admitted = owner is threading.main_thread() and _standard()
    except (OSError, TypeError, AttributeError):
        admitted = False
    if not admitted:
        with regions.scope():
            yield
        return

    @wraps(_INIT)
    def prepare(*args, **kwargs):
        if (
            len(args) == 1
            and not kwargs
            and type(args[0]) is RegionNDMap
            and _ACTIVE.get() is prepare
            and threading.current_thread() is owner
            and RegionNDMap._init_copy is prepare
            and acceleration_enabled()
        ):
            memo = _seed(args[0])
            if memo is not None:
                # Retain deepcopy's reconstruction, WCS protocol and aliases.
                # Gammapy starts fresh memos for data, metadata and unit.
                geom_copy = regions._DEEP(args[0]._geom, memo)
                record_dispatch(_OP, "rust", "geometry")
                return _INIT(*args, geom=geom_copy)
        return _INIT(*args, **kwargs)

    with regions.scope():
        token = _ACTIVE.set(prepare)
        try:
            RegionNDMap._init_copy = prepare
            yield
        finally:
            if vars(RegionNDMap).get("_init_copy") is prepare:
                del RegionNDMap._init_copy
            _ACTIVE.reset(token)
