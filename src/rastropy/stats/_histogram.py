"""Histogram acceleration without replacing Astropy's source-module callbacks.

Numeric edges retain Astropy/NumPy construction; supported uniform counts run
in Rust. Bayesian-block edges compose the existing guarded event DP. Other
rules, weights, density and array protocols remain on the reference path.
"""

from __future__ import annotations

import importlib

import numpy as np
from astropy import stats as _public_reference

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

from ._events import MAX_EVENTS as _MAX_EVENTS
from .robust import bayesian_blocks as _bayesian_blocks

_reference = importlib.import_module("astropy.stats.histogram")
_HISTOGRAM = _public_reference.histogram
_CALCULATE = _public_reference.calculate_bin_edges
_BLOCKS = _public_reference.bayesian_blocks
_NUMPY_HISTOGRAM = np.histogram
_NUMPY_EDGES = np.histogram_bin_edges
_ORDINARY_NUMPY_DISPATCHERS = all(
    type(function).__module__ == "numpy" and type(function).__name__ == "_ArrayFunctionDispatcher"
    for function in (_NUMPY_HISTOGRAM, _NUMPY_EDGES)
)
_DEFAULT_ERRORS = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
__all__ = ["histogram", "calculate_bin_edges"]
_CHUNK_THRESHOLD = 1_048_576
_CHUNK_VALUES = 65_536


def _ordinary_callbacks():
    return (
        _ORDINARY_NUMPY_DISPATCHERS
        and _reference.histogram is _HISTOGRAM
        and _reference.calculate_bin_edges is _CALCULATE
        and _reference.bayesian_blocks is _BLOCKS
        and np.histogram is _NUMPY_HISTOGRAM
        and np.histogram_bin_edges is _NUMPY_EDGES
    )


def _ordinary_scalar(value):
    return (type(value) is int and abs(value) <= 2**53) or type(value) in (
        float,
        np.float32,
        np.float64,
    )


def _ordinary_range(value):
    return value is None or (
        type(value) in (tuple, list)
        and len(value) == 2
        and all(_ordinary_scalar(v) and np.isfinite(v) and abs(float(v)) <= 1e100 for v in value)
        and float(value[0]) < float(value[1])
    )


def _ordinary_array(a):
    return type(a) is np.ndarray and a.dtype.kind in "fiu" and np.isfinite(a).all()


def _blocks_supported(a, bins, range, weights):
    return (
        acceleration_enabled()
        and np.geterr() == _DEFAULT_ERRORS
        and _ordinary_callbacks()
        and type(bins) is str
        and bins == "blocks"
        and weights is None
        and _ordinary_range(range)
        and _ordinary_array(a)
        and 32 <= a.size <= _MAX_EVENTS
    )


def calculate_bin_edges(a, bins=10, range=None, weights=None):
    """Match Astropy edges; compose guarded native event-mode block selection."""
    if _blocks_supported(a, bins, range, weights):
        data = np.asarray(a).ravel()
        if range is not None:
            data = data[(data >= range[0]) & (data <= range[1])]
        edges = _bayesian_blocks(data)
        # Preserve the reference's range endpoint assignment, including dtype,
        # exact values and its small/empty filtered-data behavior.
        if range:
            if edges[0] != range[0]:
                edges[0] = range[0]
            if edges[-1] != range[1]:
                edges[-1] = range[1]
        return edges
    record_dispatch("stats.calculate_bin_edges", "astropy", "reference rule/input/callback")
    return _CALCULATE(a, bins=bins, range=range, weights=weights)


def _uniform_counts(a, edges):
    if a.size < _CHUNK_THRESHOLD:
        values = np.require(a, dtype=np.float64, requirements=("C", "A")).reshape(-1)
        return _native.histogram_uniform(values, edges)
    # Flatten in the same C order as NumPy. Endian/alignment conversion stays
    # local to each chunk instead of materializing a whole normalized copy.
    values = a.ravel(order="C")
    counts = None
    for start in range(0, values.size, _CHUNK_VALUES):
        chunk = np.require(
            values[start : start + _CHUNK_VALUES], dtype=np.float64, requirements=("C", "A")
        )
        partial = _native.histogram_uniform(chunk, edges)
        if partial is None:
            return None
        if counts is None:
            counts = partial
        else:
            counts += partial
    return counts


def histogram(a, bins=10, range=None, weights=None, **kwargs):
    """Match Astropy histogram counts/edges with two guarded accelerated routes."""
    if _blocks_supported(a, bins, range, weights):
        edges = calculate_bin_edges(a, bins=bins, range=range, weights=weights)
        return _NUMPY_HISTOGRAM(a, bins=edges, range=range, weights=weights, **kwargs)
    if (
        acceleration_enabled()
        and np.geterr() == _DEFAULT_ERRORS
        and _ordinary_callbacks()
        and type(bins) is int
        and 1 <= bins <= 4096
        and weights is None
        and _ordinary_range(range)
        and (not kwargs or (set(kwargs) == {"density"} and kwargs["density"] is False))
        and type(a) is np.ndarray
        and a.dtype.kind == "f"
        and a.dtype.itemsize == 8
        and a.size >= 16384
    ):
        edges = _CALCULATE(a, bins=bins, range=range, weights=weights)
        if not (np.isfinite(edges).all() and np.max(np.abs(edges)) <= 1e100):
            record_dispatch("stats.histogram", "astropy", "outside native edge domain")
            return _NUMPY_HISTOGRAM(a, bins=edges, range=range, weights=weights, **kwargs)
        native_edges = np.require(edges, dtype=np.float64, requirements=("C", "A"))
        counts = _uniform_counts(a, native_edges)
        if counts is not None:
            # NumPy histogram returns an ordinary NumPy-owned count array.
            # IntoPyArray uses external Rust storage, including the first
            # chunk accumulator; copy once at the public return boundary.
            counts = counts.copy(order="C")
            record_dispatch("stats.histogram", "rust", "uniform unweighted counts; reference edges")
            return counts, edges
        record_dispatch("stats.histogram", "astropy", "ill-scaled or repeated uniform edges")
        return _NUMPY_HISTOGRAM(a, bins=edges, range=range, weights=weights, **kwargs)
    record_dispatch("stats.histogram", "astropy", "reference rule/input/weights/density/callback")
    return _HISTOGRAM(a, bins=bins, range=range, weights=weights, **kwargs)
