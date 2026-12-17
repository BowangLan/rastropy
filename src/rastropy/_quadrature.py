"""Batch the first QUADPACK panel for ordinary unitless Gaussian models."""

import hashlib
import inspect
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path

import astropy
import numpy as np
import scipy
from astropy.convolution import utils
from astropy.modeling import Parameter
from astropy.modeling.models import Gaussian1D, Gaussian2D
from scipy import integrate
from scipy.integrate import _quadpack, _quadpack_py

from . import _native
from ._config import acceleration_enabled, record_dispatch
from ._table_scope import _canonical

_OWNER = ContextVar("rastropy_gaussian_integrals", default=None)
_ORIGINAL = {
    "discretize_integrate_1D": utils.discretize_integrate_1D,
    "discretize_integrate_2D": utils.discretize_integrate_2D,
}
_BINDINGS = [
    (owner, name, getattr(owner, name))
    for owner, names in (
        (integrate, ("quad", "dblquad", "nquad")),
        (_quadpack_py, ("_quad", "quad", "dblquad", "nquad")),
        (_quadpack, ("_qagse",)),
        (np, ("exp", "cos", "sin", "arange")),
        *(
            (
                cls,
                (
                    "evaluate",
                    "__call__",
                    "prepare_inputs",
                    "prepare_outputs",
                    "_param_sets",
                    "_pre_evaluate",
                    "_generic_evaluate",
                    "_post_evaluate",
                ),
            )
            for cls in (Gaussian1D, Gaussian2D)
        ),
    )
    for name in names
]
_FIELDS = {
    Gaussian1D: ("amplitude", "mean", "stddev"),
    Gaussian2D: ("amplitude", "x_mean", "y_mean", "x_stddev", "y_stddev", "theta"),
}
_DEFAULT_KEYS = {cls: set(vars(cls())) for cls in _FIELDS}
_POLICY = dict(over="warn", invalid="warn", divide="warn", under="ignore")


def _supported():
    if not (
        astropy.__version__ == "7.2.4"
        and scipy.__version__ == "1.18.1"
        and np.__version__ == "2.5.5"
        and hasattr(_native, "gaussian_integrals")
    ):
        return False
    try:
        # The order of the embedded sums and the stopping criterion matter.
        # Admit only the tested Linux x86-64 CPython 3.12 QUADPACK build.
        for module, digest in (
            (_quadpack, "df03afae0c0121e722aa8b41643fc17ecd4e6cdf667dc1526cff04bd1db81e67"),
            (_quadpack_py, "c59e4133f23ef272e488204c217caf36a38b5921fe0ffeeb2a8f1b804f5ba0d9"),
        ):
            if hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest() != digest:
                return False
        sources = {}
        for f in (
            *_ORIGINAL.values(),
            Gaussian1D.evaluate,
            Gaussian2D.evaluate,
            integrate.quad,
            integrate.dblquad,
            integrate.nquad,
            _quadpack_py._quad,
        ):
            _canonical(f, sources)
    except (OSError, AttributeError, TypeError, RuntimeError):
        return False
    return True


_SUPPORTED = _supported()


def _ordinary(model, cls):
    if (
        type(model) is not cls
        or set(vars(model)) != _DEFAULT_KEYS[cls]
        or model._n_models != 1
        or model._model_set_axis is not False
        or model.param_names != _FIELDS[cls]
        or model.inputs != (("x",) if cls is Gaussian1D else ("x", "y"))
        or model.outputs != (("y",) if cls is Gaussian1D else ("z",))
    ):
        return False
    for name in _FIELDS[cls]:
        param = vars(model)[name]
        if (
            type(param) is not Parameter
            or param._unit is not None
            or param._getter is not None
            or param._setter is not None
            or param._validator is not None
            or param._tied is not False
            or type(param._value) is not np.ndarray
            or param._value.shape
            or param._value.dtype != np.float64
        ):
            return False
        x = param._value.item()
        if name == "amplitude":
            if not 1e-20 <= x <= 1e20:
                return False
        elif name.endswith("stddev"):
            if not 0.01 <= x <= 1e4:
                return False
        elif not abs(x) <= (100 if name == "theta" else 1e7):
            return False
    return True


def _extent(bounds):
    if type(bounds) is not tuple or len(bounds) != 2:
        return 0
    for v in bounds:
        if type(v) not in (float, int, np.int32, np.int64, np.float64):
            return 0
        if not -1e7 <= v <= 1e7 or not (2.0 * v).is_integer():
            return 0
    length = float(bounds[1]) - float(bounds[0])
    return int(length) if length.is_integer() and 1 <= length <= 65536 else 0


def _nodes(bounds, size):
    centers = np.arange(*bounds, dtype=np.float64)
    return _native.gaussian_nodes(centers).reshape(size, 21)


def _batch(model, x_range, y_range=None):
    one = y_range is None
    nx = _extent(x_range)
    ny = 1 if one else _extent(y_range)
    if not 1 <= nx * ny <= 65536 or not _ordinary(model, Gaussian1D if one else Gaussian2D):
        return None
    x = _nodes(x_range, nx)
    if not one:
        y = _nodes(y_range, ny)
    # The public model still evaluates its own expression, including NumPy
    # exp. Limit peak scratch memory to a batch, and own the returned array.
    out = np.empty(nx if one else (ny, nx))
    limit = 4096 if one else 256
    for start in range(0, out.size, limit):
        end = min(start + limit, out.size)
        if one:
            values = model(x[start:end])
        else:
            rows, cols = np.divmod(np.arange(start, end), nx)
            values = model(x[cols, :, None], y[rows, None, :])
        pixels = _native.gaussian_integrals(values.reshape(end - start, -1))
        if pixels is None:
            return None
        out.flat[start:end] = pixels
    return out


def _wrap(name, original, owner, hooks):
    signature = inspect.signature(original)

    @wraps(original)
    def call(*args, **kwargs):
        if (
            _OWNER.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and np.geterr() == _POLICY
            and _native.short_stack_fp_supported()
            and all(getattr(mod, k, None) is f for mod, k, f in _BINDINGS)
            and all(getattr(utils, k, None) is f for k, f in hooks.items())
        ):
            try:
                bound = signature.bind(*args, **kwargs)
            except TypeError:
                return original(*args, **kwargs)
            if "y_range" in bound.arguments and bound.arguments["y_range"] is None:
                return original(*args, **kwargs)
            result = _batch(**bound.arguments)
            route = "rust" if result is not None else "astropy"
            record_dispatch(
                "convolution." + name, route, "first panel" if result is not None else "reference"
            )
            if result is not None:
                return result
        return original(*args, **kwargs)

    return call


@contextmanager
def scope():
    if (
        not _SUPPORTED
        or not acceleration_enabled()
        or _OWNER.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or any(getattr(utils, k, None) is not f for k, f in _ORIGINAL.items())
    ):
        yield
        return
    owner, hooks = object(), {}
    token = _OWNER.set(owner)
    try:
        for name, original in _ORIGINAL.items():
            hooks[name] = _wrap(name, original, owner, hooks)
            setattr(utils, name, hooks[name])
        yield
    finally:
        _OWNER.reset(token)
        for name, wrapper in hooks.items():
            if getattr(utils, name, None) is wrapper:
                setattr(utils, name, _ORIGINAL[name])
