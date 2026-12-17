"""Compute the distance inputs of hierArc's original lens likelihood in one pass."""

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import FunctionType

import hierarc
import numpy as np
from hierarc.Likelihood import hierarchy_likelihood as hierarchy

from . import _lensing_distances as distances
from . import _native
from ._config import acceleration_enabled, record_dispatch

_CLASS = hierarchy.LensLikelihood
_METHOD = "lens_log_likelihood"
_LIKELIHOOD = vars(_CLASS)[_METHOD]
_HELPERS = ("angular_diameter_distances", "luminosity_distance_modulus", "_kwargs_init")
_ORIGINALS = {name: getattr(_CLASS, name) for name in _HELPERS}
_CODES = [(fn, fn.__code__) for fn in (_LIKELIHOOD, *_ORIGINALS.values())]
_CHECKS = [(name, getattr(np, name)) for name in ("maximum", "nan_to_num", "log10", "float64")]
_PREDICT = getattr(_native, "lens_predictions", None)
_ACTIVE = ContextVar("rastropy_lens_predictions", default=None)
_OP = "hierarc.LensLikelihood.lens_log_likelihood"


def _standard():
    return (
        _PREDICT is not None
        and hierarc.__version__ == "1.1.2"
        and distances._digest(hierarchy)
        == "309736dce97f4ac5921459cd4226bd8afb496d72b72a2bffb58d4ac007d706b4"
        and distances._standard()
        and all(
            type(f) is FunctionType
            and f.__globals__ is vars(hierarchy)
            and f.__code__.co_qualname == "LensLikelihood." + k
            for k, f in [(_METHOD, _LIKELIHOOD), *_ORIGINALS.items()]
        )
    )


def _bind(self, cosmo, kwargs_lens=None, kwargs_kin=None, kwargs_source=None):
    return self, cosmo, kwargs_lens, kwargs_kin, kwargs_source


def _inputs(lens, cosmo, source):
    if type(lens) is not _CLASS or type(cosmo) is not distances._OWNER:
        return None
    if type(source) is not dict or any(type(k) is not str for k in source):
        return None
    state = vars(lens)
    grid = vars(cosmo)
    if (
        getattr(_native, "lens_predictions", None) is not _PREDICT
        or hierarchy.np is not np
        or any(getattr(np, k, None) is not f for k, f in _CHECKS)
        or any(f.__code__ is not code for f, code in _CODES)
        or any(k in state or getattr(_CLASS, k, None) is not f for k, f in _ORIGINALS.items())
        or any(
            k in grid or vars(distances._OWNER).get(k) is not distances._expected(k)
            for k in distances._NAMES
        )
    ):
        return None
    points = state.get("_z_lens"), state.get("_z_source"), source.get("z_apparent_m_anchor", 0.1)
    if any(type(z) is not float and type(z) is not np.float64 for z in points):
        return None
    arrays = distances._grid(cosmo)
    if arrays is None:
        return None
    prediction = _PREDICT(*arrays, *points)
    if prediction is None:
        return None
    delay, d, lum, anchor = prediction
    # Preserve both NumPy scalar logarithms. Their difference feeds the
    # original source draws, including those which use the global RNG.
    modulus = 5 * np.log10(np.float64(lum)) - 5 * np.log10(np.float64(anchor))
    return np.float64(delay), np.float64(d), modulus


@contextmanager
def scope():
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or vars(_CLASS).get(_METHOD) is not _LIKELIHOOD
        or not _standard()
    ):
        yield
        return

    owner = object()

    @wraps(_LIKELIHOOD)
    def predict(*args, **kwargs):
        if (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and vars(_CLASS).get(_METHOD) is predict
            and acceleration_enabled()
            and all(type(k) is str for k in kwargs)
        ):
            try:
                lens, cosmo, params, kin, source = _bind(*args, **kwargs)
            except TypeError:
                # Let the original function report malformed invocations.
                return _LIKELIHOOD(*args, **kwargs)
            if source is None:
                source = {}
            values = _inputs(lens, cosmo, source)
            if values is not None:
                record_dispatch(_OP, "rust", "flat distance grid")
                return lens.hyper_param_likelihood(
                    *values, kwargs_lens=params, kwargs_kin=kin, kwargs_source=source, cosmo=cosmo
                )
            record_dispatch(_OP, "hierarc", "reference")
        return _LIKELIHOOD(*args, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        _CLASS.lens_log_likelihood = predict
        yield
    finally:
        _ACTIVE.reset(token)
        if vars(_CLASS).get(_METHOD) is predict:
            _CLASS.lens_log_likelihood = _LIKELIHOOD
