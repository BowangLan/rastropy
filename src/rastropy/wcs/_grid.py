"""First-pass mappings on complete, finite, undistorted celestial grids."""

import sys

import erfa
import numpy as np
from astropy import units as u
from astropy.coordinates import FK5, CartesianRepresentation, UnitSphericalRepresentation
from astropy.coordinates.transformations.affine import BaseAffineTransform
from astropy.wcs import Wcsprm
from astropy.wcs.wcs import WCSLIB_VERSION

from .. import _native

_BLOCK = 32768
_MIN = 65536
_F64 = np.dtype("f8")
_CONVERT = _native.wcs_frame_rows
_BINDINGS = (
    (Wcsprm, "s2p"),
    (FK5, "_precession_matrix"),
    (BaseAffineTransform, "_apply_transform"),
    (CartesianRepresentation, "transform"),
    (UnitSphericalRepresentation, "to_cartesian"),
    (erfa.ufunc, "s2c"),
    (erfa.ufunc, "rxp"),
    (erfa.ufunc, "c2s"),
    (erfa, "bp06"),
)
_ORIGINALS = tuple((obj, key, getattr(obj, key)) for obj, key in _BINDINGS)
_FROM_CARTESIAN = UnitSphericalRepresentation.from_cartesian.__func__


def ready():
    return (
        sys.platform == "linux"
        and sys.byteorder == "little"
        and WCSLIB_VERSION == "8.4"
        and erfa.__version__ == "2.0.1.5"
        and _native.wcs_frame_rows is _CONVERT
        and np.getbufsize() == 8192
        and u.deg.to(u.rad) == np.pi / 180.0
        and u.rad.to(u.deg) == 180.0 / np.pi
        and all(getattr(obj, key, None) is value for obj, key, value in _ORIGINALS)
        and getattr(UnitSphericalRepresentation.from_cartesian, "__func__", None) is _FROM_CARTESIAN
    )


def _rotation(a, b):
    if a.wcs.radesys == "ICRS":
        return None
    # Use the actual FK5 matrix. Equal equinoxes do not imply bitwise identity.
    t0 = a.world_axis_object_classes["celestial"][2]["frame"].equinox
    t1 = b.world_axis_object_classes["celestial"][2]["frame"].equinox
    return FK5._precession_matrix(t0, t1).ravel().tolist()


def _one(a, b, pixels, matrix):
    # Astropy changes the origin in place. Only pass disposable scratch storage.
    sky = a._all_pix2world(pixels, 0)
    world = _CONVERT(sky, matrix)
    if world is None:
        return None
    out = b.wcs.s2p(world, 0)["pixcrd"]
    if not np.isfinite(out).all() or np.max(np.abs(out)) > 1e8:
        return None
    return out


def project(original, a, b, x, y, checked):
    """Called only after full WCS, coordinate, registry and FP admission."""
    n = x.size
    if n < _MIN:
        return None
    matrix = _rotation(a, b)
    reverse = _rotation(b, a) if checked else None
    result = np.empty((n, 2), dtype=_F64)
    scratch = np.empty((_BLOCK, 2), dtype=_F64)
    for start in range(0, n, _BLOCK):
        end = start + _BLOCK
        xx, yy = x[start:end], y[start:end]
        xy = scratch[: xx.size]
        xy[:, 0], xy[:, 1] = xx, yy
        if not np.isfinite(xy).all() or np.max(np.abs(xy)) > 1e8:
            return None
        out = _one(a, b, xy, matrix)
        if out is None:
            return None
        result[start:end] = out
        if checked:
            # Preserve the exact forward answer in result before WCSLIB can
            # change the low bits in out. The reference tests both axes.
            back = _one(b, a, out, reverse)
            if (
                back is None
                or np.any(np.abs(back[:, 0] - xx) > 1.0)
                or np.any(np.abs(back[:, 1] - yy) > 1.0)
            ):
                return None
    # Exercise normal initialization of the high-level graph, frame and time
    # state. A disagreement at any sampled point rejects the complete grid.
    idx = np.linspace(0, n - 1, 17, dtype=np.intp)
    control = original(a, b, x[idx], y[idx])
    if type(control) is not list or len(control) != 2:
        return None
    for k, expected in enumerate(control):
        if (
            type(expected) is not np.ndarray
            or expected.shape != idx.shape
            or expected.dtype is not _F64
            or expected.tobytes() != result[idx, k].tobytes()
        ):
            return None
    return result
