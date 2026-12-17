"""Optional Photutils binding for centroid_sources with its standard centroid_com."""

import hashlib
import inspect
from functools import wraps
from pathlib import Path

import numpy as np
import photutils
from photutils import centroids
from photutils.centroids import _utils, core
from photutils.utils import _deprecation, _overlap, _parameters, _quantity_helpers

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_FILES = {
    core: "88098f5455d9fe5875c3634192fe0397ea913b90769929c330e7b48a0ebccad2",
    _utils: "4f6257ff53d647ea345008124392ab508aad95bc89cd36079ee6e556ac508b3d",
    _overlap: "1eb5136a7ac000e98bb7f7fbd92929bef4399dd1662f72c112a760ee7e05828b",
    _deprecation: "0b937377196302761f5f4e61bbcc3a278efbc0e13b2f8e0fb596241e32180796",
    _parameters: "15baf29baa91773c841d56b59ac0b87fe8f2d3f6be28491c4ec59bb151d9d27d",
    _quantity_helpers: "8906651d9e1efd2b7b6e4c31ad42f7d49f0f70793e1a66df98ffcf61b2dcc959",
}
_SOURCE = core.centroid_sources
_COM = core.centroid_com
_POLICY = dict(over="warn", divide="warn", invalid="warn", under="ignore")
_SIGNATURE = inspect.signature(_SOURCE)
_HELPERS = (
    (core, "centroid_com", _COM),
    (centroids, "centroid_com", _COM),
    (core, "_process_data_mask", _utils._process_data_mask),
    (core, "overlap_slices", _overlap.overlap_slices),
    (core, "as_pair", _parameters.as_pair),
    (core, "process_quantities", _quantity_helpers.process_quantities),
    *((np, k, getattr(np, k)) for k in ("sum", "isfinite", "all", "any", "ogrid", "asanyarray")),
)


def _supported():
    try:
        return (
            np.__version__ == "2.5.5"
            and photutils.__version__ == "3.1.1"
            and _SIGNATURE.parameters["centroid_func"].default is _COM
            and _SOURCE.__wrapped__.__globals__ is vars(core)
            and _COM.__wrapped__.__globals__ is vars(core)
            and all(
                hashlib.sha256(Path(mod.__file__).read_bytes()).hexdigest() == expected
                for mod, expected in _FILES.items()
            )
        )
    except (OSError, AttributeError, TypeError, KeyError):
        return False


_SUPPORTED = _supported()


def _plain(a, ndim):
    return type(a) is np.ndarray and a.ndim == ndim and a.flags.aligned and a.flags.c_contiguous


_SCALARS = (int, float, np.int32, np.int64, np.float64)


def _coordinates(p):
    # Photutils first uses atleast_1d. Accept simple containers only,
    # avoiding conversion hooks or repeated reads from a user iterator.
    if type(p) is not np.ndarray:
        if type(p) in (tuple, list):
            if len(p) > 4_194_304 or any(type(v) not in _SCALARS for v in p):
                return None
        elif type(p) not in _SCALARS:
            return None
        try:
            p = np.atleast_1d(p)
        except (ValueError, TypeError, OverflowError):
            return None
    if (
        p.ndim > 1
        or not 1 <= p.size <= 4_194_304
        or not p.flags.aligned
        or p.dtype not in (np.float64, np.int32, np.int64)
    ):
        return None
    return np.ascontiguousarray(p, dtype=np.float64)


def _batch(
    data, xpos, ypos, box_size=11, footprint=None, mask=None, centroid_func=_COM, kwargs=None
):
    if (
        centroid_func is not _COM
        or kwargs
        and (len(kwargs) != 1 or kwargs.get("error", 1) is not None)
        or not _plain(data, 2)
        or data.dtype not in (np.float32, np.float64)
        or np.geterr() != _POLICY
        or np.getbufsize() < 8192
    ):
        return None
    xpos = _coordinates(xpos)
    ypos = _coordinates(ypos)
    if xpos is None or ypos is None or len(xpos) != len(ypos):
        return None
    if mask is not None:
        if not _plain(mask, 2) or mask.dtype != np.bool_ or mask.shape != data.shape:
            return None
        mask = mask.view(np.uint8)
    if footprint is not None:
        if not _plain(footprint, 2) or footprint.dtype != np.bool_:
            return None
        shape = footprint.shape
        footprint = footprint.view(np.uint8)
    else:
        shape = (box_size, box_size) if type(box_size) is int else box_size
        if (
            type(shape) is not tuple
            or len(shape) != 2
            or any(type(side) is not int or side <= 0 or side % 2 != 1 for side in shape)
        ):
            return None
    if not 1 <= shape[0] * shape[1] <= 4096:
        return None
    return _native.centroid_stamps(data, xpos, ypos, shape, mask, footprint)


def bindings(active, original, scoped):
    if not _SUPPORTED or _overlap._astropy_overlap_slices is not original:
        return []
    if core.centroid_sources is not _SOURCE or centroids.centroid_sources is not _SOURCE:
        return []

    @wraps(_SOURCE)
    def batched(*args, **kwargs):
        if (
            active()
            and acceleration_enabled()
            and len(args) <= 3
            and _overlap._astropy_overlap_slices is scoped
            and core.centroid_sources is centroids.centroid_sources is batched
            and all(getattr(mod, name, None) is f for mod, name, f in _HELPERS)
        ):
            try:
                bound = _SIGNATURE.bind(*args, **kwargs)
            except TypeError:
                return _SOURCE(*args, **kwargs)
            centers = _batch(**bound.arguments)
            if centers is not None:
                record_dispatch("photutils.centroid_sources", "rust", "center of mass")
                return centers[:, 0], centers[:, 1]
            record_dispatch("photutils.centroid_sources", "photutils", "reference")
        return _SOURCE(*args, **kwargs)

    return [
        (_overlap, "_astropy_overlap_slices", original, scoped),
        (core, "centroid_sources", _SOURCE, batched),
        (centroids, "centroid_sources", _SOURCE, batched),
    ]
