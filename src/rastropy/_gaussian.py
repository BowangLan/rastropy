"""Scoped Gaussian line and image evaluation and optional Photutils rendering."""

import inspect
import threading
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.modeling import Parameter
from astropy.modeling.models import Gaussian2D
from astropy.modeling.utils import ellipse_extent
from astropy.table import Column, QTable, Table

from . import _gaussian_line, _native
from ._config import acceleration_enabled, record_dispatch

_CURRENT = ContextVar("rastropy_gaussian", default=None)
_DESCRIPTOR = vars(Gaussian2D)["evaluate"]
_EVALUATE = Gaussian2D.evaluate
_CALL = Gaussian2D.__call__
_BOX = Gaussian2D._bounding_box
_LIMITS = {
    "amplitude": (-1e20, 1e20),
    "x_mean": (-1e6, 1e6),
    "y_mean": (-1e6, 1e6),
    "x_stddev": (0.01, 1024),
    "y_stddev": (0.01, 1024),
    "theta": (-100, 100),
}
_FIELDS = tuple(_LIMITS)
_MAX_PIXELS = 16_777_216
_MAX_IMAGE = 67_108_864
_GRID = "modeling.Gaussian2D.evaluate"
_IMAGE = "photutils.datasets.make_model_image"


def _coefficients(sx, sy, theta):
    # Preserve the arithmetic of Gaussian2D.evaluate, including sin(2t).
    c2 = np.cos(theta) ** 2
    s2 = np.sin(theta) ** 2
    cross = np.sin(2.0 * theta)
    xx, yy = sx**2, sy**2
    return (0.5 * (c2 / xx + s2 / yy), 0.5 * (cross / xx - cross / yy), 0.5 * (s2 / xx + c2 / yy))


def _bounded(x, low, high):
    return low <= x.min() and x.max() <= high


def _grid(args):
    x, y, *params = args
    for v in (x, y):
        if (
            type(v) is not np.ndarray
            or v.dtype != np.float64
            or v.ndim != 2
            or not 256 <= v.size <= _MAX_PIXELS
            or not v.flags.c_contiguous
            or not v.flags.aligned
        ):
            return None
    if x.shape != y.shape:
        return None
    for v in params:
        if type(v) is np.ndarray and v.dtype == np.float64 and v.shape == (1,):
            continue
        if type(v) not in (int, float, np.float64, np.int64):
            return None
    amp, _, _, sx, sy, theta = params
    values = [v.item() if type(v) is np.ndarray else v for v in params]
    if not (
        all(-1e8 <= v <= 1e8 for v in values)
        and min(values[3:5]) >= 1e-4
        and abs(values[5]) <= 100
        and _bounded(x, -1e8, 1e8)
        and _bounded(y, -1e8, 1e8)
    ):
        return None
    a, b, c = _coefficients(sx, sy, theta)
    coefficients = values[1:3] + [np.asarray(v).item() for v in (a, b, c)]
    e = _native.gaussian_xy(x, y, coefficients)
    result = np.exp(e.reshape(x.shape))
    result *= amp
    return result


def _pair(value):
    return (
        type(value) is tuple
        and len(value) == 2
        and all(type(v) is int and 1 <= v <= 65536 for v in value)
    )


def _ordinary_model(model):
    if (
        type(model) is not Gaussian2D
        or Gaussian2D._bounding_box is not _BOX
        or Gaussian2D.__call__ is not _CALL
        or model.param_names != _FIELDS
        or model._user_bounding_box is not None
        or model._n_models != 1
        or not vars(model).keys() <= _MODEL_FIELDS
    ):
        return False
    # Photutils reads the template bounding box before applying any table
    # overrides. An invalid template can emit warnings even if every row is safe.
    for name, (low, high) in _LIMITS.items():
        p = vars(model).get(name)
        if (
            type(p) is not Parameter
            or p._unit is not None
            or p._setter is not None
            or p._getter is not None
            or p._validator is not None
            or p._tied is not False
            or type(p._value) is not np.ndarray
            or p._value.shape != ()
            or p._value.dtype != np.float64
            or not low <= p._value.item() <= high
        ):
            return False
    return True


_MODEL_FIELDS = frozenset(_FIELDS) | {
    "_inputs",
    "_outputs",
    "_name",
    "_mconstraints",
    "_model_set_axis",
    "_param_metrics",
    "_n_models",
    "_parameters",
    "_input_units_strict",
    "_input_units_allow_dimensionless",
    "_constraints_cache",
}


def _catalog(opts):
    shape, model, table = opts["shape"], opts["model"], opts["params_table"]
    if type(shape) is int:
        shape = (shape, shape)
    factor = opts["bbox_factor"]
    if factor is None:
        factor = 5.5
    fixed = opts["model_shape"]
    if type(fixed) is int:
        fixed = (fixed, fixed)
    if not (
        _pair(shape)
        and shape[0] * shape[1] <= _MAX_IMAGE
        and (fixed is None or _pair(fixed))
        and type(factor) in (float, int)
        and 0.125 <= factor <= 16
        and type(opts["x_name"]) is str
        and opts["x_name"] == "x_mean"
        and type(opts["y_name"]) is str
        and opts["y_name"] == "y_mean"
        and opts["params_map"] is None
        and opts["progress_bar"] is False
        and type(opts["discretize_method"]) is str
        and opts["discretize_method"] == "center"
        and type(table) in (QTable, Table)
        and _ordinary_model(model)
    ):
        return None
    names = table.colnames
    if not (
        set(names) <= set(_FIELDS) | {"id", "flux", "local_bkg"}
        and "x_mean" in names
        and "y_mean" in names
    ):
        return None
    columns = {}
    for name in names:
        col = table.columns[name]
        if (
            type(col) is not Column
            or col.unit is not None
            or col.ndim != 1
            or col.dtype not in (np.dtype("float64"), np.dtype("int64"))
            or not col.flags.c_contiguous
            or not col.flags.aligned
            or col.indices
        ):
            return None
        columns[name] = col.data
    n = len(columns["x_mean"])
    if not 1 <= n <= 1_000_000 or any(len(v) != n for v in columns.values()):
        return None
    for name in _FIELDS:
        if name not in columns:
            columns[name] = np.full(n, getattr(model, name).value, dtype=np.float64)
    params = [columns[k].astype(np.float64, copy=False) for k in _FIELDS]
    if not all(_bounded(v, *bounds) for v, bounds in zip(params, _LIMITS.values(), strict=True)):
        return None
    amp, x, y, sx, sy, theta = params
    sky = columns.get("local_bkg")
    if sky is not None and not _bounded(sky, -1e20, 1e20):
        return None

    if fixed is None:
        dx, dy = ellipse_extent(factor * sx, factor * sy, theta)
        # Taking ceil(2*dx) can differ by one pixel at a translated edge.
        h = np.ceil((y + dy) - (y - dy))
        w = np.ceil((x + dx) - (x - dx))
    else:
        h, w = fixed
    y0 = np.ceil(y - h / 2.0)
    x0 = np.ceil(x - w / 2.0)
    y1 = np.minimum(shape[0], y0 + h)
    x1 = np.minimum(shape[1], x0 + w)
    x0 = np.maximum(0.0, x0)
    y0 = np.maximum(0.0, y0)
    keep = (x0 < x1) & (y0 < y1)
    count = np.sum((x1[keep] - x0[keep]) * (y1[keep] - y0[keep]))
    if count > _MAX_PIXELS:
        return None
    a, b, c = _coefficients(sx, sy, theta)
    plan = np.column_stack(
        (x0, x1, y0, y1, x, y, a, b, c, amp, np.zeros(n) if sky is None else sky)
    )
    if not keep.all():
        plan = plan[keep]
    exponents = _native.gaussian_stamps(plan, *shape)
    np.exp(exponents, out=exponents)
    return _native.gaussian_image(plan, exponents, *shape)


class GaussianScope:
    def __init__(self, photutils):
        self.photutils = photutils
        self.bindings = []
        self.active = self.restored = False
        self.images = self.grids = self.fallbacks = 0
        self.lines = self.derivatives = 0

    def _active(self):
        return (
            self.active
            and _CURRENT.get() is self
            and threading.current_thread() is threading.main_thread()
            and astropy.__version__ == "7.2.4"
            and np.__version__ in ("2.4.6", "2.5.5")
            and acceleration_enabled()
            and vars(Gaussian2D).get("evaluate") is self.binding
            and np.geterr() == dict(divide="warn", over="warn", under="ignore", invalid="warn")
        )

    def _catalog_bindings(self):
        import photutils
        from photutils import datasets
        from photutils.datasets import examples, images

        original = images.make_model_image
        if (
            photutils.__version__ != "3.1.1"
            or not inspect.isfunction(original)
            or original.__module__ != images.__name__
            or original.__name__ != "make_model_image"
            or datasets.make_model_image is not original
            or examples.make_model_image is not original
        ):
            raise RuntimeError("Expected the Photutils 3.1.1 make_model_image bindings")
        sig = inspect.signature(original)

        @wraps(original)
        def make_image(*args, **kwargs):
            if self._active() and np.__version__ == "2.5.5" and photutils.__version__ == "3.1.1":
                try:
                    bound = sig.bind(*args, **kwargs)
                except TypeError:
                    pass
                else:
                    bound.apply_defaults()
                    result = _catalog(bound.arguments)
                    if result is not None:
                        self.images += 1
                        record_dispatch(_IMAGE, "rust", "ordered Gaussian stamps")
                        return result
            self.fallbacks += 1
            record_dispatch(_IMAGE, "astropy", "original Photutils")
            token = _CURRENT.set(None)
            try:
                return original(*args, **kwargs)
            finally:
                _CURRENT.reset(token)

        return [
            (mod, "make_model_image", original, make_image) for mod in (datasets, examples, images)
        ]

    def __enter__(self):
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Gaussian scope requires the main thread")
        if self.bindings or vars(Gaussian2D).get("evaluate") is not _DESCRIPTOR:
            raise RuntimeError("Gaussian binding already in use")

        @wraps(_EVALUATE)
        def evaluate(*args, **kwargs):
            if len(args) == 8 and not kwargs and self._active():
                out = _grid(args)
                if out is not None:
                    self.grids += 1
                    record_dispatch(_GRID, "rust", "Gaussian polynomial")
                    return out
            self.fallbacks += 1
            record_dispatch(_GRID, "astropy", "reference evaluation")
            return _EVALUATE(*args, **kwargs)

        self.binding = staticmethod(evaluate)
        extra = self._catalog_bindings() if self.photutils else []
        extra.extend(_gaussian_line.bindings(self))
        self.bindings = [(Gaussian2D, "evaluate", _DESCRIPTOR, self.binding), *extra]
        for obj, name, _, binding in self.bindings:
            setattr(obj, name, binding)
        self.token = _CURRENT.set(self)
        self.active = True
        return self

    def __exit__(self, kind, value, tb):
        if not self.active or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Inactive or foreign Gaussian scope")
        _CURRENT.reset(self.token)
        del self.token
        self.active = False
        self.restored = True
        for obj, name, original, binding in reversed(self.bindings):
            if vars(obj).get(name) is binding:
                setattr(obj, name, original)
            else:
                self.restored = False
        if not self.restored and kind is None:
            raise RuntimeError("Gaussian binding replaced during scope")
        return False

    def snapshot(self):
        return dict(
            images=self.images,
            grids=self.grids,
            fallbacks=self.fallbacks,
            active=self.active,
            restored=self.restored,
        )
