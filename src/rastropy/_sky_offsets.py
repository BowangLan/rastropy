"""SkyCoord offsets through a warmed, unmodified Astropy sky-offset frame."""

import sys
from functools import wraps
from types import CodeType, FunctionType
from weakref import ReferenceType

import numpy as np
from astropy import units as u
from astropy.coordinates import (
    ICRS,
    Angle,
    Galactic,
    Latitude,
    Longitude,
    SkyCoord,
    SkyOffsetFrame,
    SphericalRepresentation,
    UnitSphericalRepresentation,
    frame_transform_graph,
)
from astropy.coordinates.baseframe import GenericFrame
from astropy.coordinates.builtin_frames import skyoffset
from astropy.coordinates.transformations import DynamicMatrixTransform

from . import _geometry as geometry
from . import _native
from ._config import acceleration_enabled, record_dispatch

_ORIGINAL = SkyCoord.spherical_offsets_to
_STANDARD = (
    type(_ORIGINAL) is FunctionType
    and _ORIGINAL.__module__ == SkyCoord.__module__
    and _ORIGINAL.__code__.co_name == "spherical_offsets_to"
)
_KERNEL = getattr(_native, "sky_offsets", None)
_F32 = np.dtype("f4")
_FACTORY = getattr(skyoffset.make_skyoffset_cls, "__wrapped__", None)
_FACTORY_CODE = getattr(_FACTORY, "__code__", None)
_MATRIX = next(
    (
        part
        for part in getattr(_FACTORY_CODE, "co_consts", ())
        if isinstance(part, CodeType) and part.co_name == "reference_to_skyoffset"
    ),
    None,
)
_BINDINGS = tuple(
    (owner, name, getattr(owner, name))
    for owner, names in (
        (SkyCoord, ("transform_to", "skyoffset_frame", "is_equivalent_frame", "__getattr__")),
        (skyoffset, ("rotation_matrix", "make_skyoffset_cls")),
        (np, ("sin", "cos")),
        (SkyOffsetFrame, ("__init__", "__new__", "represent_as")),
        (DynamicMatrixTransform, ("__call__", "_apply_transform", "_affine_params")),
        (Angle, ("__array_finalize__",)),
        (Longitude, ("__new__",)),
        (Latitude, ("__new__",)),
    )
    for name in names
)


def _directions(coord):
    attrs = vars(coord)
    if attrs.keys() - {"info"} != {"_extra_frameattr_names", "_sky_coord_frame"}:
        return None
    # SkyCoord(existing) reads existing.info, creating it on both objects.
    # Offsets operate on the frames. Never materialize or copy column metadata.
    if "info" in attrs:
        info = attrs["info"]
        if type(info) is not type(vars(type(coord)).get("info")):
            return None
        parent = getattr(info, "_parent_ref", None)
        # Copies can lack a parent until the descriptor is first read.
        if parent is not None and (type(parent) is not ReferenceType or parent() is not coord):
            return None
    if coord._extra_frameattr_names:
        return None
    frame = coord.frame
    if (
        type(frame) not in (ICRS, Galactic)
        or frame.representation_type is not SphericalRepresentation
    ):
        return None
    data = frame.data
    if (
        type(data) is not UnitSphericalRepresentation
        or data.differentials
        or type(data.lon) is not Longitude
        or type(data.lat) is not Latitude
    ):
        return None
    for angle in (data.lon, data.lat):
        if (
            (angle.dtype is not geometry._F64 and angle.dtype is not _F32)
            or not angle.flags.c_contiguous
            or not angle.flags.aligned
            or angle.shape != frame.shape
            or "info" in vars(angle)
            or (angle.unit is not u.deg and angle.unit is not u.rad)
        ):
            return None
    return data


def _rotation(cls):
    # Preserve first-use class registration, graph path search, and lazy
    # ERFA helper initialization by leaving cold calls entirely to Astropy.
    graph = frame_transform_graph
    for dest, edge in graph._graph.get(cls, {}).items():
        if not (issubclass(dest, SkyOffsetFrame) and dest.__name__ == "SkyOffset" + cls.__name__):
            continue
        path = graph._composite_cache.get((cls, dest))
        if (
            type(edge) is DynamicMatrixTransform
            and path is not None
            and len(path.transforms) == 1
            and path.transforms[0] is edge
            and type(edge.matrix_func) is FunctionType
            and edge.matrix_func.__code__ is _MATRIX
            and edge.matrix_func.__globals__ is vars(skyoffset)
        ):
            return edge
    return None


def _ready(pairs):
    if not (
        geometry._supported()
        and geometry.cartesian.erfa_ufunc.rxp is geometry._RXP
        and dict.get(geometry.UFUNC_HELPERS, geometry._RXP) is geometry.helper_multiplication
    ):
        return False
    for name in ("s2c", "c2s"):
        ufunc, helper = geometry._CONVERTERS[name]
        if (
            getattr(geometry.spherical.erfa_ufunc, name, None) is not ufunc
            or dict.get(geometry.UFUNC_HELPERS, ufunc) is not helper
        ):
            return False
    if pairs is None:
        if geometry._C.transform is not geometry._TRANSFORM or Angle._wrap_at is not geometry._WRAP:
            return False
        expected = geometry._METHODS
    else:
        expected = ((cls, forward, inverse) for cls, _, _, forward, inverse in pairs)
    return all(
        vars(cls).get("to_cartesian") is to and vars(cls).get("from_cartesian") is fr
        for cls, to, fr in expected
    )


def _axes(frame, edge, target):
    if frame.isscalar:
        return edge.matrix_func(target.frame, frame)
    origin = frame.origin.spherical
    # The same full-size NumPy loops used by rotation_matrix. Using libm
    # for the origin instead can change near-coincident offsets.
    az = origin.lon.to_value(u.rad)
    el = (-origin.lat).to_value(u.rad)
    if not np.isfinite(az).all() or not np.isfinite(el).all():
        return None
    rows = np.empty((4, target.size))
    for i, x in ((0, az), (2, el)):
        np.sin(x, out=rows[i].reshape(x.shape))
        np.cos(x, out=rows[i + 1].reshape(x.shape))
    return rows


def _column(angle):
    if angle.dtype is _F32:
        # ERFA promotes the already rounded float32 radians, not degrees.
        return np.asarray(angle.to_value(u.rad), dtype=np.float64), 1.0
    return np.asarray(angle), 1.0 if angle.unit is u.rad else np.pi / 180


def run(origin, target, workers=1, pairs=None):
    local = (
        vars(sys.modules["rastropy.coordinates"]).get("SkyCoord")
        if "rastropy.coordinates" in sys.modules
        else None
    )

    if (
        _KERNEL is None
        or getattr(_native, "sky_offsets", None) is not _KERNEL
        or not _STANDARD
        or type(origin) not in (SkyCoord, local)
        or type(target) not in (SkyCoord, local)
        or not acceleration_enabled()
        or not _native.short_stack_fp_supported()
        or (not origin.isscalar and origin.shape != target.shape)
        or not 1 <= target.size <= geometry._MAX
        or target.ndim > 3
        or any(getattr(owner, name, None) is not original for owner, name, original in _BINDINGS)
        or _directions(origin) is None
        or not _ready(pairs)
    ):
        return None
    data = _directions(target)
    if data is None or type(origin.frame) is not type(target.frame):
        return None
    if any(x.dtype is _F32 and not np.isfinite(x.value).all() for x in (data.lon, data.lat)):
        return None
    edge = _rotation(type(origin.frame))
    if edge is None or not origin.is_equivalent_frame(target):
        return None
    frame = origin.skyoffset_frame()
    # transform_to constructs attributes with formatted default values.
    # Formatting the origin populates its frame-unit representation cache
    # before the dynamic matrix asks for the spherical representation.
    GenericFrame(
        {
            key: getattr(frame, key)
            for key in frame_transform_graph.frame_attributes
            if key in frame.frame_attributes
        }
    )
    if type(frame) is edge.tosys and (matrix := _axes(frame, edge, target)) is not None:
        ra, sx = _column(data.lon)
        dec, sy = _column(data.lat)
        result = _KERNEL(ra, dec, matrix, [sx, sy], workers)
        if result is not None:
            x, y = result
            lon = Longitude(x, unit=u.deg, wrap_angle=180 * u.deg, copy=False)
            lat = Latitude(y, unit=u.deg, copy=False)
            record_dispatch("coordinates.SkyCoord.spherical_offsets_to", "rust", "sky offset frame")
            return lon.view(Angle), lat.view(Angle)
    # The origin was already materialized. Finish exactly the same way
    # as SkyCoord.spherical_offsets_to without constructing a second frame.
    rep = target.transform_to(frame).spherical
    return rep.lon.view(Angle), rep.lat.view(Angle)


def wrapper(active, workers, pairs):
    @wraps(_ORIGINAL)
    def offsets(self, tocoord):
        if active() and SkyCoord.spherical_offsets_to is offsets:
            result = run(self, tocoord, workers, pairs)
            if result is not None:
                return result
        return _ORIGINAL(self, tocoord)

    return offsets
