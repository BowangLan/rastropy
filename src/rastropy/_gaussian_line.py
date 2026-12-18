"""Preserve Astropy's Gaussian1D call and fitter parameter conventions."""

import inspect
from functools import wraps

import numpy as np
from astropy.modeling.models import Gaussian1D

from . import _native
from ._config import record_dispatch
from ._table_scope import _canonical

_EXP = np.exp
_PREPARE = _native.gaussian_line
_DERIVATIVES = _native.gaussian_line_derivatives
_DOUBLE = np.dtype("f8")
_MMAP_WRAP = np.memmap.__array_wrap__


def _descriptors():
    sources = {}
    result = []
    for name in ("evaluate", "fit_deriv"):
        slot = vars(Gaussian1D).get(name)
        if type(slot) is not staticmethod:
            return ()
        fn = slot.__func__
        if (
            not inspect.isfunction(fn)
            or fn.__qualname__ != f"Gaussian1D.{name}"
            or fn.__module__ != "astropy.modeling.functional_models"
            or fn.__globals__.get("np") is not np
        ):
            return ()
        try:
            _canonical(fn, sources)
        except (AttributeError, OSError, RuntimeError):
            return ()
        result.append((name, slot, fn.__code__))
    return tuple(result)


_ORIGINAL = _descriptors()


def _scalar(v):
    if type(v) is np.ndarray:
        if (
            v.shape != (1,)
            or v.dtype != _DOUBLE
            or v.dtype.metadata is not None
            or not v.flags.aligned
        ):
            return None
        return v.item()
    if type(v) in (float, int, np.float64):
        return v
    return None


def _line(args, derivative):
    x, amplitude, mean, stddev = args
    if (
        not (
            type(x) is np.ndarray
            or (type(x) is np.memmap and np.memmap.__array_wrap__ is _MMAP_WRAP)
        )
        or x.ndim != 1
        or x.dtype != _DOUBLE
        or x.dtype.metadata is not None
        or not 4096 <= x.size <= 16_777_216
        or not x.flags.c_contiguous
        or not x.flags.aligned
        or np.exp is not _EXP
        or _native.gaussian_line is not _PREPARE
        or _native.gaussian_line_derivatives is not _DERIVATIVES
    ):
        return None
    amp, center, width = _scalar(amplitude), _scalar(mean), _scalar(stddev)
    if (
        amp is None
        or center is None
        or width is None
        or not -1e12 <= amp <= 1e12
        or not -1e12 <= center <= 1e12
        or not 1e-9 <= width <= 1e9
        or (type(width) is int and width > 100_000)
    ):
        return None
    # Preserve Python scalar, NumPy scalar and one-element array powers.
    square = stddev**2
    coefficient = -0.5 / square if derivative else square
    result = _PREPARE(x, center, width, _scalar(coefficient), derivative)
    if result is None:
        return None
    profile, lo, hi = result
    region = profile[lo:hi]
    _EXP(region, out=region)
    if derivative:
        params = [amp, center, _scalar(square), _scalar(stddev**3)]
        return [profile, *_DERIVATIVES(x, profile, (lo, hi), params)]
    # A negative amplitude also changes the sign of every underflowed zero.
    if np.signbit(amp):
        profile *= amp
    elif amp != 1:
        region *= amp
    return profile


def _binding(scope, name, slot, code):
    original = slot.__func__
    derivative = name == "fit_deriv"
    label = "modeling.Gaussian1D." + name

    @wraps(original)
    def evaluate(*args, **kwargs):
        if (
            len(args) == 4
            and not kwargs
            and scope._active()
            and vars(Gaussian1D).get(name) is binding
            and original.__code__ is code
            and original.__globals__.get("np") is np
        ):
            result = _line(args, derivative)
            if result is not None:
                if derivative:
                    scope.derivatives += 1
                else:
                    scope.lines += 1
                record_dispatch(label, "rust", "spectral line")
                return result
        scope.fallbacks += 1
        record_dispatch(label, "astropy", "reference line")
        return original(*args, **kwargs)

    binding = staticmethod(evaluate)
    return Gaussian1D, name, slot, binding


def bindings(scope):
    if all(vars(Gaussian1D).get(k) is slot for k, slot, _ in _ORIGINAL):
        return [_binding(scope, *entry) for entry in _ORIGINAL]
    return []
