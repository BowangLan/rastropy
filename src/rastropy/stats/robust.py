"""Guarded Rust biweight estimators and event-mode Bayesian Blocks.

Public wrappers keep Astropy's signatures and delegate unsupported input forms.
"""

from __future__ import annotations

import numpy as np
from astropy import stats as _reference

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

from . import _biweight
from ._events import bayesian_blocks as bayesian_blocks

__all__ = ["biweight_location", "biweight_midvariance", "biweight_scale", "bayesian_blocks"]
_DEFAULT_ERRORS = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}


def _scalar(value):
    if type(value) is int:
        return abs(value) <= 2**53
    return type(value) in (float, np.float32, np.float64)


def _biweight_native(data, c, M, axis, modify_sample_size, ignore_nan, *, variance):
    if not (
        acceleration_enabled()
        and np.geterr() == _DEFAULT_ERRORS
        and type(data) is np.ndarray
        and data.dtype.kind == "f"
        and data.dtype.itemsize == 8
        and data.flags.c_contiguous
        and data.size >= 256
        and axis is None
        and type(ignore_nan) is bool
        and type(modify_sample_size) is bool
        and _scalar(c)
        and np.isfinite(c)
        and 0.1 <= c <= 100
        and (M is None or (_scalar(M) and np.isfinite(M) and abs(float(M)) <= 1e50))
        and (variance or M is None or type(M) is np.float64)
        and np.isfinite(data).all()
        and np.max(np.abs(data)) <= 1e50
    ):
        return None
    values = np.require(data, dtype=np.float64, requirements=("C", "A")).reshape(-1)
    return _native.biweight_estimate(
        values, float(c), None if M is None else float(M), variance, modify_sample_size
    )


def biweight_location(data, c=6.0, M=None, axis=None, *, ignore_nan=False):
    if axis is not None:
        batch = _biweight.axis_result("biweight_location", data, c, M, axis, False, ignore_nan)
        if batch is not None:
            return batch
    result = _biweight_native(data, c, M, axis, False, ignore_nan, variance=False)
    if result is not None:
        record_dispatch("stats.biweight_location", "rust")
        return np.float64(result)
    record_dispatch("stats.biweight_location", "astropy", "unsupported domain or numeric guard")
    return _reference.biweight_location(data, c=c, M=M, axis=axis, ignore_nan=ignore_nan)


def biweight_midvariance(
    data, c=9.0, M=None, axis=None, modify_sample_size=False, *, ignore_nan=False
):
    if axis is not None:
        batch = _biweight.axis_result(
            "biweight_midvariance", data, c, M, axis, modify_sample_size, ignore_nan
        )
        if batch is not None:
            return batch
    result = _biweight_native(data, c, M, axis, modify_sample_size, ignore_nan, variance=True)
    if result is not None:
        record_dispatch("stats.biweight_midvariance", "rust")
        return np.float64(result)
    record_dispatch("stats.biweight_midvariance", "astropy", "unsupported domain or numeric guard")
    return _reference.biweight_midvariance(
        data, c=c, M=M, axis=axis, modify_sample_size=modify_sample_size, ignore_nan=ignore_nan
    )


def biweight_scale(data, c=9.0, M=None, axis=None, modify_sample_size=False, *, ignore_nan=False):
    if axis is not None:
        batch = _biweight.axis_result(
            "biweight_scale", data, c, M, axis, modify_sample_size, ignore_nan
        )
        if batch is not None:
            return batch
    result = _biweight_native(data, c, M, axis, modify_sample_size, ignore_nan, variance=True)
    if result is not None:
        record_dispatch("stats.biweight_scale", "rust")
        return np.sqrt(np.float64(result))
    record_dispatch("stats.biweight_scale", "astropy", "unsupported domain or numeric guard")
    return _reference.biweight_scale(
        data, c=c, M=M, axis=axis, modify_sample_size=modify_sample_size, ignore_nan=ignore_nan
    )
