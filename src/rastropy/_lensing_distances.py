"""Scalar queries on flat lenstronomy grids. SciPy still owns the interpolator."""

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import FunctionType

import astropy
import numpy as np
import scipy
from astropy import units as u
from lenstronomy.Cosmo import cosmo_interp as module
from scipy.interpolate import interp1d

from . import _native
from ._config import acceleration_enabled, record_dispatch
from ._flat_distance import _digest

_OWNER = module.CosmoInterp
_NAMES = ("angular_diameter_distance", "angular_diameter_distance_z1z2")
_METHODS = (
    "comoving_transverse_distance",
    "_comoving_transverse_distance_z1z2",
    "_comoving_distance_z1z2",
    "_comoving_distance_interp",
)
_ORIGINALS = {k: getattr(_OWNER, k) for k in (*_NAMES, *_METHODS)}
_SCIPY = ("__call__", "_prepare_x", "_evaluate", "_finish_y", "_check_bounds", "_call_linear_np")
_CHECKS = tuple(
    (obj, k, getattr(obj, k))
    for obj, names in (
        (interp1d, _SCIPY),
        (module, ("isiterable", "units", "np")),
        (np, ("interp", "asarray", "asanyarray", "all", "fabs")),
        (u, ("Mpc", "Quantity")),
        (u.Quantity, ("__truediv__", "__array_ufunc__")),
    )
    for k in names
)
_KERNEL = getattr(_native, "lensing_distance", None)
_MPC = u.Mpc
_LINEAR = interp1d._call_linear_np
_ARRAY = np.dtype("f8")
_ERRORS = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_ACTIVE = ContextVar("lensing_distances", default=False)


def _expected(name):
    active = _ACTIVE.get()
    if active and name in active:
        return active[name]
    return _ORIGINALS[name]


def _standard():
    return (
        _KERNEL is not None
        and astropy.__version__ == "7.2.4"
        and (np.__version__, scipy.__version__) in {("2.4.6", "1.17.1"), ("2.5.5", "1.18.1")}
        and _digest(module) == "28d43aeabad50dea00b258bafa6716e40b5638b611df1cbba05792653a7bd113"
        and all(
            type(f) is FunctionType
            and f.__globals__ is vars(module)
            and f.__code__.co_qualname == "CosmoInterp." + k
            and vars(_OWNER).get(k) is _expected(k)
            for k, f in _ORIGINALS.items()
        )
    )


def _arguments(pair, args, kwargs):
    if any(type(k) is not str for k in kwargs):
        return None
    if pair:
        if len(args) == 3 and not kwargs:
            return args[1], args[2]
        if len(args) == 2 and kwargs.keys() == {"z2"}:
            return args[1], kwargs["z2"]
        if len(args) == 1 and kwargs.keys() == {"z1", "z2"}:
            return kwargs["z1"], kwargs["z2"]
    else:
        if len(args) == 2 and not kwargs:
            return 0, args[1]
        if len(args) == 1 and kwargs.keys() == {"z"}:
            return 0, kwargs["z"]
    return None


def _fast(pair, args, kwargs):
    if not args or type(args[0]) is not _OWNER:
        return None
    points = _arguments(pair, args, kwargs)
    if points is None:
        return None
    for z in points:
        if type(z) is int:
            if not 0 <= z <= 12:
                return None
        elif type(z) is not float and type(z) is not np.float64:
            return None
    grid = _grid(args[0])
    if grid is None:
        return None
    raw = _KERNEL(*grid, *points)
    if raw is None:
        return None
    result = np.asarray(raw).view(u.Quantity)
    result._unit = _MPC
    return result


def _grid(cosmo):
    """Inspect the live grid without invoking either angular distance method."""
    state = vars(cosmo)
    ok = state.get("Ok0")
    f = state.get("_comoving_distance_interpolation_func")
    if (
        type(ok) not in (int, float, np.float64)
        or ok != 0
        or type(f) is not interp1d
        or f._y_extra_shape != ()
        or f._y_axis != 0
        or any(k in state or getattr(_OWNER, k, None) is not _ORIGINALS[k] for k in _METHODS)
        or any(getattr(o, k, None) is not v for o, k, v in _CHECKS)
        or getattr(_native, "lensing_distance", None) is not _KERNEL
        or np.geterr() != _ERRORS
        or np.geterrcall() is not None
        or np.getbufsize() != 8192
    ):
        return None

    fields = vars(f)
    if (
        fields.get("_call") is not _LINEAR
        or fields.get("bounds_error") is not True
        or fields.get("_extrapolate") is not False
        or any(k in fields for k in _SCIPY)
    ):
        return None
    x, y = fields.get("x"), fields.get("y")
    for a in (x, y):
        if (
            type(a) is not np.ndarray
            or a.dtype is not _ARRAY
            or a.ndim != 1
            or not a.flags.aligned
            or not a.flags.c_contiguous
        ):
            return None
    return x, y


def _wrapper(name, token):
    original = _ORIGINALS[name]
    pair = name == _NAMES[1]
    op = "lenstronomy.CosmoInterp." + name

    @wraps(original)
    def query(*args, **kwargs):
        if (
            _ACTIVE.get() is token
            and threading.current_thread() is threading.main_thread()
            and vars(_OWNER).get(name) is query
            and acceleration_enabled()
        ):
            result = _fast(pair, args, kwargs)
            if result is not None:
                record_dispatch(op, "rust")
                return result
            record_dispatch(op, "astropy", "reference")
        return original(*args, **kwargs)

    return query


@contextmanager
def scope():
    if (
        _ACTIVE.get()
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or not _standard()
    ):
        yield
        return
    wrappers = {}
    wrappers.update({k: _wrapper(k, wrappers) for k in _NAMES})
    previous = _ACTIVE.set(wrappers)
    try:
        for k, fn in wrappers.items():
            setattr(_OWNER, k, fn)
        yield
    finally:
        _ACTIVE.reset(previous)
        for k, fn in wrappers.items():
            if vars(_OWNER).get(k) is fn:
                setattr(_OWNER, k, _ORIGINALS[k])
