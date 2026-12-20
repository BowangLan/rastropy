"""Guarded event and point-measure Bayesian Blocks for original and local imports."""

import importlib
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType

import numpy as np
from astropy import stats

from rastropy import _native
from rastropy._config import detailed_dispatch, record_dispatch
from rastropy._timeseries_checks import runtime_issue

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


_HANDOFF = ContextVar("rastropy_block_handoff", default=None)
_OP = "stats.bayesian_blocks"


def _runtime_issue():
    issue = runtime_issue()
    if issue:
        return issue
    if np.geterr() != _DEFAULT_ERRORS:
        return "requires the default NumPy floating-point error settings"
    if not (
        type(_KERNEL) is BuiltinFunctionType
        and getattr(_native, "bayesian_events", None) is _KERNEL
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "bayesian_events"
    ):
        return "event kernel unavailable or replaced"
    owner = _OWNER.get()
    if not (
        all(getattr(obj, name, None) is v for obj, name, v in _ORIGINAL)
        and (_EVENTS.fit is _FIT or (owner is not None and owner.get("fit") is _EVENTS.fit))
    ):
        return "Astropy or NumPy bindings changed"
    if not _native.short_stack_fp_supported():
        return "requires a compatible Linux x86-64 floating-point environment"
    return None


def _point_runtime_issue():
    issue = _runtime_issue()
    if issue:
        return issue
    owner = _OWNER.get()
    if not (
        type(_POINT_KERNEL) is BuiltinFunctionType
        and getattr(_native, "bayesian_measures", None) is _POINT_KERNEL
        and _POINT_KERNEL.__self__ is _native
        and _POINT_KERNEL.__name__ == "bayesian_measures"
        and type(_VISITS) is BuiltinFunctionType
        and getattr(_native, "bayesian_visits", None) is _VISITS
        and _VISITS.__self__ is _native
        and _VISITS.__name__ == "bayesian_visits"
    ):
        return "measurement kernel unavailable or replaced"
    if not (
        all(getattr(obj, name, None) is v for obj, name, v in _POINT_ORIGINALS)
        and (_MEASURES.fit is _FIT or (owner is not None and owner.get("point") is _MEASURES.fit))
    ):
        return "measurement model or NumPy bindings changed"
    return None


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


def _event_issue(model, t, x, sigma):
    if type(model) is not _EVENTS or vars(model).keys() != {"p0", "gamma", "ncp_prior"}:
        return "custom event model or state"
    if type(t) is not np.ndarray or t.ndim != 1 or t.dtype.kind not in "fiu":
        return "event times must be a plain one-dimensional real NumPy array"
    if not 32 <= t.size <= MAX_EVENTS:
        return "event fitness requires 32 to 2,000,000 samples"
    if sigma is not None:
        return "event fitness requires sigma=None"
    issue = _runtime_issue()
    if issue:
        return issue
    if not _prior_ok(model):
        return "prior outside the supported range or scalar types"
    if not (np.isfinite(t).all() and np.max(np.abs(t)).item() <= 1e100):
        return "event times must be finite with absolute value at most 1e100"
    if x is None:
        return None
    if not (
        type(x) is np.ndarray and x.shape == t.shape and x.dtype.kind in "fiu" and x.flags.writeable
    ):
        return "event counts require a writable real array matching the times"
    if not (
        np.isfinite(x).all()
        and np.all(x >= 0)
        and x.max().item() <= 2**48
        and np.all(x == np.floor(x))
        and np.sum(x, dtype=np.float64) <= 2**48
    ):
        return "event counts need nonnegative integers totaling at most 2**48"
    return None


def _admit(model, t, x, sigma):
    return _event_issue(model, t, x, sigma) is None


def _validate(model, t, x, sigma):
    try:
        return model.validate_input(t, x, sigma)
    except Exception:
        if detailed_dispatch():
            record_dispatch(_OP, "astropy", "Astropy input validation raised")
        raise


def _fit(model, t, x, sigma):
    # validate_input performs the reference's in-place addition to x. Only
    # sorted private arrays reach either the kernel or a numeric fallback.
    t, x, sigma = _validate(model, t, x, sigma)
    reason = "fewer than 32 distinct event times"
    if t.size >= 32:
        prior = model.ncp_prior if model.ncp_prior is not None else model.compute_ncp_prior(t.size)
        reason = "computed event prior must be positive and at most 1000"
        if np.isfinite(prior) and 0 < prior <= 1000:
            edges = np.concatenate([t[:1], 0.5 * (t[1:] + t[:-1]), t[-1:]])
            lengths = t[-1] - edges
            reason = "event time span exceeds 1e100"
            if np.max(lengths) <= 1e100:
                indices = _KERNEL(
                    np.require(lengths, dtype=np.float64, requirements=("C", "A")),
                    np.require(x, dtype=np.float64, requirements=("C", "A")),
                    float(prior),
                )
                if indices is not None:
                    record_dispatch(_OP, "rust")
                    return edges[indices]
                reason = "event partition ambiguous or outside numeric limits"
    if not detailed_dispatch():
        reason = "ambiguous partition or native numeric guard"
    record_dispatch(_OP, "astropy", reason)
    return _FIT(model, t, x, sigma)


def _numeric(value):
    return type(value) is np.ndarray and value.dtype.kind in "fiu" and value.itemsize <= 8


def _point_issue(t, x, sigma):
    if not (np.isfinite(t).all() and np.max(np.abs(t.astype(float, copy=False))) <= 1e100):
        return "times must be finite with absolute value at most 1e100"
    if not (np.isfinite(x).all() and np.max(np.abs(x.astype(float, copy=False))) <= 1e12):
        return "measurements must be finite with absolute value at most 1e12"
    if sigma is None:
        return None
    if type(sigma) in (float, int, np.float32, np.float64):
        ok = 1e-12 <= sigma <= 1e12
    else:
        if not _numeric(sigma) or sigma.shape not in ((), (1,), t.shape):
            return "sigma must be a real scalar, a one-element array or match the times"
        if np.may_share_memory(x, sigma):
            return "measurement and uncertainty arrays may share memory"
        errors = sigma.astype(float, copy=False)
        ok = np.all(errors >= 1e-12) and np.all(errors <= 1e12)
    return None if ok else "sigma must be finite and between 1e-12 and 1e12"


def _point_or_issue(model, t, x, sigma):
    if type(model) is not _MEASURES or vars(model).keys() != {"p0", "gamma", "ncp_prior"}:
        return "custom measurement model or state"
    if not _numeric(t) or t.ndim != 1:
        return "times must be a plain one-dimensional real NumPy array"
    if not 2 <= t.size <= MAX_EVENTS:
        return "measurement fitness requires 2 to 2,000,000 samples"
    if not _numeric(x) or x.shape != t.shape:
        return "measurements must be a plain real NumPy array matching the times"
    if not x.flags.writeable or abs(x.strides[0]) < x.itemsize:
        return "measurement storage must be writable with nonoverlapping elements"
    if not _prior_ok(model):
        return "prior outside the supported range or scalar types"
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
            record_dispatch(_OP, "rust", "measures")
            return result
    issue = _point_issue(t, x, sigma)
    if issue:
        return issue
    # Preserve x += 0, duplicate-time failures and the reference's ordering
    # of sigma (even when validate_input sorts x).
    t, x, sigma = _validate(model, t, x, sigma)
    a = np.ones_like(x) / sigma**2
    b = x / sigma**2
    edges = np.concatenate([t[:1], 0.5 * (t[1:] + t[:-1]), t[-1:]])
    prior = model.ncp_prior if model.ncp_prior is not None else model.compute_ncp_prior(t.size)
    indices = _POINT_KERNEL(
        np.require(a, requirements=("C", "A")),
        np.require(b, requirements=("C", "A")),
        float(prior),
    )
    record_dispatch(_OP, "rust", "measures")
    return edges[indices]


def _point_fit(model, t, x, sigma):
    """Internal compatibility entry for existing solver qualification scripts."""
    result = _point_or_issue(model, t, x, sigma)
    return None if type(result) is str else result


def _fallback(t, x, sigma, fitness, kwargs, reason):
    if not detailed_dispatch():
        record_dispatch(_OP, "astropy", "unsupported events domain or fitness")
    elif _OWNER.get():
        # Astropy can route this very call back to our scoped model (for
        # instance, a PointMeasures object). Only the final route counts.
        ticket = [(id(t), id(x), id(sigma))]
        token = _HANDOFF.set(ticket)
        try:
            return stats.bayesian_blocks(t, x=x, sigma=sigma, fitness=fitness, **kwargs)
        finally:
            _HANDOFF.reset(token)
            if ticket:
                record_dispatch(_OP, "astropy", reason)
    else:
        record_dispatch(_OP, "astropy", reason)
    return stats.bayesian_blocks(t, x=x, sigma=sigma, fitness=fitness, **kwargs)


def _received(t, x, sigma):
    ticket = _HANDOFF.get()
    if ticket and ticket[0] == (id(t), id(x), id(sigma)):
        ticket.clear()


def bayesian_blocks(t, x=None, sigma=None, fitness="events", **kwargs):
    """Fit change points with Astropy, pruning eligible searches in Rust."""
    if type(fitness) is not str or fitness not in ("events", "measures"):
        reason = "direct acceleration requires fitness='events' or 'measures'"
    elif not all(type(key) is str and key in ("p0", "gamma", "ncp_prior") for key in kwargs):
        reason = "unrecognized fitness arguments"
    elif fitness == "events":
        reason = _runtime_issue()
        if reason is None:
            model = _EVENTS(**kwargs)
            reason = _event_issue(model, t, x, sigma)
            if reason is None:
                return _fit(model, t, x, sigma)
    else:
        reason = _point_runtime_issue()
        if reason is None:
            result = _point_or_issue(_MEASURES(**kwargs), t, x, sigma)
            if type(result) is not str:
                return result
            reason = result
    return _fallback(t, x, sigma, fitness, kwargs, reason)


@contextmanager
def scope():
    """Use the original model classes in a synchronous main-thread context."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("Bayesian Blocks acceleration requires the main thread")
    if _OWNER.get() is not None:
        yield
        return
    issue = _runtime_issue()
    if issue or "fit" in vars(_EVENTS):
        if detailed_dispatch():
            record_dispatch("accelerate_bayesian_blocks", "inactive", issue or "Events.fit changed")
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
        ):
            _received(t, x, sigma)
            reason = _event_issue(self, t, x, sigma)
            if reason is None:
                return _fit(self, t, x, sigma)
            if detailed_dispatch():
                record_dispatch(_OP, "astropy", reason)
        return _FIT(self, t, x, sigma)

    @wraps(_FIT)
    def point(self, t, x=None, sigma=None):
        if (
            threading.current_thread() is threading.main_thread()
            and _OWNER.get() is owner
            and owner
            and _MEASURES.fit is point
        ):
            _received(t, x, sigma)
            reason = _point_runtime_issue()
            if reason is None:
                result = _point_or_issue(self, t, x, sigma)
                if type(result) is not str:
                    return result
                reason = result
            if detailed_dispatch():
                record_dispatch(_OP, "astropy", reason)
        return _FIT(self, t, x, sigma)

    issue = "PointMeasures.fit changed" if "fit" in vars(_MEASURES) else _point_runtime_issue()
    install_point = issue is None
    if not install_point and detailed_dispatch():
        record_dispatch("accelerate_bayesian_blocks.measures", "inactive", issue)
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
