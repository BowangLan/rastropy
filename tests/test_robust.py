"""Reference-oracle tests for biweight estimators and Bayesian event partitions."""

import warnings

import numpy as np
import pytest
from astropy import stats as reference
from hypothesis import given, settings
from hypothesis import strategies as st

from rastropy import capture_dispatch, stats, use_backend

BIWEIGHTS = ["biweight_location", "biweight_midvariance", "biweight_scale"]


def outcome(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = call()
        except Exception as error:
            value = error
    return value, [(type(item.message), str(item.message)) for item in caught]


def compare_biweight(name, data, **kwargs):
    before = data.copy() if hasattr(data, "copy") else list(data)
    expected, wa = outcome(lambda: getattr(reference, name)(data, **kwargs))
    actual, wb = outcome(lambda: getattr(stats, name)(data, **kwargs))
    assert wa == wb
    assert type(actual) is type(expected)
    if isinstance(expected, Exception):
        assert str(actual) == str(expected)
    else:
        if np.ma.isMaskedArray(expected):
            np.testing.assert_array_equal(np.ma.getmaskarray(actual), np.ma.getmaskarray(expected))
            np.testing.assert_allclose(
                np.ma.filled(actual, np.nan),
                np.ma.filled(expected, np.nan),
                rtol=2e-12,
                atol=2e-12,
                equal_nan=True,
            )
        else:
            np.testing.assert_allclose(actual, expected, rtol=2e-12, atol=2e-12, equal_nan=True)
        if np.asarray(expected).shape == () and not np.ma.is_masked(expected):
            assert np.signbit(actual) == np.signbit(expected)
    np.testing.assert_array_equal(data, before)


@pytest.mark.parametrize("name", BIWEIGHTS)
@pytest.mark.parametrize("dtype", ["float64", ">f8", "<f8"])
@pytest.mark.parametrize("shape", [(4001,), (40, 100)])
def test_biweight_native_shape_byteorder_and_mutation(name, dtype, shape):
    data = np.random.default_rng(541).normal(loc=100, scale=3, size=shape).astype(dtype)
    data.flat[::71] += 40
    original = data.tobytes()
    with capture_dispatch() as events:
        compare_biweight(name, data)
    assert data.tobytes() == original
    assert sum(count for (_, backend, _), count in events.items() if backend == "rust") == 1


@pytest.mark.parametrize("name", BIWEIGHTS)
@pytest.mark.parametrize("c", [1.5, 4.0, 6.0, 9.0, 15.0])
@pytest.mark.parametrize("initial", [None, np.float64(100.0)])
def test_biweight_tuning_and_initial_estimate(name, c, initial):
    data = np.random.default_rng(654).normal(100, 3, 1001)
    compare_biweight(name, data, c=c, M=initial)


@pytest.mark.parametrize("name", BIWEIGHTS)
@pytest.mark.parametrize(
    "data",
    [
        np.zeros(300),
        np.full(300, -0.0),
        np.ones(300),
        np.full(300, 1e50),
        np.tile([-1.0, 0.0, 1.0], 100),
        np.full(300, np.nextafter(0.0, 1.0)),
    ],
)
def test_biweight_zero_mad_cutoff_and_subnormal(name, data):
    compare_biweight(name, data, c=1.0)


@pytest.mark.parametrize("name", BIWEIGHTS)
@pytest.mark.parametrize("initial", [0.0, 1, np.float64(0.0), np.array(0.0), np.array([0.0])])
def test_reference_initial_estimate_type_and_specified_failures(name, initial):
    compare_biweight(name, np.arange(300.0), M=initial)
    compare_biweight(name, np.zeros(300), M=initial)


@pytest.mark.parametrize("name", ["biweight_midvariance", "biweight_scale"])
@pytest.mark.parametrize("modify", [True, False])
def test_modified_sample_size_native(name, modify):
    data = np.random.default_rng(14).normal(size=1001)
    data[::17] += 40
    with capture_dispatch() as events:
        compare_biweight(name, data, modify_sample_size=modify)
    assert any(backend == "rust" for _, backend, _ in events)


@given(st.integers(0, 2**32 - 1), st.floats(1.5, 15.0, allow_nan=False), st.sampled_from(BIWEIGHTS))
@settings(max_examples=45, deadline=None)
def test_biweight_randomized(seed, c, name):
    data = np.random.default_rng(seed).normal(size=1025)
    data[::47] *= 30
    compare_biweight(name, data, c=c)


@pytest.mark.parametrize("name", BIWEIGHTS)
@pytest.mark.parametrize(
    "data",
    [
        [],
        np.array([]),
        np.array([1.0]),
        np.arange(300, dtype="float32"),
        np.arange(300),
        np.arange(600.0)[::2],
        np.array([np.nan, np.inf, -np.inf, 0.0, 1.0]),
        np.ma.array(np.arange(300.0), mask=np.arange(300) % 3 == 0),
        np.full(300, np.nan),
        np.ma.masked_all(300),
        np.linspace(-1.0, 1.0, 300) * 1e200,
    ],
)
def test_biweight_reference_fallbacks(name, data):
    for ignore in [False, True]:
        compare_biweight(name, data, ignore_nan=ignore)


@pytest.mark.parametrize("name", BIWEIGHTS)
@pytest.mark.parametrize(
    "kwargs",
    [
        {"axis": 0},
        {"axis": (0, 1)},
        {"axis": 4},
        {"c": 0.0},
        {"c": -3.0},
        {"c": np.inf},
        {"c": np.longdouble(6.0)},
        {"M": 1e200},
        {"M": np.nan},
    ],
)
def test_biweight_unsupported_options_and_failures(name, kwargs):
    compare_biweight(name, np.arange(400.0).reshape(20, 20), **kwargs)


def test_biweight_unaligned_readonly_and_backend_control():
    data = np.ndarray((512,), dtype="f8", buffer=bytearray(4097), offset=1)
    data[:] = np.random.default_rng(9).normal(size=512)
    data.flags.writeable = False
    for name in BIWEIGHTS:
        compare_biweight(name, data)
        with use_backend("astropy"), capture_dispatch() as events:
            compare_biweight(name, data)
        assert all(backend == "astropy" for _, backend, _ in events)


def compare_blocks(t, x=None, sigma=None, fitness="events", **kwargs):
    # Events validation can add zeros in place to x. Compare separate arrays
    # including their resulting bytes/signs rather than assuming immutability.
    ta = t.copy() if hasattr(t, "copy") else t
    tb = t.copy() if hasattr(t, "copy") else t
    xa = x.copy() if hasattr(x, "copy") else x
    xb = x.copy() if hasattr(x, "copy") else x
    if isinstance(x, np.ndarray) and not x.flags.writeable:
        xa.flags.writeable = xb.flags.writeable = False
    expected, wa = outcome(
        lambda: reference.bayesian_blocks(ta, x=xa, sigma=sigma, fitness=fitness, **kwargs)
    )
    actual, wb = outcome(
        lambda: stats.bayesian_blocks(tb, x=xb, sigma=sigma, fitness=fitness, **kwargs)
    )
    assert wa == wb
    assert type(actual) is type(expected)
    if isinstance(expected, Exception):
        assert str(actual) == str(expected)
    else:
        np.testing.assert_array_equal(actual, expected)
        assert actual.dtype == expected.dtype and actual.shape == expected.shape
        assert actual.tobytes() == expected.tobytes()
    np.testing.assert_array_equal(ta, tb)
    if isinstance(ta, np.ndarray):
        assert ta.tobytes() == tb.tobytes()
    if xa is not None:
        np.testing.assert_array_equal(xa, xb)
        if isinstance(xa, np.ndarray):
            assert xa.tobytes() == xb.tobytes()
    return actual


@pytest.mark.parametrize("dtype", ["float64", ">f8", "float32", "float16", "int64"])
@pytest.mark.parametrize("ordered", [True, False])
@pytest.mark.parametrize("counts", [False, True])
def test_native_event_blocks_sort_counts_dtype_and_state(dtype, ordered, counts):
    rng = np.random.default_rng(932)
    t = np.cumsum(rng.integers(1, 100, 128)).astype(dtype)
    x = rng.integers(0, 6, 128).astype("float64") if counts else None
    if not ordered:
        order = rng.permutation(t.size)
        t = t[order]
        x = x[order] if x is not None else None
    with capture_dispatch() as events:
        compare_blocks(t, x=x)
    assert sum(count for (_, backend, _), count in events.items() if backend == "rust") == 1


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"p0": 0.01},
        {"gamma": 0.05},
        {"ncp_prior": 4.0},
        {"p0": 0.99, "gamma": 0.1, "ncp_prior": 5.0},
        {"p0": None, "gamma": 0.1},
    ],
)
def test_event_prior_precedence_and_native_dispatch(kwargs):
    t = np.random.default_rng(35).exponential(size=160).cumsum()
    with capture_dispatch() as events:
        compare_blocks(t, **kwargs)
    assert any(backend == "rust" for _, backend, _ in events)


def test_event_duplicate_aggregation_and_small_unique_fallback():
    t = np.repeat(np.arange(64.0), np.arange(64) % 5 + 1)
    with capture_dispatch() as events:
        compare_blocks(t)
    assert any(backend == "rust" for _, backend, _ in events)
    compare_blocks(np.tile(np.arange(8.0), 32))
    compare_blocks(t, x=np.ones(t.size))


@given(st.integers(0, 2**32 - 1), st.integers(32, 180), st.booleans())
@settings(max_examples=35, deadline=None)
def test_event_randomized_exact_edges(seed, size, counts):
    rng = np.random.default_rng(seed)
    t = np.cumsum(rng.exponential(size=size))
    x = rng.integers(0, 10, size).astype(float) if counts else None
    compare_blocks(t, x=x)


@pytest.mark.parametrize(
    "t",
    [
        [],
        np.array([]),
        np.array([1.0]),
        np.array([np.nan, 1.0]),
        np.array([np.inf, 1.0]),
        np.zeros((5, 5)),
        np.ones(64),
        np.linspace(1e100, 1.0000000000001e100, 64),
        np.arange(64.0) * 1e-200,
        np.ma.array(np.arange(64.0), mask=np.arange(64) % 4 == 0),
    ],
)
def test_event_boundaries_nonfinite_and_failures(t):
    compare_blocks(t)


@pytest.mark.parametrize(
    "x,sigma,kwargs",
    [
        (None, 1.0, {}),
        (np.ones(7), None, {}),
        (np.array(1.0), None, {}),
        (np.full(64, -0.1), None, {}),
        (np.full(64, 0.5), None, {}),
        (np.zeros(64), None, {"ncp_prior": 0.0}),
        (None, None, {"p0": 0.0}),
        (None, None, {"gamma": -1.0}),
        (None, None, {"p0": None}),
        (None, None, {"ncp_prior": np.nan}),
        (None, None, {"not_a_prior": 1.0}),
    ],
)
def test_event_invalid_counts_sigma_priors_and_ties(x, sigma, kwargs):
    compare_blocks(np.arange(64.0), x=x, sigma=sigma, **kwargs)


def test_event_custom_fitness_objects_and_backend_delegation():
    t = np.arange(64.0)
    for fitness in [reference.Events, reference.Events(p0=0.1), "measures", "unknown"]:
        compare_blocks(t, fitness=fitness)
    with use_backend("astropy"), capture_dispatch() as events:
        compare_blocks(t)
    assert all(backend == "astropy" for _, backend, _ in events)


def test_event_readonly_counts_and_signed_zero_mutation():
    t = np.arange(64.0)
    x = np.ones(64)
    x[::11] = -0.0
    compare_blocks(t, x=x)
    x.flags.writeable = False
    compare_blocks(t, x=x)


def test_native_robust_malformed_arguments():
    from rastropy import _native

    for data, c in [(np.array([]), 6.0), (np.array([np.nan]), 6.0), (np.ones(3), 0.0)]:
        with pytest.raises(ValueError):
            _native.biweight_estimate(data, c, None, False, False)
    with pytest.raises(ValueError):
        _native.bayesian_events(np.ones(3), np.ones(3), 4.0)
    with pytest.raises(ValueError):
        _native.bayesian_events(np.arange(4.0), np.ones(3) * 0.5, 4.0)


def test_every_event_partition_retains_reference_backtracking_boundary():
    # A zero change-point penalty often selects every cell. Astropy's finite
    # backtracking buffer has special observable behavior; native delegates it.
    t = np.random.default_rng(34).exponential(size=64).cumsum()
    with capture_dispatch() as events:
        compare_blocks(t, ncp_prior=0.0)
    assert all(backend == "astropy" for _, backend, _ in events)


@pytest.mark.parametrize("name", ["biweight_midvariance", "biweight_scale"])
def test_float32_initial_estimate_does_not_add_bound_cast_warning(name):
    compare_biweight(name, np.arange(512.0), M=np.float32(3.0))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"p0": np.float32(0.05)},
        {"gamma": np.float32(0.1)},
        {"ncp_prior": np.float32(4.5)},
    ],
)
def test_float32_prior_arithmetic_retains_reference_value(kwargs):
    compare_blocks(np.random.default_rng(71).exponential(size=64).cumsum(), **kwargs)


@pytest.mark.parametrize("policy", ["ignore", "warn", "raise"])
def test_biweight_numpy_underflow_policy_parity(policy):
    data = np.random.default_rng(19).normal(size=512) * 1e-170
    with np.errstate(under=policy):
        for name in BIWEIGHTS:
            compare_biweight(name, data)


def test_native_robust_unaligned_rejected_before_slice_borrow():
    from rastropy import _native

    values = np.ndarray((512,), dtype="f8", buffer=bytearray(4097), offset=1)
    values[:] = np.arange(512.0)
    with pytest.raises(ValueError, match="aligned"):
        _native.biweight_estimate(values, 6.0, None, False, False)
    lengths = np.arange(513.0, dtype="f8")[::-1].copy()
    with pytest.raises(ValueError, match="aligned"):
        _native.bayesian_events(lengths, values, 4.0)


def test_custom_fitness_state_transitions_are_delegated_once():
    class RecordingEvents(reference.Events):
        def __init__(self):
            super().__init__()
            self.calls = []

        def validate_input(self, *args, **kwargs):
            self.calls.append("validate")
            return super().validate_input(*args, **kwargs)

        def fit(self, *args, **kwargs):
            self.calls.append("fit")
            return super().fit(*args, **kwargs)

    model = RecordingEvents()
    with capture_dispatch() as events:
        actual = stats.bayesian_blocks(np.arange(64.0), fitness=model)
    expected = reference.bayesian_blocks(np.arange(64.0))
    np.testing.assert_array_equal(actual, expected)
    assert model.calls == ["fit", "validate"]
    assert all(backend == "astropy" for _, backend, _ in events)


@pytest.mark.parametrize("errors", [{"divide": "raise"}, {"over": "raise"}, {"under": "warn"}])
def test_event_custom_numpy_error_policy_fallback(errors):
    with np.errstate(**errors), capture_dispatch() as events:
        compare_blocks(np.arange(64.0, dtype="float32"))
    assert all(backend == "astropy" for _, backend, _ in events)
