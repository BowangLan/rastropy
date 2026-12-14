"""Exact histogram edge/count/state parity against Astropy's public API."""

import importlib
import subprocess
import sys
import warnings

import numpy as np
import pytest
from astropy import stats as reference
from astropy import units as u
from hypothesis import given, settings
from hypothesis import strategies as st

from rastropy import capture_dispatch, stats, use_backend

REFERENCE_MODULE = importlib.import_module("astropy.stats.histogram")


def outcome(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = call()
        except Exception as error:
            value = error
    return value, [(type(item.message), str(item.message)) for item in caught]


def equal(actual, expected):
    assert type(actual) is type(expected)
    if isinstance(expected, Exception):
        assert str(actual) == str(expected)
    elif isinstance(expected, tuple):
        for a, e in zip(actual, expected, strict=True):
            equal(a, e)
    elif isinstance(expected, u.Quantity):
        assert actual.unit == expected.unit
        equal(actual.value, expected.value)
    elif isinstance(expected, np.ndarray):
        assert actual.shape == expected.shape and actual.dtype == expected.dtype
        np.testing.assert_array_equal(actual, expected)
        if expected.dtype.kind in "biufc":
            assert actual.tobytes() == expected.tobytes()
    else:
        np.testing.assert_array_equal(actual, expected)


def compare(a, **kwargs):
    before = a.copy() if isinstance(a, np.ndarray) else None
    before_bytes = np.asarray(a).tobytes() if isinstance(a, np.ndarray) else None
    for name in ["calculate_bin_edges", "histogram"]:
        options = {k: v for k, v in kwargs.items() if name == "histogram" or k != "density"}
        expected, expected_warnings = outcome(lambda: getattr(reference, name)(a, **options))
        actual, actual_warnings = outcome(lambda: getattr(stats, name)(a, **options))
        assert expected_warnings == actual_warnings
        equal(actual, expected)
    if before is not None:
        np.testing.assert_array_equal(a, before)
        assert np.asarray(a).tobytes() == before_bytes


@pytest.mark.parametrize("dtype", ["float64", ">f8", "<f8"])
@pytest.mark.parametrize("bins", [1, 10, 128, 4096])
@pytest.mark.parametrize("range", [None, (-1.0, 1.0), [-2.0, 4.0]])
def test_numeric_counts_edges_dtype_and_native_route(dtype, bins, range):
    data = np.random.default_rng(633).normal(size=20001).astype(dtype)
    with capture_dispatch() as events:
        compare(data, bins=bins, range=range)
    assert any(op == "stats.histogram" and backend == "rust" for op, backend, _ in events)


def test_uniform_edges_and_adjacent_representables_have_exact_membership():
    edges = np.linspace(-1.0, 1.0, 17)
    fence = np.concatenate(
        [edges, np.nextafter(edges, -np.inf), np.nextafter(edges, np.inf), [-2.0, 2.0, -0.0, 0.0]]
    )
    data = np.tile(fence, 400)
    with capture_dispatch() as events:
        compare(data, bins=16, range=(-1.0, 1.0))
    assert any(backend == "rust" for _, backend, _ in events)


@pytest.mark.parametrize("layout", ["C", "F", "stride", "readonly", "unaligned"])
def test_input_layout_and_readonly_byte_state(layout):
    data = np.random.default_rng(12).normal(size=(128, 128))
    if layout == "F":
        data = np.asfortranarray(data)
    elif layout == "stride":
        data = data[:, ::2]
    elif layout == "readonly":
        data.flags.writeable = False
    elif layout == "unaligned":
        copy = np.ndarray(data.shape, dtype="f8", buffer=bytearray(data.nbytes + 1), offset=1)
        copy[:] = data
        data = copy
    compare(data, bins=128)


@given(st.integers(0, 2**32 - 1), st.integers(1, 300))
@settings(max_examples=35, deadline=None)
def test_randomized_uniform_exact_integer_counts(seed, bins):
    data = np.random.default_rng(seed).normal(size=20001)
    compare(data, bins=bins, range=(-2.0, 2.0))


@pytest.mark.parametrize("rule", ["blocks", "scott", "freedman", "knuth"])
@pytest.mark.parametrize("range", [None, (-1.0, 2.0)])
def test_named_methods_and_range_filtering(rule, range):
    data = np.random.default_rng(77).normal(size=128)
    with capture_dispatch() as events:
        compare(data, bins=rule, range=range)
    if rule == "blocks":
        assert any(op == "stats.bayesian_blocks" and backend == "rust" for op, backend, _ in events)
    else:
        assert all(backend == "astropy" for _, backend, _ in events)


@pytest.mark.parametrize("range", [(-2.0, -1.0), (0.0, 0.3), (-10.0, 10.0)])
def test_blocks_outside_range_empty_small_and_duplicate_cases(range):
    data = np.tile(np.arange(64.0) / 100, 2)
    compare(data, bins="blocks", range=range)


@pytest.mark.parametrize("dtype", ["float16", "float32", "float64", ">f8", "int64"])
def test_blocks_numeric_dtypes_preserve_exact_reference_edges(dtype):
    data = np.random.default_rng(12).integers(0, 1000, 128).astype(dtype)
    compare(data, bins="blocks")


@pytest.mark.parametrize(
    "bins",
    [
        10,
        np.int64(10),
        [0.0, 1.0, 2.0],
        np.array([0.0, 1.0, 2.0]),
        (0.0, 1.0, 2.0),
        "scott",
        "freedman",
        "blocks",
        "knuth",
    ],
)
@pytest.mark.parametrize("density", [False, True])
def test_weights_density_and_explicit_edges(bins, density):
    data = np.linspace(0.0, 2.0, 128)
    compare(data, bins=bins, weights=np.arange(128) / 128, density=density)


@pytest.mark.parametrize("bins", [[0, 1, 2], np.array([0.0, 1.0, 2.0]), (0.0, 1.0, 2.0)])
def test_calculate_explicit_edges_return_original_object(bins):
    assert reference.calculate_bin_edges(np.arange(128.0), bins=bins, range=(9.0, 10.0)) is bins
    assert stats.calculate_bin_edges(np.arange(128.0), bins=bins, range=(9.0, 10.0)) is bins


@pytest.mark.parametrize(
    "a,bins,range",
    [
        (np.array([]), 10, None),
        (np.full(5000, 7.0), 10, None),
        (np.full(5000, 1e50), 128, None),
        (np.linspace(1e-200, 2e-200, 5000), 10, None),
        (np.array([0.0, np.nan, 1.0]), 10, None),
        (np.array([0.0, np.inf, 1.0]), 10, (0.0, 1.0)),
        (np.ma.array(np.arange(128.0), mask=np.arange(128) % 3 == 0), 10, None),
        (np.arange(128.0) * u.km, 10, None),
        (np.arange(128.0) * u.km, "blocks", None),
        (np.arange(128.0), "unknown", None),
        (np.arange(128.0), 0, None),
        (np.arange(128.0), -1, None),
        (np.arange(128.0), 4.5, None),
        (np.arange(128.0), None, None),
        (np.arange(128.0), np.str_("blocks"), None),
        (np.arange(128.0), "blocks", (50.0, 10.0)),
        (np.arange(128.0), "blocks", np.array([0.0, 5.0])),
        (np.arange(128.0), "blocks", (np.nan, np.inf)),
        (np.arange(128.0), 10, (1.0, 1.0)),
        (np.arange(128.0), 10, (np.inf, np.inf)),
        (np.arange(128.0, dtype="float32"), "blocks", (np.float32(0.0), 1e100)),
    ],
)
def test_degenerate_arrays_callbacks_and_specified_failures(a, bins, range):
    compare(a, bins=bins, range=range)


@pytest.mark.parametrize(
    "kwargs", [{"unexpected": True}, {"normed": True}, {"density": None}, {"density": 1}]
)
def test_numpy_keyword_behavior(kwargs):
    data = np.arange(5000.0)
    expected, wa = outcome(lambda: reference.histogram(data, bins=10, **kwargs))
    actual, wb = outcome(lambda: stats.histogram(data, bins=10, **kwargs))
    assert wa == wb
    equal(actual, expected)


def test_array_protocol_calls_and_source_callbacks_delegate(monkeypatch):
    class Probe:
        def __init__(self):
            self.calls = []

        def __array__(self, dtype=None, copy=None):
            self.calls.append((dtype, copy))
            return np.asarray(np.arange(128.0), dtype=dtype)

    for bins in [10, "blocks"]:
        expected = Probe()
        actual = Probe()
        equal(stats.histogram(actual, bins=bins), reference.histogram(expected, bins=bins))
        assert actual.calls == expected.calls
    calls = []

    def custom_blocks(data):
        calls.append(data.copy())
        return np.array([data.min(), data.max()])

    monkeypatch.setattr(REFERENCE_MODULE, "bayesian_blocks", custom_blocks)
    data = np.arange(128.0)
    expected = reference.histogram(data, bins="blocks")
    actual = stats.histogram(data, bins="blocks")
    equal(actual, expected)
    assert len(calls) == 2
    np.testing.assert_array_equal(calls[0], calls[1])


def test_replaced_edge_callback_preserves_call_count_and_result(monkeypatch):
    calls = []

    def custom_edges(a, bins=10, range=None, weights=None):
        calls.append((bins, range, weights))
        return np.array([-10.0, 0.0, 10.0])

    monkeypatch.setattr(REFERENCE_MODULE, "calculate_bin_edges", custom_edges)
    data = np.random.default_rng(38).normal(size=20000)
    expected = reference.histogram(data, bins=128)
    actual = stats.histogram(data, bins=128)
    equal(actual, expected)
    assert calls == [(128, None, None), (128, None, None)]


def test_deep_module_alias_and_reference_controls():
    accelerated = stats.histogram
    canonical = importlib.import_module("rastropy.stats.histogram")
    assert canonical is not REFERENCE_MODULE
    assert canonical.__name__ == canonical.__spec__.name == "rastropy.stats.histogram"
    assert canonical.histogram is accelerated
    assert canonical.calculate_bin_edges is stats.calculate_bin_edges
    assert canonical.histogram is not REFERENCE_MODULE.histogram
    assert REFERENCE_MODULE.__name__ == REFERENCE_MODULE.__spec__.name == "astropy.stats.histogram"
    assert stats.histogram is accelerated
    for bins in [128, "blocks"]:
        data = np.random.default_rng(55).normal(size=5000 if bins == 128 else 128)
        with use_backend("astropy"), capture_dispatch() as events:
            compare(data, bins=bins)
        assert all(backend == "astropy" for _, backend, _ in events)


def test_native_histogram_invalid_layout_bounds_and_edge_fallback():
    from rastropy import _native

    data = np.ones(5000)
    for edges in [np.array([]), np.array([0.0]), np.array([0.0, np.inf])]:
        with pytest.raises(ValueError):
            _native.histogram_uniform(data, edges)
    assert _native.histogram_uniform(data, np.array([0.0, 0.0, 1.0])) is None
    unaligned = np.ndarray((5000,), dtype="f8", buffer=bytearray(40001), offset=1)
    unaligned[:] = 1.0
    with pytest.raises(ValueError, match="aligned"):
        _native.histogram_uniform(unaligned, np.array([0.0, 1.0]))


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf, 1e300, -1e300])
@pytest.mark.parametrize("range", [None, (-2.0, 2.0)])
def test_large_numeric_invalid_or_outside_values_keep_reference_failures(value, range):
    data = np.random.default_rng(184).normal(size=20001)
    data[-1] = value
    compare(data, bins=128, range=range)


def test_signal_nan_payload_fallback_preserves_warnings_and_bytes():
    data = np.random.default_rng(182).normal(size=20001)
    data.view(np.uint64)[-1] = np.uint64(0x7FF0000000000001)
    compare(data, bins=128, range=(-2.0, 2.0))


def test_uniform_histogram_conserves_interval_membership():
    data = np.random.default_rng(138).normal(size=20001)
    counts, edges = stats.histogram(data, bins=128, range=(-1.0, 1.0))
    assert counts.dtype == np.dtype(np.intp)
    assert np.all(counts >= 0)
    assert counts.sum() == np.count_nonzero((data >= edges[0]) & (data <= edges[-1]))


@given(st.integers(-80, 80), st.integers(1, 128), st.integers(0, 2))
@settings(max_examples=30, deadline=None)
def test_scaled_grid_fences_and_neighbors_exact(exponent, bins, offset):
    scale = 10.0**exponent
    low = (offset - 1.0) * scale
    high = (offset + 2.0) * scale
    edges = reference.calculate_bin_edges(np.array([low, high]), bins=bins, range=(low, high))
    fence = np.concatenate([edges, np.nextafter(edges, -np.inf), np.nextafter(edges, np.inf)])
    data = np.resize(fence, 20001)
    compare(data, bins=bins, range=(low, high))


@pytest.mark.parametrize(
    "mode", ["numpy_histogram", "wrapped_numpy_histogram", "source_edges", "public_histogram"]
)
def test_preimport_callbacks_are_preserved_in_fresh_interpreter(mode):
    source = f"""
import importlib
import numpy as np
from astropy import stats as reference
mode = {mode!r}
original = reference.histogram
np_original = np.histogram
calls = []
if mode in ("numpy_histogram", "wrapped_numpy_histogram"):
    def callback(*args, **kwargs):
        calls.append(1)
        counts, edges = np_original(*args, **kwargs)
        return counts + 7, edges
    if mode == "wrapped_numpy_histogram":
        import functools
        callback = functools.wraps(np_original)(callback)
    np.histogram = callback
elif mode == "source_edges":
    def callback(*args, **kwargs):
        calls.append(1)
        return np.array([-2., 2.])
    importlib.import_module("astropy.stats.histogram").calculate_bin_edges = callback
else:
    def callback(*args, **kwargs):
        calls.append(1)
        counts, edges = original(*args, **kwargs)
        return counts + 9, edges
    reference.histogram = callback
data = np.linspace(-1., 1., 20001)
expected = reference.histogram(data, bins=128)
from rastropy import stats
actual = stats.histogram(data, bins=128)
for a, e in zip(actual, expected):
    np.testing.assert_array_equal(a, e)
assert len(calls) == 2, calls
"""
    result = subprocess.run([sys.executable, "-c", source], text=True, capture_output=True)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("size", [1_048_575, 1_048_576, 1_048_577, 1_114_129])
def test_cache_chunk_threshold_final_sizes_and_exact_counts(monkeypatch, size):
    from rastropy import _native

    implementation = importlib.import_module("rastropy.stats._histogram")
    original = _native.histogram_uniform
    seen = []

    def observed(values, edges):
        seen.append(values.size)
        assert values.dtype == np.dtype("float64")
        assert values.flags.c_contiguous and values.flags.aligned
        return original(values, edges)

    monkeypatch.setattr(_native, "histogram_uniform", observed)
    data = np.random.default_rng(213).normal(size=size)
    expected = reference.histogram(data, bins=128)
    actual = stats.histogram(data, bins=128)
    equal(actual, expected)
    if size < implementation._CHUNK_THRESHOLD:
        assert seen == [size]
    else:
        assert seen == [65_536] * (size // 65_536) + ([size % 65_536] if size % 65_536 else [])
    assert sum(seen) == size and min(seen) > 0


@pytest.mark.parametrize("layout", ["native", "endian", "F", "strided", "unaligned", "readonly"])
def test_chunked_layout_normalization_input_bytes_and_readonly_state(layout):
    data = np.random.default_rng(311).normal(size=(1024, 1024))
    if layout == "endian":
        data = data.astype(">f8" if np.little_endian else "<f8")
    elif layout == "F":
        data = np.asfortranarray(data)
    elif layout == "strided":
        data = np.repeat(data, 2, axis=1)[:, ::2]
    elif layout == "unaligned":
        unaligned = np.ndarray(data.shape, dtype="f8", buffer=bytearray(data.nbytes + 1), offset=1)
        unaligned[:] = data
        data = unaligned
    elif layout == "readonly":
        data.flags.writeable = False
    before = data.tobytes()
    writable = data.flags.writeable
    with capture_dispatch() as events:
        actual = stats.histogram(data, bins=128, range=(-2.0, 2.0))
    expected = reference.histogram(data, bins=128, range=(-2.0, 2.0))
    equal(actual, expected)
    assert data.tobytes() == before and data.flags.writeable == writable
    assert any(backend == "rust" for _, backend, _ in events)


def test_chunk_boundaries_and_edge_fences_are_included_once():
    size = 1_048_576 + 7
    edges = np.linspace(-1.0, 1.0, 129)
    fence = np.concatenate([edges, np.nextafter(edges, -np.inf), np.nextafter(edges, np.inf)])
    data = np.resize(fence, size)
    # Deliberately place every sort of endpoint on chunk seams.
    for chunk in range(1, size // 65_536 + 1):
        edge = edges[chunk % edges.size]
        data[chunk * 65_536 - 1] = np.nextafter(edge, -np.inf)
        data[chunk * 65_536] = edge
        data[chunk * 65_536 + 1] = np.nextafter(edge, np.inf)
    compare(data, bins=128, range=(-1.0, 1.0))


@pytest.mark.parametrize(
    "bad", ["nan", "positive_inf", "negative_inf", "signaling_nan", "forced_none"]
)
def test_late_chunk_failure_discards_partial_counts_and_falls_back_once(monkeypatch, bad):
    from rastropy import _native

    implementation = importlib.import_module("rastropy.stats._histogram")
    size = 1_048_576 + 19
    data = np.random.default_rng(921).normal(size=size)
    if bad == "nan":
        data[1_048_573] = np.nan
    elif bad == "positive_inf":
        data[1_048_573] = np.inf
    elif bad == "negative_inf":
        data[1_048_573] = -np.inf
    elif bad == "signaling_nan":
        data.view(np.uint64)[1_048_573] = np.uint64(0x7FF0000000000001)
    before = data.tobytes()
    expected, expected_warnings = outcome(
        lambda: reference.histogram(data, bins=128, range=(-2.0, 2.0))
    )
    original_native = _native.histogram_uniform
    original_edges = implementation._CALCULATE
    original_numpy = implementation._NUMPY_HISTOGRAM
    calls = {"native": 0, "edges": 0, "numpy": 0}

    def native(values, edges):
        calls["native"] += 1
        if bad == "forced_none" and calls["native"] == 2:
            return None
        return original_native(values, edges)

    def edges(*args, **kwargs):
        calls["edges"] += 1
        return original_edges(*args, **kwargs)

    def numpy(*args, **kwargs):
        calls["numpy"] += 1
        return original_numpy(*args, **kwargs)

    # These spies instrument internal calls; ordinary callback delegation is
    # covered separately, so preserve eligibility while observing the route.
    monkeypatch.setattr(implementation, "_ordinary_callbacks", lambda: True)
    monkeypatch.setattr(implementation, "_CALCULATE", edges)
    monkeypatch.setattr(implementation, "_NUMPY_HISTOGRAM", numpy)
    monkeypatch.setattr(_native, "histogram_uniform", native)
    actual, actual_warnings = outcome(lambda: stats.histogram(data, bins=128, range=(-2.0, 2.0)))
    equal(actual, expected)
    assert actual_warnings == expected_warnings
    assert calls == {"native": 2 if bad == "forced_none" else 16, "edges": 1, "numpy": 1}
    assert data.tobytes() == before


def test_empty_native_chunk_is_additive_identity():
    from rastropy import _native

    edges = np.linspace(-1.0, 1.0, 129)
    actual = _native.histogram_uniform(np.array([], dtype="f8"), edges)
    np.testing.assert_array_equal(actual, np.zeros(128, dtype=np.intp))
