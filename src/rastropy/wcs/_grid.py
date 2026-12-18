"""First-pass mappings on complete, finite, undistorted celestial grids."""

import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import erfa
import numpy as np
from astropy import units as u
from astropy.coordinates import FK5, CartesianRepresentation, UnitSphericalRepresentation
from astropy.coordinates.transformations.affine import BaseAffineTransform
from astropy.wcs import Wcsprm
from astropy.wcs.wcs import WCSLIB_VERSION

from .. import _native
from . import _reuse

_BLOCK = 32768
_MIN = 65536
_F64 = np.dtype("f8")
_CONVERT = _native.wcs_frame_rows
_CLOSE = getattr(_native, "wcs_roundtrip_close", None)
_COPY = Wcsprm.__copy__
_P2S = Wcsprm.p2s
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


def partitions(n, requested=None):
    """Use complete 32K tiles and require four tiles per parallel task."""
    per_task = 4 * _BLOCK
    if n < 2 * per_task or requested == 1 or not hasattr(os, "sched_getaffinity"):
        return 1
    try:
        available = len(os.sched_getaffinity(0))
    except OSError:
        return 1
    return max(1, min(4 if requested is None else requested, available, n // per_task))


def _copies(w, inverse, count):
    # Never deepcopy a high-level WCS. Its arbitrary Python attributes
    # can have side effects. Copy and initialize all Wcsprm structs on
    # the caller thread before starting any parallel transformation.
    original = w.wcs
    key = _reuse._parameters(original, inverse, 0)
    if key is None:
        return None
    copies = [_COPY(original) for _ in range(count)]
    if any(_reuse._parameters(p, inverse, 0) != key for p in copies):
        return None
    return copies


def _one(a, b, pixels, matrix, parallel):
    # Astropy changes the origin in place. Only pass disposable scratch storage.
    if parallel:
        sky = a.p2s(pixels, 0)["world"]
        world = _CONVERT(sky, matrix, detached=True)
    else:
        sky = a._all_pix2world(pixels, 0)
        world = _CONVERT(sky, matrix)
    if world is None:
        return None
    out = (b if parallel else b.wcs).s2p(world, 0)["pixcrd"]
    if not np.isfinite(out).all() or np.max(np.abs(out)) > 1e8:
        return None
    return out


def _description(w):
    # _reuse._model has already set and admitted a simple zenithal WCS
    # with default poles, no PV/PS keywords and no distortions.
    p = w.wcs
    cel = p.cel
    prj = cel.prj
    ra, dec = p.crval.tolist()
    e = cel.euler
    if (
        prj.code not in ("TAN", "SIN")
        or prj.x0 != 0
        or prj.y0 != 0
        or prj.r0 != 180.0 / math.pi
        or (prj.code == "SIN" and prj.w[1] != 0)
        or not (8 <= ra <= 352 and abs(dec) <= 55)
        or not (
            e[0] == ra
            and e[1] == 90 - dec
            and e[2] == 180
            and abs(float(e[3]) - math.sin(math.radians(dec))) < 1e-14
            and abs(float(e[4]) - math.cos(math.radians(dec))) < 1e-14
        )
    ):
        return None
    scales = _reuse._WCS_GET_CDELT(p).tolist()
    pc = p.get_pc().tolist()
    linear = [s * v for s, row in zip(scales, pc, strict=True) for v in row]
    return prj.code == "TAN", p.crpix.tolist(), linear, [ra, dec]


def _bound(a, b, reverse, counts):
    if (
        counts is None
        or _CLOSE is None
        or getattr(_native, "wcs_roundtrip_close", None) is not _CLOSE
    ):
        return None
    first, second = _description(a), _description(b)
    if first is None or second is None:
        return None
    rotation = reverse if reverse is not None else [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
    return first, second, rotation, counts


def _tiles(a, b, x, y, result, matrix, reverse, checked, parallel, bound=None):
    if parallel and not _reuse._FP():
        return False
    scratch = np.empty((_BLOCK, 2), dtype=_F64)
    for start in range(0, x.size, _BLOCK):
        end = start + _BLOCK
        xx, yy = x[start:end], y[start:end]
        xy = scratch[: xx.size]
        xy[:, 0], xy[:, 1] = xx, yy
        if not np.isfinite(xy).all() or np.max(np.abs(xy)) > 1e8:
            return False
        out = _one(a, b, xy, matrix, parallel)
        if out is None:
            return False
        result[start:end] = out
        if checked:
            if bound is not None:
                first, second, rotation, counts = bound
                if _CLOSE(xx, yy, out, first, second, rotation):
                    counts.append(xx.size)
                    continue
            # Preserve the exact forward answer in result before WCSLIB can
            # change the low bits in out. The reference tests both axes.
            back = _one(b, a, out, reverse, parallel)
            if (
                back is None
                or np.any(np.abs(back[:, 0] - xx) > 1.0)
                or np.any(np.abs(back[:, 1] - yy) > 1.0)
            ):
                return False
    return True


def _parallel(a, b, x, y, result, matrix, reverse, checked, count, *, bound=None):
    if Wcsprm.__copy__ is not _COPY or Wcsprm.p2s is not _P2S:
        return False
    try:
        first = _copies(a, False, count)
        second = _copies(b, True, count)
        if first is None or second is None:
            return False
        blocks = (x.size + _BLOCK - 1) // _BLOCK
        # Partition the existing tiles. Every task owns both parameter
        # structs, scratch storage and a non-overlapping slice of result.
        with ThreadPoolExecutor(max_workers=count, thread_name_prefix="rastropy-wcs") as pool:
            pending = []
            for i in range(count):
                section = slice(i * blocks // count * _BLOCK, (i + 1) * blocks // count * _BLOCK)
                pending.append(
                    pool.submit(
                        _tiles,
                        first[i],
                        second[i],
                        x[section],
                        y[section],
                        result[section],
                        matrix,
                        reverse,
                        checked,
                        True,
                        bound,
                    )
                )
            return all(job.result() for job in pending)
    except (OSError, RuntimeError, ValueError, OverflowError):
        # The executor has joined all workers. Discard any partial output
        # and let the original operation own invalid-domain behavior.
        return False


def project(original, a, b, x, y, checked, count=1, bounded=None):
    """Called only after full WCS, coordinate, registry and FP admission."""
    n = x.size
    if n < _MIN:
        return None
    matrix = _rotation(a, b)
    reverse = _rotation(b, a) if checked else None
    bound = _bound(a, b, reverse, bounded) if checked else None
    result = np.empty((n, 2), dtype=_F64)
    if count > 1:
        options = {} if bound is None else {"bound": bound}
        if not _parallel(a, b, x, y, result, matrix, reverse, checked, count, **options):
            return None
    elif not _tiles(a, b, x, y, result, matrix, reverse, checked, False, bound):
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
