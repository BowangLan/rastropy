"""Degree pairs in Galactic, ICRS and scalar TT FK5 WCSAxes overlays."""

import hashlib
import struct
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path

import astropy
import erfa
import numpy as np
from astropy import units as u
from astropy.coordinates import (
    FK5,
    ICRS,
    Galactic,
    SkyCoord,
    SphericalRepresentation,
    frame_transform_graph,
)
from astropy.coordinates.builtin_frames import galactic_transforms as gal
from astropy.coordinates.builtin_frames import icrs_fk5_transforms as eq
from astropy.coordinates.builtin_frames.utils import EQUINOX_J2000
from astropy.coordinates.transformations import CompositeTransform, DynamicMatrixTransform
from astropy.time import Time
from astropy.visualization.wcsaxes import transforms

from . import _native
from ._config import acceleration_enabled, record_dispatch

_C = transforms.CoordinateTransform
_ORIGINAL = _C.transform
_NAMES = ("transform", "transform_non_affine")
_ACTIVE = ContextVar("wcs_overlays", default=None)
_OP = "wcsaxes.CoordinateTransform.transform"
_MAX_PLANS = 16
_PREPARE = getattr(_native, "overlay_radians", None)
_FINISH = getattr(_native, "overlay_angles", None)
_ROUTES = {
    (Galactic, FK5): (gal._gal_to_fk5,),
    (FK5, Galactic): (gal.fk5_to_gal,),
    (FK5, ICRS): (eq.fk5_to_icrs,),
    (ICRS, FK5): (eq.icrs_to_fk5,),
    (Galactic, ICRS): (gal._gal_to_fk5, eq.fk5_to_icrs),
    (ICRS, Galactic): (eq.icrs_to_fk5, gal.fk5_to_gal),
}
_ORIGINALS = (
    (SkyCoord, "transform_to", SkyCoord.transform_to),
    (FK5, "_precession_matrix", FK5._precession_matrix),
    (transforms, "SkyCoord", SkyCoord),
    (transforms, "UnitSphericalRepresentation", transforms.UnitSphericalRepresentation),
    (erfa.ufunc, "rxp", erfa.ufunc.rxp),
    (erfa.ufunc, "p2s", erfa.ufunc.p2s),
    (erfa.ufunc, "s2p", erfa.ufunc.s2p),
    (_native, "overlay_radians", _PREPARE),
    (_native, "overlay_angles", _FINISH),
)
_PATHS = (
    (
        "visualization/wcsaxes/transforms",
        "a1be9967404557c38d3e1321ac8338913848f4eab71d80bc078cd51b4761336b",
    ),
    (
        "coordinates/builtin_frames/fk5",
        "8da07227702f947b579164c5b86a7f36c8067430eb2ae00f3973529ead1f8116",
    ),
    (
        "coordinates/builtin_frames/icrs_fk5_transforms",
        "c10be5d9eee92eacd2018a640bd0dd14a4c4f95ef54f610717a4b0995974ed51",
    ),
    (
        "coordinates/builtin_frames/galactic_transforms",
        "1589940eb8e2b7964b6af5d666dde599b17192fb15e964b37a61e81211fed3b5",
    ),
    (
        "coordinates/transformations/affine",
        "6dda50396b7ea96505c7a4084ef3464c0d6d99fb2a0b622e741d31b74d6cb722",
    ),
    (
        "coordinates/representation/spherical",
        "6d48627174e6b86a0a5da4d753fb93fbaa8b0d62375e00a2a0726871438e73e9",
    ),
    ("coordinates/angles/core", "6c94c896b4ffe43c8e591df3973241530b1ec29294d4dbcfef681fa2c90fc940"),
)


def _supported():
    if (
        _PREPARE is None
        or _FINISH is None
        or not _native.short_stack_fp_supported()
        or (astropy.__version__, np.__version__, erfa.__version__) != ("7.2.4", "2.5.5", "2.0.1.5")
        or vars(_C).get("transform_non_affine") is not _ORIGINAL
        or vars(_C).get("transform") is not _ORIGINAL
        or getattr(_ORIGINAL, "__module__", None) != transforms.__name__
    ):
        return False
    root = Path(astropy.__file__).parent
    try:
        return all(
            hashlib.sha256((root / (name + ".py")).read_bytes()).hexdigest() == expected
            for name, expected in _PATHS
        )
    except OSError:
        return False


def _eligible(c, xy):
    if (
        type(c) is not _C
        or type(xy) is not np.ndarray
        or xy.dtype != np.float64
        or xy.ndim != 2
        or xy.shape[1] != 2
        or not 1 <= len(xy) <= 1 << 23
        or not (xy.flags.c_contiguous or xy.flags.f_contiguous)
        or not xy.flags.aligned
        or c._same_frames is not False
        or "transform" in vars(c)
        or "transform_non_affine" in vars(c)
    ):
        return None
    for units in (c._input_units, c._output_units):
        if (
            type(units) is not list
            or len(units) != 2
            or units[0] is not u.deg
            or units[1] is not u.deg
        ):
            return None
    key = type(c.input_system), type(c.output_system)
    if key not in _ROUTES:
        return None
    epoch = EQUINOX_J2000
    for frame in (c.input_system, c.output_system):
        if (
            frame._data is not None
            or frame._shape != ()
            or frame._representation["base"] is not SphericalRepresentation
        ):
            return None
        if type(frame) is FK5:
            epoch = frame._equinox
    if (
        EQUINOX_J2000.scale != "tt"
        or EQUINOX_J2000.jd1 != 2451545.0
        or EQUINOX_J2000.jd2 != 0.0
        or any(getattr(cls, name, None) is not original for cls, name, original in _ORIGINALS)
    ):
        return None
    graph = frame_transform_graph.get_transform(*key)
    path = _ROUTES[key]
    if type(graph) is not CompositeTransform or len(graph.transforms) != len(path):
        return None
    for step, fn in zip(graph.transforms, path, strict=True):
        if type(step) is not DynamicMatrixTransform or step.matrix_func is not fn:
            return None
    # WCSAxes suppresses invalid warnings while computing shifted tick positions.
    err = np.geterr()
    if err["invalid"] not in ("ignore", "warn") or err["under"] != "ignore":
        return None
    if err["divide"] != "warn" or err["over"] != "warn" or np.geterrcall() is not None:
        return None
    # FITS readers often make a fresh J2000 Time. bp06 takes the two
    # TT date parts separately, so even a sub-ulp change in their *sum*
    # must select a new matrix. Avoid hashing or retaining the Time itself.
    if type(epoch) is not Time or epoch.scale != "tt" or epoch.shape != () or epoch.masked:
        return None
    d1, d2 = epoch.jd1, epoch.jd2
    if not 2_400_000 <= d1 <= 2_500_000 or not -0.5 <= d2 <= 0.5:
        return None
    return key, struct.pack("dd", d1, d2)


def _matrices(c, key):
    # Obtain *each* matrix from Astropy. A combined matrix changes rounding.
    frm = c.input_system
    result = []
    for fn in _ROUTES[key]:
        to = c.output_system if fn is _ROUTES[key][-1] else FK5()
        result.append(fn(frm, to))
        frm = to
    return tuple(result)


def _rotate(xy, matrices):
    angles = _PREPARE(xy)
    if angles is None:
        return None
    # SkyCoord realizes its input as SphericalRepresentation with unit
    # distance. A two-step transform keeps the intermediate Cartesian.
    vector = erfa.ufunc.s2p(angles[0], angles[1], 1.0)
    for matrix in matrices:
        vector = erfa.ufunc.rxp(matrix, vector)
    lon, lat, _ = erfa.ufunc.p2s(vector)
    return _FINISH(lon, lat)


@contextmanager
def scope():
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or not _supported()
    ):
        yield
        return
    plans = {}
    owner = object()

    @wraps(_ORIGINAL)
    def apply(*args, **kwargs):
        if (
            len(args) != 2
            or kwargs
            or _ACTIVE.get() is not owner
            or threading.current_thread() is not threading.main_thread()
            or not acceleration_enabled()
            or sys.gettrace() is not None
            or sys.getprofile() is not None
            or any(vars(_C).get(name) is not apply for name in _NAMES)
        ):
            return _ORIGINAL(*args, **kwargs)
        c, xy = args
        try:
            key = _eligible(c, xy)
        except (AttributeError, ValueError, TypeError, IndexError, KeyError):
            key = None
        if key is not None and key not in plans and len(plans) < _MAX_PLANS:
            # Trigger reference initialization and compare a prefix before
            # admitting this path. Store no instances or coordinate arrays.
            expected = _ORIGINAL(c, xy)
            record_dispatch(_OP, "astropy", "first")
            n = min(len(xy), 64)
            sample = np.ascontiguousarray(xy[:n])
            matrices = _matrices(c, key[0])
            actual = _rotate(sample, matrices)
            if actual is not None:
                plans[key] = matrices if expected[:n].tobytes() == actual.tobytes() else None
            return expected
        if plans.get(key) is not None:
            result = _rotate(xy, plans[key])
            if result is not None:
                record_dispatch(_OP, "rust", "rotation")
                return result
        record_dispatch(_OP, "astropy", "reference")
        return _ORIGINAL(c, xy)

    token = _ACTIVE.set(owner)
    try:
        for name in _NAMES:
            setattr(_C, name, apply)
        yield
    finally:
        plans.clear()
        _ACTIVE.reset(token)
        for name in _NAMES:
            if vars(_C).get(name) is apply:
                setattr(_C, name, _ORIGINAL)
