"""Explicit backend control and opt-in, context-local dispatch auditing."""

import os
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar

_backend = ContextVar("rastropy_backend", default="auto")
_dispatch = ContextVar("rastropy_dispatch", default=None)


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


@contextmanager
def capture_dispatch():
    """Yield a Counter keyed by (operation, backend, reason)."""
    counts = Counter()
    token = _dispatch.set(counts)
    try:
        yield counts
    finally:
        _dispatch.reset(token)
