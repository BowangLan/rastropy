"""Guarded event-mode Bayesian Blocks for original and local Astropy imports."""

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
_FIT = _EVENTS.fit
_KERNEL = _native.bayesian_events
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


def bayesian_blocks(t, x=None, sigma=None, fitness="events", **kwargs):
    """Fit change points with Astropy, pruning eligible event searches in Rust."""
    if (
        type(fitness) is str
        and fitness == "events"
        and all(type(key) is str and key in ("p0", "gamma", "ncp_prior") for key in kwargs)
        and _ready()
    ):
        model = _EVENTS(**kwargs)
        if _admit(model, t, x, sigma):
            return _fit(model, t, x, sigma)
    record_dispatch("stats.bayesian_blocks", "astropy", "unsupported events domain or fitness")
    return stats.bayesian_blocks(t, x=x, sigma=sigma, fitness=fitness, **kwargs)


@contextmanager
def scope():
    """Use the original Events class in a synchronous main-thread context."""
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

    owner["fit"] = fit
    token = _OWNER.set(owner)
    try:
        _EVENTS.fit = fit
        yield
    finally:
        if vars(_EVENTS).get("fit") is fit:
            del _EVENTS.fit
        owner.clear()
        _OWNER.reset(token)
