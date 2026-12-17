"""Differential, boundary and state parity for statistics (Astropy is the oracle)."""

import warnings

import numpy as np
import pytest
from astropy import stats as reference
from hypothesis import given, settings
from hypothesis import strategies as st

from rastropy import stats
from rastropy._config import capture_dispatch
from rastropy.stats import _mad_status174


def compare_clip(data, **kwargs):
    source = data.copy()
    with warnings.catch_warnings(record=True) as expected_warnings:
        warnings.simplefilter("always")
        expected = reference.sigma_clip(data, **kwargs)
    with warnings.catch_warnings(record=True) as actual_warnings:
        warnings.simplefilter("always")
        actual = stats.sigma_clip(data, **kwargs)
    assert [(type(w.message), str(w.message)) for w in actual_warnings] == [
        (type(w.message), str(w.message)) for w in expected_warnings
    ]
    if kwargs.get("return_bounds"):
        np.testing.assert_allclose(actual[1:], expected[1:], rtol=2e-12, atol=2e-12)
        actual, expected = actual[0], expected[0]
    assert type(actual) is type(expected)
    assert actual.dtype == expected.dtype
    assert actual.shape == expected.shape
    if np.ma.isMaskedArray(expected):
        np.testing.assert_array_equal(np.ma.getmaskarray(actual), np.ma.getmaskarray(expected))
        np.testing.assert_array_equal(actual.data, expected.data)
        assert actual.fill_value == expected.fill_value
        assert np.shares_memory(actual, data) == np.shares_memory(expected, data)
    else:
        np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(data, source)
    return actual


@pytest.mark.parametrize("dtype", ["float64", "float32", "int64", ">f8"])
@pytest.mark.parametrize("shape", [(1000,), (20, 50), (5, 10, 20)])
@pytest.mark.parametrize("masked", [True, False])
def test_clip_shape_dtype_output(dtype, shape, masked):
    values = np.random.default_rng(4).normal(size=1000)
    values[::57] += 18
    data = values.astype(dtype).reshape(shape)
    compare_clip(data, cenfunc="mean", masked=masked, return_bounds=True)


@pytest.mark.parametrize("maxiters", [1, 2, 5, None, 0, -1])
@pytest.mark.parametrize("copy", [True, False])
def test_clip_iteration_and_aliasing(maxiters, copy):
    data = np.random.default_rng(2).normal(size=1001)
    data[-10:] = np.geomspace(10, 1000, 10)
    compare_clip(data, cenfunc="mean", maxiters=maxiters, copy=copy, return_bounds=True)


@given(st.integers(0, 2**32 - 1), st.floats(1.5, 5.0, allow_nan=False), st.integers(1, 20))
@settings(max_examples=40, deadline=None)
def test_randomized_mean_clipping(seed, sigma, maxiters):
    data = np.random.default_rng(seed).normal(size=1025)
    data[::43] *= 15
    compare_clip(data, cenfunc="mean", sigma=sigma, maxiters=maxiters, return_bounds=True)


@pytest.mark.parametrize(
    "data",
    [
        np.zeros(300),
        np.ones(300),
        np.full(300, 1e99),
        np.arange(300.0)[::2],
        np.array([]),
        np.array([np.nan, np.inf, -np.inf, 1.0]),
        np.ma.array(np.arange(300.0), mask=np.arange(300) % 4 == 0),
        np.full(300, np.nextafter(0.0, 1.0)),
    ],
)
def test_clip_adversarial_and_fallback(data):
    compare_clip(data, cenfunc="mean", return_bounds=True)


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"cenfunc": "median"},
        {"stdfunc": "mad_std"},
        {"cenfunc": np.nanmean},
        {"grow": 1},
        {"axis": 0},
        {"axis": (0, 1)},
        {"sigma_lower": 0.5, "sigma_upper": 4.0},
        {"sigma": 0},
        {"sigma": -1},
    ],
)
def test_supported_and_delegated_options(kwargs):
    data = np.random.default_rng(5).normal(size=(20, 20))
    data[0, 0] = 30.0
    compare_clip(data, return_bounds=True, **kwargs)


@pytest.mark.parametrize("function", ["median_absolute_deviation", "mad_std"])
@pytest.mark.parametrize("shape", [(1001,), (20, 50), (5, 10, 20)])
@pytest.mark.parametrize("axis", [None, 0, -1])
def test_mad_shapes_and_axes(function, shape, axis):
    data = np.random.default_rng(10).normal(size=shape)
    expected = getattr(reference, function)(data, axis=axis)
    actual = getattr(stats, function)(data, axis=axis)
    assert type(actual) is type(expected)
    np.testing.assert_array_equal(actual, expected)


@given(st.integers(0, 2**32 - 1), st.integers(256, 4096))
@settings(max_examples=35, deadline=None)
def test_mad_randomized_bitwise(seed, size):
    data = np.random.default_rng(seed).normal(size=size)
    source = data.copy()
    assert stats.median_absolute_deviation(data) == reference.median_absolute_deviation(data)
    assert stats.mad_std(data) == reference.mad_std(data)
    np.testing.assert_array_equal(data, source)


@pytest.mark.parametrize(
    "data",
    [
        np.full(256, -0.0),
        np.arange(512, dtype="float32"),
        np.arange(256),
        np.arange(1024.0)[::2],
        np.array([np.nan, np.inf, 1.0]),
        np.array([]),
        np.ma.array(np.arange(256.0), mask=np.arange(256) % 3 == 0),
        np.full(256, 1e308),
        np.array([1.0, 2.0, 3.0]) * 1e-300,
    ],
)
@pytest.mark.parametrize("ignore_nan", [True, False])
def test_mad_boundaries_and_warnings(data, ignore_nan):
    for name in ["mad_std", "median_absolute_deviation"]:
        with warnings.catch_warnings(record=True) as expected_warnings:
            warnings.simplefilter("always")
            expected = getattr(reference, name)(data, ignore_nan=ignore_nan)
        with warnings.catch_warnings(record=True) as actual_warnings:
            warnings.simplefilter("always")
            actual = getattr(stats, name)(data, ignore_nan=ignore_nan)
        np.testing.assert_array_equal(actual, expected)
        assert [(type(w.message), str(w.message)) for w in actual_warnings] == [
            (type(w.message), str(w.message)) for w in expected_warnings
        ]


@pytest.mark.parametrize("kwargs", [{"axis": 9}, {"cenfunc": "nope"}, {"stdfunc": "nope"}])
def test_failures_match(kwargs):
    data = np.arange(300.0)
    with pytest.raises(Exception) as expected:
        reference.sigma_clip(data, **kwargs)
    with pytest.raises(type(expected.value)) as actual:
        stats.sigma_clip(data, **kwargs)
    assert str(actual.value) == str(expected.value)


def test_native_dispatch_and_disable(monkeypatch):
    # Backend attribution is captured; numerical parity alone cannot establish
    # that a benchmark exercised the accelerated implementation.
    data = np.random.default_rng(1).normal(size=1000)
    with capture_dispatch() as events:
        stats.mad_std(data)
        stats.sigma_clip(data, cenfunc="mean")
    assert any(key[1] == "rust" for key in events)
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    compare_clip(data, cenfunc="mean", return_bounds=True)


def test_exports_keep_reference_classes():
    assert stats.SigmaClip is reference.SigmaClip


def test_underflow_error_policy_is_preserved():
    data = np.linspace(1e-170, 2e-170, 300)
    with np.errstate(under="raise"):
        with pytest.raises(FloatingPointError) as expected:
            reference.sigma_clip(data, cenfunc="mean", maxiters=1)
        with pytest.raises(FloatingPointError) as actual:
            stats.sigma_clip(data, cenfunc="mean", maxiters=1)
    assert str(actual.value) == str(expected.value)


def test_threshold_equality_and_adjacent_float_fall_back():
    data = np.linspace(-2.0, 2.0, 300)
    sigma = (data[-1] - np.mean(data)) / np.std(data)
    for value in (sigma, np.nextafter(sigma, 0.0), np.nextafter(sigma, np.inf)):
        with capture_dispatch() as events:
            compare_clip(data, cenfunc="mean", sigma=value, maxiters=1, return_bounds=True)
        assert any(key[1] == "astropy" for key in events)


@pytest.mark.parametrize("sigma", [np.longdouble("3.0000000000000000002"), 10**400])
def test_scalar_promotion_and_huge_integer_failure_parity(sigma):
    data = np.random.default_rng(7).normal(size=300)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            expected = reference.sigma_clip(data, cenfunc="mean", sigma=sigma, return_bounds=True)
        except Exception as expected_error:
            with pytest.raises(type(expected_error)) as actual_error:
                stats.sigma_clip(data, cenfunc="mean", sigma=sigma, return_bounds=True)
            assert str(actual_error.value) == str(expected_error)
        else:
            actual = stats.sigma_clip(data, cenfunc="mean", sigma=sigma, return_bounds=True)
            np.testing.assert_array_equal(
                np.ma.getmaskarray(actual[0]), np.ma.getmaskarray(expected[0])
            )
            for a, e in zip(actual[1:], expected[1:], strict=True):
                assert type(a) is type(e)
                assert a == e


@pytest.mark.parametrize("scale", [1e-300, 1e-170, 1e-100, 1e50, 1e99, 1e150])
@pytest.mark.parametrize("policy", ["ignore", "warn", "raise"])
def test_adversarial_scales_and_numpy_underflow_policy(scale, policy):
    data = np.random.default_rng(42).normal(size=300) * scale
    with np.errstate(under=policy), warnings.catch_warnings(record=True):
        try:
            reference.sigma_clip(data, cenfunc="mean", maxiters=1)
        except Exception as expected_error:
            with pytest.raises(type(expected_error)) as actual_error:
                stats.sigma_clip(data, cenfunc="mean", maxiters=1)
            assert str(actual_error.value) == str(expected_error)
        else:
            compare_clip(data, cenfunc="mean", maxiters=1, return_bounds=True)


def test_array_subclass_and_readonly_aliasing():
    class Data(np.ndarray):
        pass

    data = np.random.default_rng(4).normal(size=300).view(Data)
    with capture_dispatch() as events:
        compare_clip(data, cenfunc="mean", return_bounds=True)
    assert all(key[1] == "astropy" for key in events)
    readonly = np.asarray(data)
    readonly.flags.writeable = False
    for copy in (True, False):
        actual = stats.sigma_clip(readonly, cenfunc="mean", copy=copy)
        expected = reference.sigma_clip(readonly, cenfunc="mean", copy=copy)
        assert actual.flags.writeable == expected.flags.writeable
        assert actual.hardmask == expected.hardmask
        assert np.shares_memory(actual.mask, readonly) == np.shares_memory(expected.mask, readonly)


def test_native_build_metadata_and_argument_failures():
    from rastropy import _native

    info = _native.build_info()
    from rastropy import __version__

    assert info["crate_version"] == __version__
    assert isinstance(info["debug_assertions"], bool)
    assert info["kernel_threads"] == 1
    assert info["lens_ensemble_default_workers"] == 1
    assert info["lens_ensemble_max_workers"] == 8
    assert "lens ensembles" in info["threading"]
    assert info["fast_math"] is False
    assert info["opt_level"] in {"0", "1", "2", "3", "s", "z"}
    nodes = np.array([0.0])
    weights = np.array([2.0])
    for z, om0, w0, roots, wgts in [
        (np.array([np.nan]), 0.3, -1.0, nodes, weights),
        (np.array([-1.0]), 0.3, -1.0, nodes, weights),
        (np.array([21.0]), 0.3, -1.0, nodes, weights),
        (np.array([1.0]), -0.3, -1.0, nodes, weights),
        (np.array([1.0]), 0.3, np.inf, nodes, weights),
        (np.array([1.0]), 0.3, -1.0, np.array([]), np.array([])),
        (np.array([1.0]), 0.3, -1.0, nodes, np.array([0.0])),
        (np.array([1.0]), 0.3, -1.0, np.array([2.0]), weights),
    ]:
        with pytest.raises(ValueError):
            _native.wcdm_integrals(z, om0, w0, roots, wgts)
    with pytest.raises(ValueError):
        _native.wcdm_interval_integrals(np.zeros(2), np.zeros(1), 0.3, -1.0, nodes, weights)
    for data in [np.array([]), np.array([np.nan]), np.array([1e100])]:
        with pytest.raises(ValueError):
            _native.median_absolute_deviation(data)
    for low, high, count in [(-1.0, 3.0, 5), (3.0, 0.0, 5), (np.inf, 3.0, 5), (3.0, 3.0, 0)]:
        with pytest.raises(ValueError):
            _native.sigma_clip_mean(np.arange(300.0), low, high, count)


@pytest.mark.parametrize(
    "shape,axis",
    [
        ((129, 256), 0),
        ((129, 256), 1),
        ((129, 256), -1),
        ((4, 128, 65), 1),
        ((4, 128, 65), 2),
        ((4, 128, 65), -2),
        ((1024,), 0),
        ((1024,), -1),
    ],
)
@pytest.mark.parametrize("name", ["median_absolute_deviation", "mad_std"])
def test_axis_mad_native_exact_values_shape_and_immutability(shape, axis, name):
    data = np.random.default_rng(220).normal(size=shape)
    original = data.copy()
    with capture_dispatch() as events:
        actual = getattr(stats, name)(data, axis=axis)
    expected = getattr(reference, name)(data, axis=axis)
    assert type(actual) is type(expected)
    assert actual.dtype == expected.dtype
    assert actual.shape == expected.shape
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(data, original)
    assert sum(count for (_, backend, _), count in events.items() if backend == "rust") == 1


@pytest.mark.parametrize("axis", [(), (0, 1), (1,), 3, -4, np.int64(1), True])
def test_axis_mad_unsupported_axis_failures_or_fallback(axis):
    data = np.random.default_rng(220).normal(size=(128, 256))
    try:
        expected = reference.mad_std(data, axis=axis)
    except Exception as expected_error:
        with pytest.raises(type(expected_error)) as actual_error:
            stats.mad_std(data, axis=axis)
        assert str(actual_error.value) == str(expected_error)
    else:
        with capture_dispatch() as events:
            actual = stats.mad_std(data, axis=axis)
        np.testing.assert_array_equal(actual, expected)
        assert all(backend == "astropy" for _, backend, _ in events)


@pytest.mark.parametrize("center", ["mean", "median"])
@pytest.mark.parametrize("spread", ["std", "mad_std"])
@pytest.mark.parametrize("masked", [True, False])
@pytest.mark.parametrize("iterations", [1, 3, None])
def test_native_default_and_robust_clip_reducers(center, spread, masked, iterations):
    data = np.random.default_rng(12).lognormal(mean=-0.5, sigma=0.75, size=2001)
    data[::71] += 20
    with capture_dispatch() as events:
        compare_clip(
            data,
            cenfunc=center,
            stdfunc=spread,
            maxiters=iterations,
            masked=masked,
            return_bounds=True,
        )
    assert sum(count for (_, backend, _), count in events.items() if backend == "rust") == 1


@given(st.integers(0, 2**32 - 1), st.integers(256, 8192), st.sampled_from(["std", "mad_std"]))
@settings(max_examples=45, deadline=None)
def test_default_median_clip_randomized_exact_masks(seed, size, spread):
    data = np.random.default_rng(seed).normal(size=size)
    data[::53] += 17
    compare_clip(data, stdfunc=spread, return_bounds=True)


def test_median_clip_variance_about_mean_not_selected_median():
    data = np.random.default_rng(321).exponential(size=1000)
    # A deliberately skew population makes using median rather than mean for
    # the standard-deviation center observably wrong.
    assert abs(np.mean(data) - np.median(data)) > 0.2
    compare_clip(data, maxiters=1, return_bounds=True)


def compare_summary(data, **kwargs):
    original = data.copy()
    results = []
    for implementation in (reference.sigma_clipped_stats, stats.sigma_clipped_stats):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                result = implementation(data, **kwargs)
            except Exception as error:
                results.append((error, caught))
            else:
                results.append((result, caught))
    expected, expected_warnings = results[0]
    actual, actual_warnings = results[1]
    assert [(type(w.message), str(w.message)) for w in actual_warnings] == [
        (type(w.message), str(w.message)) for w in expected_warnings
    ]
    if isinstance(expected, Exception):
        assert type(actual) is type(expected)
        assert str(actual) == str(expected)
    else:
        assert type(actual) is type(expected)
        for a, e in zip(actual, expected, strict=True):
            assert type(a) is type(e)
            if np.ma.is_masked(e):
                assert np.ma.is_masked(a)
            else:
                np.testing.assert_allclose(a, e, rtol=2e-12, atol=2e-12, equal_nan=True)
    np.testing.assert_array_equal(data, original)


@pytest.mark.parametrize("center", ["median", "mean"])
@pytest.mark.parametrize("spread", ["std", "mad_std"])
@pytest.mark.parametrize("ddof", [0, 1, 5, 3000, -1, 0.5])
def test_sigma_clipped_stats_parameters_and_failures(center, spread, ddof):
    data = np.random.default_rng(771).normal(loc=200, scale=12, size=2000)
    data[::31] += 70
    compare_summary(data, cenfunc=center, stdfunc=spread, std_ddof=ddof)


def test_sigma_clipped_stats_default_dispatch_and_backend_control(monkeypatch):
    data = np.random.default_rng(555).normal(size=5000)
    data[::21] = 12.0
    with capture_dispatch() as events:
        compare_summary(data)
    assert sum(count for (_, backend, _), count in events.items() if backend == "rust") == 1
    monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    with capture_dispatch() as events:
        compare_summary(data)
    assert all(backend == "astropy" for _, backend, _ in events)


@pytest.mark.parametrize(
    "data",
    [
        np.array([]),
        np.ones(512),
        np.zeros(512),
        np.full(512, np.nan),
        np.array([np.nan, np.inf, -np.inf, 0.0, 1.0, 2.0]),
        np.ma.masked_all(512),
        np.ma.array(np.arange(512.0), mask=np.arange(512) % 2 == 0),
        np.arange(512.0, dtype="float32"),
        np.arange(1024.0)[::2],
        np.full(512, 1e200),
    ],
)
def test_sigma_clipped_stats_adversarial_inputs(data):
    compare_summary(data)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"mask": np.arange(512) % 2 == 0},
        {"mask_value": 0},
        {"mask": np.ones(512, dtype=bool)},
        {"cenfunc": np.nanmean},
        {"stdfunc": "not-a-function"},
        {"cenfunc": "not-a-function"},
        {"grow": 1},
        {"axis": 0},
        {"axis": (0,)},
        {"axis": 2},
        {"maxiters": 0},
        {"maxiters": -1},
        {"sigma": -0.5},
    ],
)
def test_sigma_clipped_stats_fallback_options_and_failures(kwargs):
    data = np.random.default_rng(123).normal(size=512)
    data[::17] = 0.0
    compare_summary(data, **kwargs)


def test_native_axis_mad_invalid_dimensions():
    from rastropy import _native

    for outer, length, inner in [
        (1, 0, 1),
        (1, 2, 1),
        (0, 3, 1),
        (int(np.iinfo(np.uintp).max), 3, 1),
    ]:
        with pytest.raises(ValueError):
            _native.median_absolute_deviation_axis(np.arange(3.0), outer, length, inner)


def test_summary_signed_zero_median_matches_numpy_selected_slice_mean():
    data = np.concatenate(
        [
            np.full(101, -0.0),
            np.zeros(100),
            np.ones(60),
            np.full(60, -1.0),
        ]
    )
    np.random.default_rng(0).shuffle(data)
    expected = reference.sigma_clipped_stats(data)
    actual = stats.sigma_clipped_stats(data)
    for a, e in zip(actual, expected, strict=True):
        assert a == e
        assert np.signbit(a) == np.signbit(e)


def test_summary_signed_underflow_of_median_is_preserved():
    tiny = np.nextafter(0.0, 1.0)
    data = np.concatenate(
        [
            np.full(101, -tiny),
            np.full(101, -0.0),
            np.ones(60),
            np.full(60, -1.0),
        ]
    )
    np.random.default_rng(0).shuffle(data)
    expected = reference.sigma_clipped_stats(data)
    actual = stats.sigma_clipped_stats(data)
    for a, e in zip(actual, expected, strict=True):
        np.testing.assert_allclose(a, e, rtol=2e-12, atol=2e-12)
        assert np.signbit(a) == np.signbit(e)


@pytest.mark.parametrize("dtype", [">f8", "<f8"])
@pytest.mark.parametrize("center", ["mean", "median"])
@pytest.mark.parametrize("spread", ["std", "mad_std"])
@pytest.mark.parametrize("masked", [True, False])
@pytest.mark.parametrize("copy", [True, False])
def test_fits_endian_clipping_dtype_copy_and_original_bytes(dtype, center, spread, masked, copy):
    data = np.random.default_rng(12).lognormal(mean=-0.5, sigma=0.75, size=2001).astype(dtype)
    data[::71] += 20
    original_bytes = data.tobytes()
    original_dtype = data.dtype
    with capture_dispatch() as events:
        actual = compare_clip(
            data,
            cenfunc=center,
            stdfunc=spread,
            masked=masked,
            copy=copy,
            return_bounds=True,
        )
    assert actual.dtype == original_dtype
    assert data.dtype == original_dtype and data.tobytes() == original_bytes
    assert sum(count for (_, backend, _), count in events.items() if backend == "rust") == 1


@pytest.mark.parametrize("dtype", [">f8", "<f8"])
@pytest.mark.parametrize("name", ["median_absolute_deviation", "mad_std"])
@pytest.mark.parametrize("axis", [None, 0, 1, -1])
def test_fits_endian_global_axis_mad_exact_and_no_mutation(dtype, name, axis):
    data = np.random.default_rng(222).normal(size=(129, 256)).astype(dtype)
    original_bytes = data.tobytes()
    with capture_dispatch() as events:
        actual = getattr(stats, name)(data, axis=axis)
    expected = getattr(reference, name)(data, axis=axis)
    assert type(actual) is type(expected)
    assert actual.dtype == expected.dtype == np.dtype(np.float64)
    np.testing.assert_array_equal(actual, expected)
    assert data.tobytes() == original_bytes
    backend = (
        "astropy"
        if axis is None and (not data.dtype.isnative or not _mad_status174._SOURCE_READY)
        else "rust"
    )
    assert events == {
        (
            "stats." + name,
            backend,
            "unsupported domain or disabled" if backend == "astropy" else "",
        ): 1
    }


@pytest.mark.parametrize("dtype", [">f8", "<f8"])
@pytest.mark.parametrize("center", ["mean", "median"])
@pytest.mark.parametrize("spread", ["std", "mad_std"])
@pytest.mark.parametrize("ddof", [0, 1])
def test_fits_endian_sigma_clipped_stats(dtype, center, spread, ddof):
    data = np.random.default_rng(12).lognormal(mean=-0.5, sigma=0.75, size=2001).astype(dtype)
    data[::71] += 20
    original_bytes = data.tobytes()
    with capture_dispatch() as events:
        compare_summary(data, cenfunc=center, stdfunc=spread, std_ddof=ddof)
    assert data.tobytes() == original_bytes
    assert sum(count for (_, backend, _), count in events.items() if backend == "rust") == 1


@pytest.mark.parametrize("dtype", [">f8", "<f8"])
@pytest.mark.parametrize("readonly", [False, True])
def test_fits_endian_readonly_and_unaligned_inputs_are_normalized(dtype, readonly):
    # A valid NumPy array need not be aligned for Rust f64 slices. NumPy handles
    # its reads safely; the wrapper must snapshot into aligned native-endian data.
    data = np.ndarray((1024,), dtype=dtype, buffer=bytearray(1024 * 8 + 1), offset=1)
    data[:] = np.random.default_rng(48).normal(size=1024)
    data[::27] += 12
    assert not data.flags.aligned
    data.flags.writeable = not readonly
    original_bytes = data.tobytes()
    with capture_dispatch() as events:
        compare_clip(data, return_bounds=True, copy=False)
        compare_summary(data)
        np.testing.assert_array_equal(stats.mad_std(data), reference.mad_std(data))
    assert data.tobytes() == original_bytes
    assert data.flags.writeable == (not readonly)
    # Clipping/summary normalization is unchanged; strict global MAD delegates.
    assert sum(count for (_, backend, _), count in events.items() if backend == "rust") == 2
    assert events[("stats.mad_std", "astropy", "unsupported domain or disabled")] == 1


@pytest.mark.parametrize("dtype", [">f8", "<f8"])
def test_fits_endian_exceptional_and_masked_fallbacks(dtype):
    data = np.random.default_rng(81).normal(size=1024).astype(dtype)
    data[::41] = np.nan
    compare_clip(data, return_bounds=True)
    compare_summary(data)
    masked = np.ma.masked_invalid(data)
    compare_clip(masked, return_bounds=True)
    compare_summary(masked)


@pytest.mark.parametrize("dtype", [">f8", "<f8"])
def test_fits_endian_iterative_membership_expansion_fallback(dtype):
    # For this population, final-bound membership includes a previously removed
    # sample in mean/MAD clipping. The guard delegates accumulated-state rules.
    data = np.random.default_rng(451).normal(loc=100, scale=3, size=2001).astype(dtype)
    data[::71] += 50
    with capture_dispatch() as events:
        compare_clip(data, cenfunc="mean", stdfunc="mad_std", return_bounds=True)
        compare_summary(data, cenfunc="mean", stdfunc="mad_std")
    assert all(backend == "astropy" for _, backend, _ in events)
