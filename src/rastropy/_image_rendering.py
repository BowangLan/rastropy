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
    (colors.Normalize.__call__, colors, "Normalize.__call__"),
    (colors.Normalize.process_value, colors, "Normalize.process_value"),
    (_LINEAR.__call__, stretch, "LinearStretch.__call__"),
    (_SQRT.__call__, stretch, "SqrtStretch.__call__"),
    (getattr(_NORM, "_set_limits", None), mpl_normalize, "ImageNormalize._set_limits"),
    (getattr(_CMAP, "_get_rgba_and_mask", None), colors, "Colormap._get_rgba_and_mask"),
)
_CODES = tuple(getattr(f, "__code__", None) for f, _, _ in _METHODS)
_BINDINGS = tuple(
    # Older Matplotlib versions have no _ensure_inited. They must reach
    # the version check below without installing either replacement.
    (owner, k, getattr(owner, k, None))
    for owner, keys in (
        (colors.Normalize, ("__call__", "process_value", "clip", "vmin", "vmax")),
        (_LINEAR, ("__call__",)),
        (_SQRT, ("__call__",)),
        (_NORM, ("_set_limits", "vmin", "vmax", "clip")),
        (_MAPS[0], ("_get_rgba_and_mask", "_ensure_inited", "_init")),
        (_MAPS[1], ("_get_rgba_and_mask", "_ensure_inited", "_init")),
        (np, ("array", "subtract", "true_divide", "clip", "sqrt", "multiply")),
        (np.ma, ("array", "is_masked", "MaskedArray", "asarray", "getmask")),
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
        or any(value is None for _, _, value in _BINDINGS)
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


def _paint(obj, x, alpha=None, bytes=False, *, bounds=None):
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
    if bounds is None:
        rgba = _PAINT(a, lut.view(np.uint8), bytes)
    else:
        rgba = _PAINT(a, lut.view(np.uint8), bytes, bounds)
    if rgba is None:
        return None
    if np.ma.is_masked(x):
        rgba[x.mask] = lut[-1]
    method = "matplotlib.Colormap" if bounds is None else "matplotlib.Colorizer.to_rgba"
    record_dispatch(method, "rust", "bytes" if bytes else "float")
    return rgba


def _linear(obj, x, alpha=None, bytes=False, norm=True):
    if norm is not True or alpha is not None or type(bytes) is not bool:
        return None
    if type(x) is not np.ndarray and (
        type(x) is not np.ma.MaskedArray or x.mask is not np.ma.nomask
    ):
        return None
    scale, palette = vars(obj).get("_norm"), vars(obj).get("_cmap")
    if (
        type(scale) is not colors.Normalize
        or "process_value" in vars(scale)
        or scale.clip is not False
        or type(palette) not in _MAPS
        or type(palette).__call__ is not _CMAP.__call__
        or vars(palette).get("_isinit") is not True
    ):
        return None
    lo, hi = scale.vmin, scale.vmax
    if any(type(v) not in (float, np.float64) or not -1e100 <= v <= 1e100 for v in (lo, hi)):
        return None
    span = float(hi) - float(lo)
    if not 1e-100 <= span <= 1e100:
        return None
    return _paint(palette, x, bytes=bytes, bounds=(lo, span))


@contextmanager
def _linear_scope(active, enabled):
    # Older Matplotlib installations do not have Colorizer. Keep the original
    # display scope usable independently of this additional entry point.
    if not enabled or "bounds" not in (getattr(_PAINT, "__text_signature__", "") or ""):
        yield
        return
    from matplotlib import colorizer

    cls = colorizer.Colorizer
    original = cls.to_rgba
    try:
        valid = hashlib.sha256(Path(colorizer.__file__).read_bytes()).hexdigest() == (
            "f96873348d3e895b9cb46ef61d29fa0a19b2eb4f28d2ad890762d80b76b77868"
        )
    except (OSError, TypeError, AttributeError):
        valid = False
    if (
        not valid
        or type(original) is not FunctionType
        or (
            original.__globals__ is not vars(colorizer)
            or original.__qualname__ != "Colorizer.to_rgba"
        )
    ):
        yield
        return
    norm, cmap = cls.norm, cls.cmap
    code = original.__code__

    @wraps(original)
    def convert(*args, **kw):
        if (
            len(args) == 2
            and type(args[0]) is cls
            and kw.keys() <= {"bytes", "norm", "alpha"}
            and cls.to_rgba is convert
            and original.__code__ is code
            and active()
            and cls.norm is norm
            and cls.cmap is cmap
        ):
            result = _linear(*args, **kw)
            if result is not None:
                return result
        return original(*args, **kw)

    cls.to_rgba = convert
    try:
        yield
    finally:
        if cls.to_rgba is convert:
            cls.to_rgba = original


@contextmanager
def scope(*, fused=False):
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
        with _linear_scope(active, fused is True):
            yield
    finally:
        _OWNER.reset(token)
        if _NORM.__call__ is normalize:
            _NORM.__call__ = _NORMALIZE
        if _CMAP.__call__ is colors_for:
            _CMAP.__call__ = _COLORS
