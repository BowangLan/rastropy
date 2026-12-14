"""Guarded Rust biweight estimators and event-mode Bayesian Blocks.

Public wrappers keep Astropy's signatures and delegate unsupported input forms.
"""

from __future__ import annotations

import numpy as np
from astropy import stats as _reference

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

from . import _biweight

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


def _event_parameters(t, x, sigma, fitness, kwargs):
    if not (
        acceleration_enabled()
        and np.geterr() == _DEFAULT_ERRORS
        and type(fitness) is str
        and fitness == "events"
        and set(kwargs) <= {"p0", "gamma", "ncp_prior"}
        and type(t) is np.ndarray
        and t.ndim == 1
        and t.dtype.kind in "fiu"
        and 32 <= t.size <= 20_000
        and np.isfinite(t).all()
        and np.max(np.abs(t)).item() <= 1e100
        and sigma is None
    ):
        return None
    if x is not None and not (
        type(x) is np.ndarray
        and x.shape == t.shape
        and x.dtype.kind in "fiu"
        and x.flags.writeable
        and np.isfinite(x).all()
        and np.all(x >= 0)
        and np.all(x == np.floor(x))
        and np.sum(x, dtype=np.float64) <= 2**48
    ):
        return None
    model = _reference.Events(**kwargs)
    prior_parameter = (
        model.ncp_prior
        if model.ncp_prior is not None
        else (model.gamma if model.gamma is not None else model.p0)
    )
    if not _scalar(prior_parameter) or not np.isfinite(prior_parameter):
        return None
    if model.ncp_prior is not None:
        if not 0 <= model.ncp_prior <= 1000:
            return None
    elif not 0 < prior_parameter <= 1:
        return None
    # Validate once using the reference. This includes its documented sorting,
    # duplicate aggregation and in-place zero addition to caller-owned x.
    prepared_t, prepared_x, prepared_sigma = model.validate_input(t, x, sigma)
    if prepared_t.size < 32:
        return model, prepared_t, prepared_x, prepared_sigma, None
    prior = (
        model.ncp_prior if model.ncp_prior is not None else model.compute_ncp_prior(prepared_t.size)
    )
    if not np.isfinite(prior) or not 0 <= prior <= 1000:
        return model, prepared_t, prepared_x, prepared_sigma, None
    edges = np.concatenate(
        [prepared_t[:1], 0.5 * (prepared_t[1:] + prepared_t[:-1]), prepared_t[-1:]]
    )
    lengths = prepared_t[-1] - edges
    if np.max(lengths) > 1e100:
        return model, prepared_t, prepared_x, prepared_sigma, None
    lengths = np.require(lengths, dtype=np.float64, requirements=("C", "A"))
    counts = np.require(prepared_x, dtype=np.float64, requirements=("C", "A"))
    indices = _native.bayesian_events(lengths, counts, float(prior))
    return (
        model,
        prepared_t,
        prepared_x,
        prepared_sigma,
        None if indices is None else edges[indices],
    )


def bayesian_blocks(t, x=None, sigma=None, fitness="events", **kwargs):
    prepared = _event_parameters(t, x, sigma, fitness, kwargs)
    if prepared is not None:
        model, prepared_t, prepared_x, prepared_sigma, result = prepared
        if result is not None:
            record_dispatch("stats.bayesian_blocks", "rust")
            return result
        record_dispatch(
            "stats.bayesian_blocks", "astropy", "ambiguous partition or native numeric guard"
        )
        return model.fit(prepared_t, prepared_x, prepared_sigma)
    record_dispatch("stats.bayesian_blocks", "astropy", "unsupported events domain or fitness")
    return _reference.bayesian_blocks(t, x=x, sigma=sigma, fitness=fitness, **kwargs)
