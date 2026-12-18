"""Keep large scatter coordinates packed for Matplotlib's automatic legend search."""

import hashlib
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from types import FunctionType

import matplotlib
import numpy as np
from matplotlib import legend, transforms
from matplotlib.collections import Collection, PathCollection
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.text import Text
from matplotlib.transforms import Bbox, BboxBase

from . import _native
from ._config import acceleration_enabled, record_dispatch

_OWNER = ContextVar("rastropy_plot_legends", default=None)
_KERNEL = getattr(_native, "count_inside_box", None)
_AUTO = Legend._auto_legend_data
_BEST = Legend._find_best_position
_COUNT = BboxBase.count_contains
_DTYPE = np.dtype("float64")
_METHODS = (
    (_AUTO, legend, "Legend._auto_legend_data"),
    (_BEST, legend, "Legend._find_best_position"),
    (_COUNT, transforms, "BboxBase.count_contains"),
)
_CODES = tuple(getattr(f, "__code__", None) for f, _, _ in _METHODS)
_FILES = (
    (legend, "17a0bbd32ace3eb8172160eea55fbb3c1492c659d0f805ecf03126ebcb072a44"),
    (transforms, "109bd2c25aa8395cd25c11a94a3ac78a6f0c6da3db04500f486cc3967a6be0e8"),
)
_BINDINGS = (
    (BboxBase, "min"),
    (BboxBase, "max"),
    (Bbox, "get_points"),
    (Collection, "_prepare_points"),
    (PathCollection, "_prepare_points"),
    (np, "asarray"),
    (np, "concatenate"),
    (np, "errstate"),
    (legend, "Bbox"),
    (legend, "Line2D"),
    (legend, "Collection"),
)
_ORIGINALS = tuple(getattr(o, k) for o, k in _BINDINGS)


def _supported():
    if (
        matplotlib.__version__ != "3.11.2"
        or np.__version__ not in ("2.4.6", "2.5.5")
        or _KERNEL is None
        or sys.implementation.name != "cpython"
        or any(
            type(f) is not FunctionType or f.__qualname__ != name or f.__globals__ is not vars(m)
            for f, m, name in _METHODS
        )
    ):
        return False
    try:
        return all(
            hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() == digest
            for m, digest in _FILES
        )
    except (OSError, TypeError, AttributeError):
        return False


def _ordinary(points):
    return (
        type(points) is np.ndarray
        and points.ndim == 2
        and points.shape[1] == 2
        and points.dtype is _DTYPE
    )


def _artists(key):
    # Test the artist set before asking any artist to update its transformation.
    # Unknown active kinds delegate without preparing any collection twice.
    children = key.parent._children
    if type(children) is not list or not any(type(a) is PathCollection for a in children):
        return None
    for a in children:
        if type(a) not in (PathCollection, Line2D) and isinstance(
            a, (Collection, Line2D, Patch, Text)
        ):
            return None
    lines, arrays = [], []
    for a in children:
        if type(a) is Line2D:
            lines.append(a.get_transform().transform_path(a.get_path()))
        elif type(a) is PathCollection:
            _, transform, points, _ = a._prepare_points()
            if len(points):
                arrays.append(transform.transform(points))
    # This is the private temporary consumed only by the stock placement loop.
    # A direct call to _auto_legend_data must still return its list of rows.
    if arrays and all(_ordinary(p) for p in arrays):
        offsets = arrays[0] if len(arrays) == 1 else np.concatenate(arrays)
        if len(offsets):
            record_dispatch("Legend._auto_legend_data", "numpy", "packed offsets")
            return [], lines, offsets
    offsets = []
    for points in arrays:
        offsets.extend(points)
    return [], lines, offsets


@contextmanager
def scope():
    if (
        threading.current_thread() is not threading.main_thread()
        or _OWNER.get() is not None
        or not acceleration_enabled()
        or Legend._auto_legend_data is not _AUTO
        or Legend._find_best_position is not _BEST
        or BboxBase.count_contains is not _COUNT
        or Bbox.count_contains is not _COUNT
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
            and BboxBase.count_contains is count
            and Bbox.count_contains is count
            and Legend._auto_legend_data is data
            and Legend._find_best_position is _BEST
            and getattr(_native, "count_inside_box", None) is _KERNEL
            and all(f.__code__ is code for (f, _, _), code in zip(_METHODS, _CODES, strict=True))
            and all(
                getattr(o, k, None) is orig
                for (o, k), orig in zip(_BINDINGS, _ORIGINALS, strict=True)
            )
        )

    @wraps(_AUTO)
    def data(*args, **kwargs):
        if (
            len(args) == 2
            and not kwargs
            and type(args[0]) is Legend
            and active()
            and sys._getframe(1).f_code is _CODES[1]
            and args[0].isaxes
        ):
            result = _artists(args[0])
            if result is not None:
                return result
        return _AUTO(*args, **kwargs)

    @wraps(_COUNT)
    def count(*args, **kwargs):
        if len(args) == 2 and not kwargs and type(args[0]) is Bbox and _ordinary(args[1]):
            box, points = args
            if (
                256 <= len(points) <= 16_777_216
                and points.flags.c_contiguous
                and points.flags.aligned
                and active()
                and _ordinary(box._points)
                and box._points.shape == (2, 2)
                and "get_points" not in vars(box)
            ):
                with np.errstate(invalid="ignore"):
                    bounds = (*box.min, *box.max)
                    value = _KERNEL(points, bounds)
                if value is not None:
                    record_dispatch("Bbox.count_contains", "rust", "open rectangle")
                    return np.intp(value)
        return _COUNT(*args, **kwargs)

    token = _OWNER.set(owner)
    try:
        BboxBase.count_contains = count
        Legend._auto_legend_data = data
        yield
    finally:
        _OWNER.reset(token)
        if Legend._auto_legend_data is data:
            Legend._auto_legend_data = _AUTO
        if BboxBase.count_contains is count:
            BboxBase.count_contains = _COUNT
