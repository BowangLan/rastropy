"""Guard Reproject's private 2D map call. No image values are cached."""

from struct import pack
from types import FunctionType

import numpy as np
import scipy
from reproject import _array_utils as arrays
from reproject.interpolation import _core as core
from reproject.interpolation import _high_level as high
from scipy import ndimage
from scipy.ndimage import _interpolation

from .. import _native
from .._table_scope import _canonical
from ._mapping import _DEFAULT_ERR, _model_key, _ordinary, _ready, _source

_KERNEL = getattr(_native, "reproject_sample", None)
_CVAL = np.nan
_TARGET = arrays.map_coordinates
_BINDINGS = tuple(
    (module, name, getattr(module, name))
    for module, names in (
        (
            arrays,
            (
                "map_coordinates",
                "_clip_coords",
                "at_least_float32",
                "iterate_chunks",
                "find_chunk_shape",
            ),
        ),
        (_interpolation, ("map_coordinates",)),
    )
    for name in names
)
_FUNCTIONS = tuple(
    (f, f.__code__, f.__defaults__, f.__kwdefaults__)
    for _, _, f in _BINDINGS
    if type(f) is FunctionType
)
_F64 = np.dtype("f8")
_IMAGES = tuple(map(np.dtype, ("f4", ">f4", "f8", ">f8")))
_KEYS = {"output", "mode", "cval", "order", "max_chunk_size"}
_FULL_KEYS = {
    "shape_out",
    "array_out",
    "return_footprint",
    "output_footprint",
    "order",
    "roundtrip_coords",
}
_FULL = core._reproject_full
_VALIDATE = core._validate_wcs
_GRID = getattr(_native.WcsGridCache, "sample_grid", None)
_REGULAR = tuple((k, getattr(np, k)) for k in ("meshgrid", "arange", "array", "empty", "isnan"))
_GRID_CODES = tuple((f, f.__code__) for f in (_FULL, _VALIDATE) if type(f) is FunctionType)


def _unchanged():
    return (
        getattr(_native, "reproject_sample", None) is _KERNEL
        and ndimage.map_coordinates is _interpolation.map_coordinates
        and all(vars(m).get(k) is v for m, k, v in _BINDINGS)
        and all(
            f.__code__ is code and f.__defaults__ is defaults and f.__kwdefaults__ is kw
            for f, code, defaults, kw in _FUNCTIONS
        )
    )


def admit(core):
    if (
        _KERNEL is None
        or np.__version__ != "2.5.5"
        or scipy.__version__ != "1.18.1"
        or getattr(core, "map_coordinates", None) is not _TARGET
        or type(_CVAL) is not float
        or pack(">d", _CVAL) != bytes.fromhex("7ff8000000000000")
        or not _source(core, "442b53ced5133ca7c65ed754d8f5578c97aa03c1a79ae651a464ffb5c649f65a")
        or not _source(arrays, "7e2b5c66b34ba5c8796911e324db9b9cc40f392501f5e18835c3cd76dc78a88f")
        or not _source(
            _interpolation, "0e834f3b96ddf80ad96f30ecd3b5499fcfd3e3e049674e29a08c1c4b5dec8190"
        )
        or not _unchanged()
    ):
        return None
    try:
        sources = {}
        for module, name, fn in _BINDINGS:
            _canonical(fn, sources)
            if fn.__globals__ is not vars(module) or fn.__code__.co_name != name:
                return None
    except (OSError, AttributeError, RuntimeError):
        return None
    return _TARGET


def grid_admitted():
    if (
        _GRID is None
        or high._reproject_full is not _FULL
        or not _source(high, "5b191df147fc4c4741d60abd9a84b5fab53a508788432516c4b799a4eacf6107")
    ):
        return False
    try:
        sources = {}
        for fn in (_FULL, _VALIDATE):
            _canonical(fn, sources)
            if fn.__globals__ is not vars(core):
                return False
    except (OSError, AttributeError, RuntimeError):
        return False
    return True


def repeat(scope, checked, args, kw):
    """Sample a previous full output grid using this call's detector pixels."""
    if (
        len(args) != 3
        or any(type(k) is not str for k in kw)
        or kw.keys() != _FULL_KEYS
        or kw["roundtrip_coords"] is not True
        or type(kw["return_footprint"]) is not bool
        or kw["output_footprint"] is not None
        or type(kw["order"]) is not int
        or kw["order"] not in (0, 1)
        or core._reproject_full is not _FULL
        or core._validate_wcs is not _VALIDATE
        or core.np is not np
        or np.nan is not _CVAL
        or any(f.__code__ is not code for f, code in _GRID_CODES)
        or any(getattr(np, k, None) is not v for k, v in _REGULAR)
        or getattr(_native.WcsGridCache, "sample_grid", None) is not _GRID
        or not _unchanged()
        or not scope._grid.ready()
    ):
        return None
    image, detector, sky = args
    shape, out = kw["shape_out"], kw["array_out"]
    if (
        type(shape) is not tuple
        or len(shape) != 2
        or any(type(s) not in (int, np.int64) or not 2 <= s <= 2**24 for s in shape)
        or type(image) is not np.ndarray
        or image.ndim != 2
        or image.dtype not in _IMAGES
        or image.dtype.metadata is not None
        or min(image.shape) < 2
        or image.size > 2**24
        or not image.flags.c_contiguous
        or not image.flags.aligned
        or type(out) is not np.ndarray
        or out.shape != shape
        or out.dtype is not _F64
        or not out.flags.writeable
        or not out.flags.c_contiguous
        or not out.flags.aligned
        or not 8192 <= out.size <= 2**24
        or image.size > 16 * out.size
        or np.may_share_memory(image, out)
        or not _ordinary(detector, None)
        or not _ordinary(sky, None)
    ):
        return None
    _VALIDATE(detector, sky, image.shape, shape)
    key = _model_key(sky, detector, 1, out.size, True)
    if key is None:
        return None
    values = scope._cache.sample_grid(
        key,
        out.shape,
        image.view("u1"),
        (image.itemsize == 4, not image.dtype.isnative, kw["order"] == 1),
    )
    if values is None:
        return None
    # Replay the ordinary mapping hit's lazy initialization before any output write.
    if not _ready(detector) or not _ready(sky):
        checked(sky, detector, np.array([0.0, 1.0]), np.zeros(2))
    out.ravel()[:] = values
    if kw["return_footprint"]:
        return out, (~np.isnan(out)).astype(float)
    return out


def apply(args, kwargs):
    if (
        len(args) != 2
        or any(type(k) is not str for k in kwargs)
        or kwargs.keys() != _KEYS
        or type(kwargs["order"]) is not int
        or kwargs["order"] not in (0, 1)
        or type(kwargs["mode"]) is not str
        or kwargs["mode"] != "constant"
        or kwargs["cval"] is not _CVAL
        or type(kwargs["max_chunk_size"]) is not int
        or kwargs["max_chunk_size"] != 256 * 1024**2
        or np.geterr() != _DEFAULT_ERR
        or np.geterrcall() is not None
        or np.getbufsize() != 8192
        or not _unchanged()
    ):
        return None
    image, coords = args
    output = kwargs["output"]
    for a in (image, coords, output):
        if (
            type(a) is not np.ndarray
            or not a.flags.c_contiguous
            or not a.flags.aligned
            or a.dtype.metadata is not None
        ):
            return None
    if (
        image.ndim != 2
        or image.dtype not in _IMAGES
        or min(image.shape) < 2
        or image.size > 2**24
        or coords.dtype != _F64
        or coords.ndim != 2
        or coords.shape[0] != 2
        or not 4096 <= coords.shape[1] <= 2**24
        or image.size > 16 * coords.shape[1]
        or not (output.dtype == _F64 or (image.itemsize == 4 and output.dtype == np.dtype("f4")))
        or output.shape != (coords.shape[1],)
        or not output.flags.writeable
        or np.may_share_memory(output, image)
        or np.may_share_memory(output, coords)
    ):
        return None
    values = _KERNEL(
        image.view("u1"),
        coords,
        image.itemsize == 4,
        not image.dtype.isnative,
        kwargs["order"] == 1,
    )
    if values is None:
        return None
    output[:] = values
    return output
