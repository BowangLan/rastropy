"""Guarded event and point-measure Bayesian Blocks for original and local imports."""

import importlib
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType

import astropy
import numpy as np
from astropy import stats

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_MODULE = importlib.import_module("astropy.stats.bayesian_blocks")
_EVENTS = _MODULE.Events
_MEASURES = _MODULE.PointMeasures
_FIT = _EVENTS.fit
_KERNEL = _native.bayesian_events
_POINT_KERNEL = _native.bayesian_measures
_VISITS = _native.bayesian_visits
_DOUBLE = np.dtype("f8")
_OWNER = ContextVar("rastropy_event_blocks", default=None)
_BASE = _MODULE.FitnessFunc
_ORIGINAL = tuple(
    (obj, name, getattr(obj, name))
    for obj, fields in (
        (_MODULE, "Events FitnessFunc bayesian_blocks np signature"),
        (stats, "Events FitnessFunc bayesian_blocks"),
        (_BASE, "fit validate_input _fitness_args __init__ p0_prior compute_ncp_prior"),
        (_EVENTS, "validate_input fitness __init__ _fitness_args p0_prior compute_ncp_prior"),
        (
            np,
            "array asarray unique bincount ones_like log divide multiply argmax cumsum concatenate",
        ),
    )
    for name in fields.split()
)
MAX_EVENTS = 2_000_000
_POINT_ORIGINALS = tuple(
    (obj, name, getattr(obj, name))
    for obj, fields in (
        (_MODULE, "PointMeasures"),
        (stats, "PointMeasures"),
        (_MEASURES, "validate_input fitness __init__ _fitness_args p0_prior compute_ncp_prior"),
        (np, "zeros_like zeros require isfinite abs may_share_memory"),
    )
    for name in fields.split()
)
_DEFAULT_ERRORS = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}


def _ready():
    owner = _OWNER.get()
    return (
        acceleration_enabled()
        and astropy.__version__ == "7.2.4"
        and np.__version__ in ("2.4.6", "2.5.5")
        and np.geterr() == _DEFAULT_ERRORS
        and type(_KERNEL) is BuiltinFunctionType
        and getattr(_native, "bayesian_events", None) is _KERNEL
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "bayesian_events"
        and all(getattr(obj, name, None) is value for obj, name, value in _ORIGINAL)
        and (_EVENTS.fit is _FIT or (owner is not None and owner.get("fit") is _EVENTS.fit))
        and _native.short_stack_fp_supported()
    )


def _prior_ok(model):
    value = model.ncp_prior
    if value is None:
        value = model.gamma if model.gamma is not None else model.p0
    if not (
        (type(value) is int and abs(value) <= 2**53)
        or type(value) in (float, np.float32, np.float64)
    ):
        return False
    if model.ncp_prior is not None:
        return np.isfinite(value) and 0 < value <= 1000
    # Tiny priors could underflow in Astropy's p0 computation. Let it
    # evaluate those once with the caller's original warning context.
    return np.isfinite(value) and 1e-25 <= value <= 1


def _admit(model, t, x, sigma):
    if not (
        type(model) is _EVENTS
        and vars(model).keys() == {"p0", "gamma", "ncp_prior"}
        and type(t) is np.ndarray
        and t.ndim == 1
        and t.dtype.kind in "fiu"
        and 32 <= t.size <= MAX_EVENTS
        and sigma is None
        and _ready()
        and _prior_ok(model)
        and np.isfinite(t).all()
        and np.max(np.abs(t)).item() <= 1e100
    ):
        return False
    return x is None or (
        type(x) is np.ndarray
        and x.shape == t.shape
        and x.dtype.kind in "fiu"
        and x.flags.writeable
        and np.isfinite(x).all()
        and np.all(x >= 0)
        and x.max().item() <= 2**48
        and np.all(x == np.floor(x))
        and np.sum(x, dtype=np.float64) <= 2**48
    )


def _fit(model, t, x, sigma):
    # validate_input performs the reference's in-place addition to x. Only
    # sorted private arrays reach either the kernel or a numeric fallback.
    t, x, sigma = model.validate_input(t, x, sigma)
    if t.size >= 32:
        prior = model.ncp_prior if model.ncp_prior is not None else model.compute_ncp_prior(t.size)
        if np.isfinite(prior) and 0 < prior <= 1000:
            edges = np.concatenate([t[:1], 0.5 * (t[1:] + t[:-1]), t[-1:]])
            lengths = t[-1] - edges
            if np.max(lengths) <= 1e100:
                indices = _KERNEL(
                    np.require(lengths, dtype=np.float64, requirements=("C", "A")),
                    np.require(x, dtype=np.float64, requirements=("C", "A")),
                    float(prior),
                )
                if indices is not None:
                    record_dispatch("stats.bayesian_blocks", "rust")
                    return edges[indices]
    record_dispatch(
        "stats.bayesian_blocks", "astropy", "ambiguous partition or native numeric guard"
    )
    return _FIT(model, t, x, sigma)


def _point_ready():
    owner = _OWNER.get()
    return (
        _ready()
        and type(_POINT_KERNEL) is BuiltinFunctionType
        and getattr(_native, "bayesian_measures", None) is _POINT_KERNEL
        and _POINT_KERNEL.__self__ is _native
        and _POINT_KERNEL.__name__ == "bayesian_measures"
        and type(_VISITS) is BuiltinFunctionType
        and getattr(_native, "bayesian_visits", None) is _VISITS
        and _VISITS.__self__ is _native
        and _VISITS.__name__ == "bayesian_visits"
        and all(getattr(obj, name, None) is v for obj, name, v in _POINT_ORIGINALS)
        and (_MEASURES.fit is _FIT or (owner is not None and owner.get("point") is _MEASURES.fit))
    )


def _numeric(value):
    return type(value) is np.ndarray and value.dtype.kind in "fiu" and value.itemsize <= 8


def _point_admit(t, x, sigma):
    if not (
        np.isfinite(t).all()
        and np.max(np.abs(t.astype(float, copy=False))) <= 1e100
        and np.isfinite(x).all()
        and np.max(np.abs(x.astype(float, copy=False))) <= 1e12
    ):
        return False
    if sigma is None:
        return True
    if type(sigma) in (float, int, np.float32, np.float64):
        return 1e-12 <= sigma <= 1e12
    if not (
        _numeric(sigma)
        and sigma.shape in ((), (1,), t.shape)
        and not np.may_share_memory(x, sigma)
    ):
        return False
    errors = sigma.astype(float, copy=False)
    return np.all(errors >= 1e-12) and np.all(errors <= 1e12)


def _point_fit(model, t, x, sigma):
    if not (
        type(model) is _MEASURES
        and vars(model).keys() == {"p0", "gamma", "ncp_prior"}
        and _numeric(t)
        and t.ndim == 1
        and 2 <= t.size <= MAX_EVENTS
        and _numeric(x)
        and x.shape == t.shape
        and x.flags.writeable
        and abs(x.strides[0]) >= x.itemsize
        and _prior_ok(model)
    ):
        return None
    if (
        t.size <= 256
        and t.dtype is x.dtype is _DOUBLE
        and type(sigma) is np.ndarray
        and sigma.dtype is _DOUBLE
        and sigma.shape == t.shape
    ):
        # Sorted visits have an identity permutation. The kernel checks
        # shape, ranges, disjoint storage and order before writing to x.
        prior = model.ncp_prior
        if prior is None:
            prior = model.compute_ncp_prior(t.size)
        result = _VISITS(t, x, sigma, float(prior))
        if result is not None:
            record_dispatch("stats.bayesian_blocks", "rust", "measures")
            return result
    if not _point_admit(t, x, sigma):
        return None
    # Preserve x += 0, duplicate-time failures and the reference's ordering
    # of sigma (even when validate_input sorts x).
    t, x, sigma = model.validate_input(t, x, sigma)
    a = np.ones_like(x) / sigma**2
    b = x / sigma**2
    edges = np.concatenate([t[:1], 0.5 * (t[1:] + t[:-1]), t[-1:]])
    prior = model.ncp_prior if model.ncp_prior is not None else model.compute_ncp_prior(t.size)
    indices = _POINT_KERNEL(
        np.require(a, requirements=("C", "A")),
        np.require(b, requirements=("C", "A")),
        float(prior),
    )
    record_dispatch("stats.bayesian_blocks", "rust", "measures")
    return edges[indices]


def bayesian_blocks(t, x=None, sigma=None, fitness="events", **kwargs):
    """Fit change points with Astropy, pruning eligible searches in Rust."""
    if (
        type(fitness) is str
        and fitness in ("events", "measures")
        and all(type(key) is str and key in ("p0", "gamma", "ncp_prior") for key in kwargs)
    ):
        if fitness == "events" and _ready():
            model = _EVENTS(**kwargs)
            if _admit(model, t, x, sigma):
                return _fit(model, t, x, sigma)
        elif fitness == "measures" and _point_ready():
            result = _point_fit(_MEASURES(**kwargs), t, x, sigma)
            if result is not None:
                return result
    record_dispatch("stats.bayesian_blocks", "astropy", "unsupported events domain or fitness")
    return stats.bayesian_blocks(t, x=x, sigma=sigma, fitness=fitness, **kwargs)


@contextmanager
def scope():
    """Use the original model classes in a synchronous main-thread context."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("Bayesian Blocks acceleration requires the main thread")
    if _OWNER.get() is not None or not _ready() or "fit" in vars(_EVENTS):
        yield
        return
    owner = {}

    @wraps(_FIT)
    def fit(self, t, x=None, sigma=None):
        if (
            threading.current_thread() is threading.main_thread()
            and _OWNER.get() is owner
            and owner
            and _EVENTS.fit is fit
            and _admit(self, t, x, sigma)
        ):
            return _fit(self, t, x, sigma)
        return _FIT(self, t, x, sigma)

    @wraps(_FIT)
    def point(self, t, x=None, sigma=None):
        if (
            threading.current_thread() is threading.main_thread()
            and _OWNER.get() is owner
            and owner
            and _MEASURES.fit is point
            and _point_ready()
        ):
            result = _point_fit(self, t, x, sigma)
            if result is not None:
                return result
        return _FIT(self, t, x, sigma)

    install_point = "fit" not in vars(_MEASURES) and _point_ready()
    owner["fit"] = fit
    owner["point"] = point
    token = _OWNER.set(owner)
    try:
        _EVENTS.fit = fit
        if install_point:
            _MEASURES.fit = point
        yield
    finally:
        if vars(_MEASURES).get("fit") is point:
            del _MEASURES.fit
        if vars(_EVENTS).get("fit") is fit:
            del _EVENTS.fit
        owner.clear()
        _OWNER.reset(token)
