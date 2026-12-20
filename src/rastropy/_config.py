"""Explicit backend control and opt-in, context-local dispatch auditing."""

import os
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar

_backend = ContextVar("rastropy_backend", default="auto")
_dispatch = ContextVar("rastropy_dispatch", default=None)
_details = ContextVar("rastropy_dispatch_details", default=False)


def acceleration_enabled():
    """Whether guarded native paths may run in this execution context."""
    return _backend.get() != "astropy" and os.environ.get(
        "RASTROPY_DISABLE_ACCELERATION", ""
    ).lower() not in {"1", "true", "yes"}


@contextmanager
def use_backend(backend):
    """Temporarily select ``auto`` (guarded Rust) or ``astropy`` (reference).

    This is context-local, restores on exceptions, and never modifies Astropy.
    ``auto`` still falls back outside the supported native domain.
    """
    if backend not in {"auto", "astropy"}:
        raise ValueError("backend must be 'auto' or 'astropy'")
    token = _backend.set(backend)
    try:
        yield
    finally:
        _backend.reset(token)


def record_dispatch(operation, backend, reason=""):
    """Record only when a caller explicitly requests dispatch auditing."""
    counts = _dispatch.get()
    if counts is not None:
        counts[(operation, backend, reason)] += 1


def detailed_dispatch():
    """Whether a caller explicitly requested extended fallback diagnostics."""
    return _details.get()


@contextmanager
def capture_dispatch(*, details=False):
    """Yield a Counter keyed by (operation, backend, reason).

    With `details=True`, include reasons for time-series fallbacks and
    separate inactive scopes from calls. Place the capture outside a scope
    to see its admission decision. No argument values are retained.
    """
    if type(details) is not bool:
        raise TypeError("details must be a bool")
    counts = Counter()
    token = _dispatch.set(counts)
    detail_token = _details.set(details)
    try:
        yield counts
    finally:
        _details.reset(detail_token)
        _dispatch.reset(token)
