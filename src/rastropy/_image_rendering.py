"""Guard the normalization and color lookup used by ordinary Astropy images."""

import hashlib
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from types import FunctionType

import astropy
import matplotlib
import numpy as np
from astropy.visualization import mpl_normalize, stretch
from matplotlib import colors

from . import _native
from ._config import acceleration_enabled, record_dispatch

_NORM = mpl_normalize.ImageNormalize
_CMAP = colors.Colormap
_MAPS = (colors.ListedColormap, colors.LinearSegmentedColormap)
_LINEAR, _SQRT = stretch.LinearStretch, stretch.SqrtStretch
_NORMALIZE, _COLORS = _NORM.__call__, _CMAP.__call__
_SCALE = getattr(_native, "display_normalize", None)
_PAINT = getattr(_native, "display_colors", None)
_F64 = np.dtype("f8")
_TYPES = {np.dtype(order + k): k for k in ("u1", "u2", "i2", "f4", "f8") for order in "<>"}
_OWNER = ContextVar("rastropy_image_rendering", default=None)
_DEFAULTS = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_FILES = (
    (mpl_normalize, "490b412c4e16e988ffee49718e93372e6356e50f157a0e735e63628b81d1f1cb"),
    (stretch, "f91398cb6810ce3db775b2f16bdaee4cfa789c36a246eba7d0f250a34b222bd6"),
    (colors, "ef4173f9e8310bc75714e32c3855719c27916c6c651b5c94e39f00163842cf04"),
)
_METHODS = (
    (_NORMALIZE, mpl_normalize, "ImageNormalize.__call__"),
    (_COLORS, colors, "Colormap.__call__"),
    (_LINEAR.__call__, stretch, "LinearStretch.__call__"),
    (_SQRT.__call__, stretch, "SqrtStretch.__call__"),
    (_NORM._set_limits, mpl_normalize, "ImageNormalize._set_limits"),
    (_CMAP._get_rgba_and_mask, colors, "Colormap._get_rgba_and_mask"),
)
_CODES = tuple(getattr(f, "__code__", None) for f, _, _ in _METHODS)
_BINDINGS = tuple(
    (owner, k, getattr(owner, k))
    for owner, keys in (
        (_LINEAR, ("__call__",)),
        (_SQRT, ("__call__",)),
        (_NORM, ("_set_limits", "vmin", "vmax", "clip")),
        (_MAPS[0], ("_get_rgba_and_mask", "_ensure_inited", "_init")),
        (_MAPS[1], ("_get_rgba_and_mask", "_ensure_inited", "_init")),
        (np, ("array", "subtract", "true_divide", "clip", "sqrt", "multiply")),
        (np.ma, ("array", "is_masked", "MaskedArray")),
        (np.ma.MaskedArray, ("filled", "mask", "data")),
        (stretch, ("_prepare",)),
    )
    for k in keys
)


def _supported():
    if (
        astropy.__version__ != "7.2.4"
        or np.__version__ not in ("2.4.6", "2.5.5")
        or matplotlib.__version__ != "3.11.2"
        or _SCALE is None
        or _PAINT is None
        or any(
            type(f) is not FunctionType or f.__qualname__ != name or f.__globals__ is not vars(mod)
            for f, mod, name in _METHODS
        )
    ):
        return False
    try:
        return all(
            hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() == v for m, v in _FILES
        )
    except (OSError, TypeError, AttributeError):
        return False


def _pixels(x):
    if (
        type(x) not in (np.ndarray, np.ma.MaskedArray)
        or x.ndim != 2
        or not 4096 <= x.size <= 1 << 26
    ):
        return None
    if x.dtype.metadata is not None or not x.flags.c_contiguous:
        return None
    if type(x) is np.ndarray:
        return x
    a = x.data
    mask = x.mask
    if type(a) is not np.ndarray or (
        mask is not np.ma.nomask
        and (type(mask) is not np.ndarray or mask.dtype != np.bool_ or mask.shape != a.shape)
    ):
        return None
    return a


def _scale(obj, x, clip=None, invalid=None):
    if type(obj) is not _NORM or "_set_limits" in vars(obj):
        return None
    a = _pixels(x)
    if a is None or (kind := _TYPES.get(a.dtype)) is None:
        return None
    state = vars(obj)
    transform = state.get("stretch")
    if type(transform) is _LINEAR:
        if (
            type(getattr(transform, "slope", None)) is not int
            or transform.slope != 1
            or type(getattr(transform, "intercept", None)) is not int
            or transform.intercept != 0
        ):
            return None
    elif type(transform) is not _SQRT:
        return None
    if clip is None:
        clip = state.get("_clip")
    if invalid is None:
        invalid = state.get("invalid")
    lo, hi = state.get("_vmin"), state.get("_vmax")
    if type(clip) is not bool or any(
        type(z) not in (float, np.float64, int) or not -1e100 <= z <= 1e100
        for z in (lo, hi, invalid)
    ):
        return None
    # Normal Matplotlib limit setters produce floats. Avoid integer subtraction
    # with an independently rounded span for hand-edited instance state.
    if type(lo) is int or type(hi) is int or not 1e-100 <= (span := float(hi) - float(lo)) <= 1e100:
        return None
    mask = False
    if type(x) is np.ma.MaskedArray:
        if not clip:
            mask = x.mask
        if np.ma.is_masked(x):
            # Preserve the reference's fill in the original storage dtype.
            if kind not in ("f4", "f8") or abs(hi) > 1e37:
                return None
            a = x.filled(hi)
            if type(a) is not np.ndarray or not a.flags.c_contiguous:
                return None
    little = a.dtype.byteorder == "<" or (a.dtype.byteorder == "=" and sys.byteorder == "little")
    data = _SCALE(
        a.view(np.uint8), kind, little, [lo, span, invalid], clip, type(transform) is _SQRT
    )
    if data is None:
        return None
    record_dispatch(
        "visualization.ImageNormalize", "rust", "sqrt" if type(transform) is _SQRT else "linear"
    )
    return np.ma.array(data, mask=mask)


def _paint(obj, x, alpha=None, bytes=False):
    if (
        type(obj) not in _MAPS
        or alpha is not None
        or type(bytes) is not bool
        or any(k in vars(obj) for k in ("_get_rgba_and_mask", "_init", "_ensure_inited"))
    ):
        return None
    a = _pixels(x)
    if a is None or a.dtype is not _F64 or not a.flags.aligned:
        return None
    n = vars(obj).get("N")
    if type(n) is not int or not 1 <= n <= 65536:
        return None
    for i, name in enumerate(("_i_under", "_i_over", "_i_bad")):
        if type(vars(obj).get(name)) is not int or vars(obj)[name] != n + i:
            return None
    # Initialization belongs to Matplotlib, including special palette entries.
    obj._ensure_inited()
    lut = obj._lut
    if (
        type(lut) is not np.ndarray
        or lut.dtype is not _F64
        or lut.shape != (n + 3, 4)
        or not lut.flags.c_contiguous
    ):
        return None
    if bytes:
        if not (np.all(lut >= 0.0) and np.all(lut <= 1.0)):
            return None
        lut = (lut * 255).astype(np.uint8)
    rgba = _PAINT(a, lut.view(np.uint8), bytes)
    if rgba is None:
        return None
    if np.ma.is_masked(x):
        rgba[x.mask] = lut[-1]
    record_dispatch("matplotlib.Colormap", "rust", "bytes" if bytes else "float")
    return rgba


@contextmanager
def scope():
    if (
        threading.current_thread() is not threading.main_thread()
        or _OWNER.get() is not None
        or not acceleration_enabled()
        or _NORM.__call__ is not _NORMALIZE
        or _CMAP.__call__ is not _COLORS
        or not _supported()
    ):
        yield
        return
    owner = object()

    def active():
        return (
            _OWNER.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and _NORM.__call__ is normalize
            and _CMAP.__call__ is colors_for
            and np.geterr() == _DEFAULTS
            and np.geterrcall() is None
            and getattr(_native, "display_normalize", None) is _SCALE
            and getattr(_native, "display_colors", None) is _PAINT
            and all(fn.__code__ is code for (fn, _, _), code in zip(_METHODS, _CODES, strict=True))
            and all(getattr(o, k, None) is v for o, k, v in _BINDINGS)
            and _native.short_stack_fp_supported()
        )

    @wraps(_NORMALIZE)
    def normalize(*args, **kw):
        if len(args) == 2 and kw.keys() <= {"clip", "invalid"} and active():
            result = _scale(*args, **kw)
            if result is not None:
                return result
        return _NORMALIZE(*args, **kw)

    @wraps(_COLORS)
    def colors_for(*args, **kw):
        if len(args) == 2 and kw.keys() <= {"bytes", "alpha"} and active():
            result = _paint(*args, **kw)
            if result is not None:
                return result
        return _COLORS(*args, **kw)

    token = _OWNER.set(owner)
    try:
        _NORM.__call__ = normalize
        _CMAP.__call__ = colors_for
        yield
    finally:
        _OWNER.reset(token)
        if _NORM.__call__ is normalize:
            _NORM.__call__ = _NORMALIZE
        if _CMAP.__call__ is colors_for:
            _CMAP.__call__ = _COLORS
