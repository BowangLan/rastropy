"""Scoped reuse of SciPy's triangular solve in lenstronomy lens likelihoods."""

import math
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import FunctionType

import numpy as np
import scipy
from lenstronomy.Cosmo import kde_likelihood as lens
from scipy import linalg, stats
from scipy.stats import _kde, _stats

from . import _native
from ._config import acceleration_enabled, record_dispatch
from ._flat_distance import _digest

_CLASS = lens.KDELikelihood
_METHOD = "log_likelihood" if "log_likelihood" in vars(_CLASS) else "logLikelihood"
_ORIGINAL = vars(_CLASS).get(_METHOD)
_METHOD_SOURCES = {
    "logLikelihood": "999cf9daa15407ffddbdf59b5cd6ad2e4cbc21f682dd1727d5171ded1264faf7",
    "log_likelihood": "02fa6871681de8b8c6173f32b29e11cd4020c019caa1fbc71d53762450959311",
}
_PROFILES = {
    ("2.4.6", "1.17.1"): (
        "21dcd7ffb525704a00617d237e0b2e6290983f3fc1571ae4e918b8877aba731b",
        "1ab5ade77822e6cb305126cd78848b4765b0dab771de978df9cb61cb9c6bd9d4",
    ),
    ("2.5.5", "1.18.1"): (
        "5a5f48d494cc8f9e19ac86c99ef92037d19ca7aa70b03508f59120cde769d911",
        "6ccbb930f99601864c93f92622fc9bd5ec65b86f4387a284875f191350d17f29",
    ),
}
_KDE = stats.gaussian_kde
_SOLVE = linalg.solve_triangular
_DENSITY = getattr(_native, "lensing_kde", None)
_MATCH = getattr(_native, "lensing_samples_match", None)
_MAX_ROWS = 1 << 22
_OPERATION = "lenstronomy.KDELikelihood." + _METHOD
_SCOPE = ContextVar("lensing_kde", default=None)
_TYPE = np.dtype("f8")
# The LAPACK factor produced by gaussian_kde switched from F to C order.
# Keep the runtime's original solve path and decline other layouts.
_FACTOR_STRIDES = (16, 8) if scipy.__version__ == "1.18.1" else (8, 16)
_ERRORS = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_CHECKS = tuple(
    (obj, name, getattr(obj, name, None))
    for obj, names in (
        (lens, ("np", "KDELikelihood")),
        (_KDE, ("__call__", "weights", "__getattribute__")),
        (_CLASS, ("__getattribute__",)),
        (
            _kde,
            ("gaussian_kernel_estimate", "_get_output_dtype", "asarray", "atleast_2d", "reshape"),
        ),
        (_stats, ("solve_triangular", "gaussian_kernel_estimate")),
        (linalg, ("solve_triangular",)),
        (np, ("array", "log", "isfinite", "abs", "asarray")),
    )
    for name in names
)
_FUNCTIONS = tuple(
    (f, getattr(f, "__code__", None))
    for f in (_ORIGINAL, _KDE.__call__, _KDE.weights.fget, _SOLVE, _kde._get_output_dtype)
)


def _standard():
    profile = _PROFILES.get((np.__version__, scipy.__version__))
    return (
        _DENSITY is not None
        and _MATCH is not None
        and type(_ORIGINAL) is FunctionType
        and profile is not None
        and _digest(lens) == _METHOD_SOURCES[_METHOD]
        and (_digest(_kde), _digest(_stats)) == profile
        and _ORIGINAL.__globals__ is vars(lens)
        and _ORIGINAL.__code__.co_qualname == "KDELikelihood." + _METHOD
        and _KDE.__call__ is _KDE.evaluate
        and _KDE.__call__.__globals__ is vars(_kde)
        and _stats.solve_triangular is _SOLVE
        and _kde.gaussian_kernel_estimate is _stats.gaussian_kernel_estimate
    )


def _array(a, shape, strides):
    return (
        type(a) is np.ndarray
        and a.dtype is _TYPE
        and a.shape == shape
        and a.strides == strides
        and a.flags.aligned
        and a.flags.writeable
    )


def _try(cache, lens_obj, x, y):
    if (
        type(lens_obj) is not _CLASS
        or (type(x) is not float and type(x) is not np.float64)
        or (type(y) is not float and type(y) is not np.float64)
        or not abs(float(x)) <= 1e12
        or not abs(float(y)) <= 1e12
        or not _native.short_stack_fp_supported()
        or getattr(_native, "lensing_kde", None) is not _DENSITY
        or getattr(_native, "lensing_samples_match", None) is not _MATCH
        or np.geterr() != _ERRORS
        or np.geterrcall() is not None
        or np.getbufsize() != 8192
        or any(getattr(o, k, None) is not v for o, k, v in _CHECKS)
        or any(getattr(f, "__code__", None) is not code for f, code in _FUNCTIONS)
    ):
        return None
    owner = vars(lens_obj)
    mode = owner.get("_kde_type")
    pdf = owner.get("_PDF_kernel")
    if type(mode) is not str or mode != "scipy_gaussian" or type(pdf) is not _KDE:
        return None
    state = vars(pdf)
    n, d = state.get("n"), state.get("d")
    samples, factor, weights = state.get("dataset"), state.get("cho_cov"), state.get("_weights")
    if (
        type(n) is not int
        or type(d) is not int
        or d != 2
        or not 128 <= n <= _MAX_ROWS
        or not _array(samples, (2, n), (8 * n, 8))
        or not _array(factor, (2, 2), _FACTOR_STRIDES)
        or not _array(state.get("covariance"), (2, 2), (16, 8))
        or not _array(weights, (n,), (8,))
    ):
        return None

    # Object identity only selects a slot. Check all bytes of both inputs
    # before reusing a solution, including after alias edits and ID reuse.
    key = factor.tobytes()
    slot = id(pdf)
    entry = cache.get(slot)
    hit = entry is not None and entry[0] == key and _MATCH(samples.view("u1"), entry[2])
    if hit:
        whitened = entry[1]
    else:
        if (
            not 1e-12 <= float(factor[0, 0]) <= 1e12
            or not 1e-12 <= float(factor[1, 1]) <= 1e12
            or not abs(float(factor[1, 0])) <= 1e12
            or float(factor[0, 1]) != 0.0
            or not np.isfinite(samples).all()
            or np.abs(samples).max() > 1e12
        ):
            return None
        whitened = _SOLVE(factor, samples, lower=True).T
        if not _array(whitened, (n, 2), (16, 8)):
            return None

    # Use the same (2, 1) LAPACK right hand side, even on a cache hit.
    query = _SOLVE(factor, np.array([[x], [y]]), lower=True)
    value = _DENSITY(whitened, weights, query[0, 0], query[1, 0], factor[0, 0], factor[1, 1])
    if value is None or not math.isfinite(value):
        return None
    result = np.log(np.array([value]))
    if not hit:
        cache.pop(slot, None)
        while len(cache) >= 4 or n + sum(v[1].shape[0] for v in cache.values()) > _MAX_ROWS:
            del cache[next(iter(cache))]
        cache[slot] = (key, whitened, samples.tobytes())
    record_dispatch(_OPERATION, "rust", "reuse" if hit else "prepare")
    return result


@contextmanager
def scope():
    if (
        _SCOPE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or vars(_CLASS).get(_METHOD) is not _ORIGINAL
        or not _standard()
    ):
        yield
        return
    cache = {}
    owner = object()

    @wraps(_ORIGINAL)
    def evaluate(*args, **kwargs):
        if (
            _SCOPE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and vars(_CLASS).get(_METHOD) is evaluate
            and acceleration_enabled()
        ):
            if len(args) == 3 and not kwargs:
                result = _try(cache, *args)
                if result is not None:
                    return result
            record_dispatch(_OPERATION, "lenstronomy", "reference")
        return _ORIGINAL(*args, **kwargs)

    token = _SCOPE.set(owner)
    try:
        setattr(_CLASS, _METHOD, evaluate)
        yield
    finally:
        _SCOPE.reset(token)
        cache.clear()
        if vars(_CLASS).get(_METHOD) is evaluate:
            setattr(_CLASS, _METHOD, _ORIGINAL)
