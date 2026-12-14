"""Public counts ownership, resize independence and unchanged reference fallback."""

import warnings

import numpy as np
import pytest
from astropy import stats as reference
from rastropy_storage_test_helpers import storage_runtime  # noqa: F401

from rastropy import capture_dispatch, stats


def input_state(values):
    return (
        values.dtype.str,
        values.shape,
        values.strides,
        tuple(
            values.flags[key]
            for key in ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
        ),
        values.tobytes(order="C"),
    )


def flags(array):
    return tuple(
        array.flags[name]
        for name in ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
    )


def output(function, data, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = function(data, **kwargs)
    return result, [(type(item.message), str(item.message)) for item in caught]


@pytest.mark.parametrize("size", [16384, 65539, 1048575, 1048576, 1048577])
@pytest.mark.parametrize("layout", ["C", "F", "strided", "readonly"])
def test_accepted_public_counts_match_owned_reference_and_resize(size, layout):
    raw = np.linspace(-3.0, 3.0, size)
    if layout == "F":
        # Both vector and 2D Fortran inputs; the public result remains 1D.
        data = np.asfortranarray(raw[: size - size % 2].reshape(2, -1))
    elif layout == "strided":
        data = np.repeat(raw, 2)[::2]
    else:
        data = raw
        if layout == "readonly":
            data.flags.writeable = False
    before = input_state(data)
    expected, expected_warnings = output(reference.histogram, data, bins=128, range=(-2.0, 2.0))
    with capture_dispatch() as dispatch:
        actual, actual_warnings = output(stats.histogram, data, bins=128, range=(-2.0, 2.0))
    assert actual_warnings == expected_warnings
    assert dispatch == {
        ("stats.histogram", "rust", "uniform unweighted counts; reference edges"): 1
    }
    counts, edges = actual
    expected_counts, expected_edges = expected
    for result, oracle in zip(actual, expected, strict=True):
        assert type(result) is type(oracle) is np.ndarray
        assert result.dtype == oracle.dtype and result.shape == oracle.shape
        assert result.strides == oracle.strides
        assert flags(result) == flags(oracle)
        assert result.tobytes(order="C") == oracle.tobytes(order="C")
    assert counts.base is expected_counts.base is None
    assert counts.flags.owndata and counts.flags.writeable
    assert not np.shares_memory(counts, data)
    assert not np.shares_memory(counts, edges)
    assert not np.shares_memory(edges, data)
    edges_before = input_state(edges)
    # NumPy-owned arrays may resize; a Rust-capsule-backed array cannot.
    old_size = counts.size
    counts.resize(old_size + 3, refcheck=False)
    expected_counts.resize(old_size + 3, refcheck=False)
    assert counts.tobytes() == expected_counts.tobytes()
    assert flags(counts) == flags(expected_counts)
    counts[0] += 1
    assert input_state(edges) == edges_before
    assert edges.tobytes() == expected_edges.tobytes()
    assert input_state(data) == before


@pytest.mark.parametrize("size", [16384, 1048576])
def test_calls_return_independent_numpy_owned_counts(size):
    data = np.linspace(-1.0, 1.0, size)
    with capture_dispatch() as dispatch:
        first, first_edges = stats.histogram(data, bins=128)
        second, second_edges = stats.histogram(data, bins=128)
    assert dispatch == {
        ("stats.histogram", "rust", "uniform unweighted counts; reference edges"): 2
    }
    assert first.base is second.base is None
    assert first.flags.owndata and second.flags.owndata
    assert not np.shares_memory(first, second)
    before = second.tobytes()
    first.fill(-123)
    assert second.tobytes() == before
    assert first_edges.tobytes() == second_edges.tobytes()


@pytest.mark.parametrize("size", [16384, 1048576])
@pytest.mark.parametrize("fallback", ["nonfinite", "density", "weights"])
def test_reference_fallback_keeps_reference_ownership_and_warnings(size, fallback):
    data = np.linspace(-3.0, 3.0, size)
    kwargs = {"bins": 128, "range": (-2.0, 2.0)}
    if fallback == "nonfinite":
        data[-1] = np.nan
    elif fallback == "density":
        kwargs["density"] = True
    else:
        kwargs["weights"] = np.linspace(0.5, 1.5, size)
    before = input_state(data)
    expected, expected_warnings = output(reference.histogram, data, **kwargs)
    with capture_dispatch() as dispatch:
        actual, actual_warnings = output(stats.histogram, data, **kwargs)
    for result, oracle in zip(actual, expected, strict=True):
        assert type(result) is type(oracle) is np.ndarray
        assert result.dtype == oracle.dtype and result.shape == oracle.shape
        assert result.strides == oracle.strides and flags(result) == flags(oracle)
        assert result.tobytes() == oracle.tobytes()
        assert (result.base is None) == (oracle.base is None)
    assert actual_warnings == expected_warnings
    assert dispatch and all(backend == "astropy" for _, backend, _ in dispatch)
    assert input_state(data) == before
