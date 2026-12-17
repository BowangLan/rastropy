"""Temporary reductions for spectral-cube 0.7.0, preserving public projections."""

import hashlib
import inspect
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path

import astropy
import numpy as np
import spectral_cube
from spectral_cube import SpectralCube, _moments, base_class, cube_utils, masks
from spectral_cube import spectral_cube as core

from . import _native
from ._config import acceleration_enabled, record_dispatch
from ._table_scope import _canonical

_REDUCE = getattr(_native, "cube_moment", None)
_OWNER = ContextVar("rastropy_cube_moment_owner", default=None)
_FILES = {
    _moments: "b592a5a6491dd894d6522789768668f06f440c54255bddb35fce9869235712df",
    masks: "e2753a48efb4cf7dc441097d62642c81f378ae2281347805eb4916a499509a62",
    core: "f562b5dda31e3d7bd904535f4f9047c659d90a06905ea8c659d87b81d3132e7a",
    base_class: "657200b4ee9265d7444bedcf3b7d19d867546b6b67a4901d1f901a5f2e78e777",
    cube_utils: "337f1e9811fe3cd278711159a4979474f61bdb22ba563c84718d8328fd609ef0",
}
_METHODS = ("moment_cubewise", "moment_slicewise", "moment_raywise")
_ORIGINAL = {name: getattr(_moments, name) for name in _METHODS}
_CUBE = (
    "_pix_size_slice",
    "_pix_cen",
    "_get_filled_data",
    "_iter_rays",
    "_get_flat_shape",
    "flattened",
    "_is_huge",
    "unit",
    "shape",
)
_MASK = ("_validate_wcs", "_include", "include", "exclude", "_exclude", "_filled", "_flattened")
_LAZY = masks.LazyMask
_BINDINGS = tuple(
    (owner, name, getattr(owner, name))
    for owner, methods in (
        (SpectralCube, _CUBE),
        (_LAZY, _MASK),
        (_moments, ("_slice0", "_slice1", "_moment_shp", "allbadtonan")),
        (np, ("isfinite", "nansum", "nan_to_num")),
    )
    for name in methods
)
_TYPES = {np.dtype(key): i for i, key in enumerate(("<f4", ">f4", "<f8", ">f8"))}
_DEFAULT = dict(over="warn", invalid="warn", divide="warn", under="ignore")
# SpectralCube.linewidth_sigma suppresses invalid sqrt on negative variance.
_LINEWIDTH = dict(_DEFAULT, invalid="ignore")


def _installed():
    if _REDUCE is None or spectral_cube.__version__ != "0.7.0":
        return False
    try:
        if any(
            hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() != digest
            for m, digest in _FILES.items()
        ):
            return False
        sources = {}
        for f in _ORIGINAL.values():
            _canonical(f, sources)
    except (OSError, AttributeError, TypeError, RuntimeError):
        return False
    return True


_STANDARD = _installed()


def _eligible(cube, order, axis, progressbar, method):
    if (
        type(cube) is not SpectralCube
        or type(axis) is not int
        or axis != 0
        or type(order) is not int
        or not 0 <= order <= 2
        or progressbar is not False
        or not acceleration_enabled()
        or threading.current_thread() is not threading.main_thread()
        or np.geterr() not in (_DEFAULT, _LINEWIDTH)
        or np.getbufsize() != 8192
        or not _native.short_stack_fp_supported()
        or any(getattr(obj, name, None) is not f for obj, name, f in _BINDINGS)
        or not vars(cube).keys().isdisjoint(_CUBE)
    ):
        return False
    data, mask = cube._data, cube._mask
    if (
        type(data) is not np.ndarray
        or data.ndim != 3
        or data.dtype not in _TYPES
        or data.dtype.metadata is not None
        or type(mask) is not _LAZY
        or mask._function is not np.isfinite
        or not vars(mask).keys().isdisjoint(_MASK)
        or type(mask._wcs_whitelist) is not set
        or type(cube._cache) is not dict
    ):
        return False
    # A sliced or unit-converted cube can have separate views of the same
    # storage. Pointer equality alone is insufficient for a permuted mask.
    original = mask._data
    if original is not data and not (
        type(original) is np.ndarray
        and original.shape == data.shape
        and original.dtype == data.dtype
        and original.strides == data.strides
        and original.ctypes.data == data.ctypes.data
    ):
        return False
    channels, rows, columns = data.shape
    plane, row, item = data.strides
    return (
        2 <= channels <= 4096
        and min(rows, columns) >= 2
        and rows * columns <= 1 << 22
        and data.size <= 1 << 28
        and item == data.itemsize
        and row >= columns * item
        and plane >= row * rows
        and (data.flags.c_contiguous or data.size <= 1 << 24)
        # Preserve SpectralCube's temporary-file behavior on huge filled arrays.
        and (method == 2 or not cube._is_huge)
    )


def _validate(cube):
    # For a LazyMask with np.isfinite the only lasting side effect of
    # include/exclude is this validation and insertion in the WCS whitelist.
    cube._mask._validate_wcs(cube._data, cube._wcs, wcs_tolerance=cube._wcs_tolerance)


def _calculate(cube, order, method):
    # Populate the real caches in the order used by the selected algorithm.
    if method == 1:
        if order == 0:
            _validate(cube)
            step = cube._pix_size_slice(0)
            z = np.zeros(cube.shape[0])
        else:
            step = cube._pix_size_slice(0)
            z = cube._pix_cen()[0]
            _validate(cube)
    else:
        z = cube._pix_cen()[0]
        if method == 0:
            _validate(cube)
        step = cube._pix_size_slice(0)
        if method == 2:
            _validate(cube)
    if type(step) is not np.float64:
        return None
    if method != 1 or order != 0:
        if (
            type(z) is not np.ndarray
            or z.dtype != np.float64
            or z.shape != cube.shape
            or z.strides != (8, 0, 0)
            or not z.flags.aligned
        ):
            return None
        z = z[:, 0, 0]
    a = cube._data
    raw = np.ascontiguousarray(a).view(np.uint8).reshape(a.shape[0], -1)
    out = _REDUCE(raw, z, float(step), order, method, _TYPES[a.dtype])
    # np.nansum and the two explicit strategies own their output. Keep this
    # true even when users inspect the base of a Projection's Quantity view.
    if out is None:
        return None
    return out.reshape(a.shape[1:]).copy()


def _wrapper(name, method, owner, hooks):
    original = _ORIGINAL[name]
    signature = inspect.signature(original)

    @wraps(original)
    def wrapped(*args, **kwargs):
        if _OWNER.get() is owner and all(getattr(_moments, k, None) is v for k, v in hooks.items()):
            try:
                bound = signature.bind(*args, **kwargs)
            except TypeError:
                return original(*args, **kwargs)
            call = bound.arguments
            cube, order = call["cube"], call["order"]
            if _eligible(cube, order, call["axis"], call.get("progressbar", False), method):
                result = _calculate(cube, order, method)
                if result is not None:
                    record_dispatch("spectral_cube." + name, "rust", str(order))
                    return result
            record_dispatch("spectral_cube." + name, "astropy", "reference")
        return original(*args, **kwargs)

    return wrapped


@contextmanager
def scope():
    """Replace only the three reductions. Do not replace the public method."""
    if (
        not _STANDARD
        or not acceleration_enabled()
        or _OWNER.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or np.__version__ != "2.5.5"
        or astropy.__version__ != "7.2.4"
        or any(getattr(_moments, k, None) is not v for k, v in _ORIGINAL.items())
    ):
        yield
        return
    owner, hooks = object(), {}
    token = _OWNER.set(owner)
    try:
        for i, name in enumerate(_METHODS):
            hooks[name] = _wrapper(name, i, owner, hooks)
            setattr(_moments, name, hooks[name])
        yield
    finally:
        _OWNER.reset(token)
        for name, wrapper in hooks.items():
            if getattr(_moments, name, None) is wrapper:
                setattr(_moments, name, _ORIGINAL[name])
