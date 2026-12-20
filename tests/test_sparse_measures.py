"""Differential and native admission tests for short, irregular time series."""

import math
import warnings

import numpy as np
import pytest
from astropy.stats import bayesian_blocks as reference
from astropy.stats.bayesian_blocks import PointMeasures

import rastropy as rt
from rastropy import _native
from rastropy.stats import bayesian_blocks as accelerated

ROUTE = "stats.bayesian_blocks", "rust", "measures"


def array_state(a):
    if type(a) is np.ndarray:
        return (
            type(a),
            a.dtype.str,
            a.shape,
            a.strides,
            a.flags.num,
            type(a.base),
            a.tobytes(),
        )
    return type(a), repr(a)


def observe(fn, curve, kw):
    ts, xs, errors = args = curve()
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            out = fn(ts, xs, errors, fitness="measures", **kw)
        except (TypeError, ValueError, IndexError, FloatingPointError) as err:
            answer = (type(err), str(err))
        else:
            answer = array_state(out)
            assert out.base is None and out.flags.writeable
            assert not any(np.shares_memory(out, a) for a in args if type(a) is np.ndarray)
    return answer, list(map(array_state, args)), [(w.category, str(w.message)) for w in log]


def compare(curve, *, rust=True, **kw):
    expected = observe(reference, curve, kw)
    before = PointMeasures.fit
    with rt.capture_dispatch() as trace:
        assert observe(accelerated, curve, kw) == expected
        with rt.accelerate_bayesian_blocks():
            assert observe(reference, curve, kw) == expected
    assert PointMeasures.fit is before
    assert trace[ROUTE] == 2 * int(rust)
    return expected


def visits(n, seed=702):
    rng = np.random.default_rng(seed)
    t = np.cumsum(rng.uniform(155.0, 205.0, n)) + 55000.0
    x = rng.normal(1.0, 0.08, n)
    x[::5] = -0.0
    sigma = rng.uniform(0.02, 0.2, n)
    return t, x, sigma


@pytest.mark.parametrize("n", [*range(2, 34), 63, 64, 127, 128, 255, 256, 257])
@pytest.mark.parametrize("kind", ["noise", "flare", "eclipse", "alternating"])
def test_short_light_curves_against_reference(n, kind):
    def curve():
        t, x, s = visits(n, n + 2026)
        if kind == "flare":
            x[n // 2] += 4.0
        elif kind == "eclipse":
            x[::3] -= 2.0
        elif kind == "alternating":
            x[:] = (-1.0) ** np.arange(n) * 1e9
        return t, x, s

    prior = 1.32 + 0.577 * math.log10(n)
    expected = compare(curve, ncp_prior=prior)
    t, x, s = curve()
    native = _native.bayesian_visits(t, x, s, prior)
    if n <= 256:
        assert array_state(native) == expected[0]
        assert list(map(array_state, (t, x, s))) == expected[1]
    else:
        assert native is None
        assert array_state(x) == array_state(curve()[1])


@pytest.mark.parametrize("n", [2, 3, 4, 7, 12, 18, 30, 31, 32, 33, 256])
def test_partition_tie_and_adjacent_floats(n):
    def curve():
        t = np.arange(n, dtype=float)
        t[0] = -0.0
        return t, (t >= n // 2).astype(float), np.ones_like(t)

    b = n - n // 2
    pivot = b * 0.5 - b * b / (2 * n)
    for value in [np.nextafter(pivot, 0.0), pivot, np.nextafter(pivot, np.inf)]:
        compare(curve, ncp_prior=value)


@pytest.mark.parametrize(
    "kw",
    [
        {},
        {"gamma": 1.0},
        {"gamma": np.float32(0.15)},
        {"p0": np.float32(0.05)},
        {"p0": 1.0},
        {"p0": 1e-25},
        {"ncp_prior": np.float64(2.5)},
        {"ncp_prior": 1, "p0": None, "gamma": -5.0},
        {"ncp_prior": 1000},
    ],
)
@pytest.mark.parametrize("n", [2, 3, 17, 31])
def test_short_prior_precedence(n, kw):
    compare(lambda: visits(n), **kw)


@pytest.mark.parametrize("n", [0, 1, 2, 4, 31, 32])
@pytest.mark.parametrize(
    "mode", ["reverse", "stride", "endian", "unit", "single", "scalar", "f32", "unaligned"]
)
def test_other_layouts_retain_astropy_preprocessing(n, mode):
    def curve():
        t, x, s = visits(n)
        if mode == "reverse":
            return t[::-1], x[::-1], s
        if mode == "stride":
            return tuple(np.repeat(a, 2)[::2] for a in (t, x, s))
        if mode == "endian":
            return tuple(a.astype(">f8") for a in (t, x, s))
        if mode == "single":
            return t, x, np.array([0.1])
        if mode == "unit":
            return t, x, None
        if mode == "scalar":
            return t, x, 0.1
        if mode == "f32":
            return t, x.astype("f4"), s.astype("f4")
        buf = np.empty(x.nbytes + 1, np.uint8)
        unaligned = buf[1:].view("f8")
        unaligned[:] = x
        return t, unaligned, s

    compare(curve, rust=n >= 2)


@pytest.mark.parametrize(
    "mode",
    [
        "duplicate",
        "nan",
        "infinity",
        "read-only",
        "overlap",
        "bad-size",
        "zero",
        "negative",
        "zero-stride",
        "alias-time",
        "huge-time",
        "huge-signal",
    ],
)
def test_rejected_visits_do_not_change_inputs_before_astropy_validation(mode):
    def curve():
        t, x, s = visits(18)
        if mode == "duplicate":
            t[-1] = t[-2]
        elif mode == "nan":
            x[-1] = np.nan
        elif mode == "infinity":
            s[-1] = np.inf
        elif mode == "read-only":
            x.flags.writeable = False
        elif mode == "overlap":
            x, s, t = x[:-1], x[1:], t[:-1]
        elif mode == "bad-size":
            s = s[:-2]
        elif mode == "zero":
            s[-1] = 0.0
        elif mode == "negative":
            s[-1] *= -1
        elif mode == "zero-stride":
            x = np.broadcast_to(x[:1], t.shape)
        elif mode == "alias-time":
            x = t
        elif mode == "huge-time":
            t[-1] = 1e101
        elif mode == "huge-signal":
            x[-1] = 1e13
        return t, x, s

    args = curve()
    before = list(map(array_state, args))
    assert _native.bayesian_visits(*args, 2.0) is None
    assert list(map(array_state, args)) == before
    compare(curve, rust=mode == "alias-time")


@pytest.mark.parametrize("prior", [-1.0, np.nan, np.inf, 1000.0001])
def test_native_prior_rejection_precedes_addition(prior):
    args = visits(17)
    before = list(map(array_state, args))
    assert _native.bayesian_visits(*args, prior) is None
    assert list(map(array_state, args)) == before


def test_storage_overlap_via_independent_buffers():
    import ctypes

    t, x, s = visits(18)
    shared = np.ctypeslib.as_array((ctypes.c_double * len(x)).from_address(x.ctypes.data))
    assert np.shares_memory(x, shared) and x.base is not shared.base
    shared[:] = s
    before = array_state(x)
    assert _native.bayesian_visits(t, x, shared, 1.0) is None
    assert array_state(x) == before


def test_native_guard_handles_changed_kernel(monkeypatch):
    args = visits(17)
    expected = reference(*args, fitness="measures")
    with rt.capture_dispatch() as trace, rt.accelerate_bayesian_blocks():
        monkeypatch.setattr(_native, "bayesian_visits", lambda *a: pytest.fail("stale"))
        assert array_state(accelerated(*args, fitness="measures")) == array_state(expected)
        assert array_state(reference(*args, fitness="measures")) == array_state(expected)
    assert not trace[ROUTE]


@pytest.mark.parametrize("n", range(2, 8))
def test_all_binary_curves_against_exact_partition_enumeration(n):
    """Independent optimum for 252 tiny light curves, accounting for the N-slot limit."""
    from fractions import Fraction
    from itertools import product

    times = np.arange(n, dtype=float)
    edges = np.r_[0.0, times[1:] - 0.5, n - 1.0]
    for raw in product([-1, 1], repeat=n):
        choices = []
        for mask in range(1 << (n - 1)):
            bounds = [0, *(i for i in range(1, n) if mask & (1 << (i - 1))), n]
            score = sum(
                Fraction(sum(raw[i:j]) ** 2, 2 * (j - i)) - Fraction(1, 8)
                for i, j in zip(bounds, bounds[1:])
            )
            # Astropy allocates N slots, then forces the first entry to zero.
            selected = bounds if len(bounds) <= n else [0, *bounds[2:]]
            choices.append((score, edges[selected].tobytes()))
        maximum = max(item[0] for item in choices)
        solutions = {values for score, values in choices if score == maximum}
        x = np.array(raw, float)
        result = _native.bayesian_visits(times, x, np.ones_like(x), 0.125)
        assert result.tobytes() in solutions
        assert (
            result.tobytes()
            == reference(times, x, np.ones_like(x), fitness="measures", ncp_prior=0.125).tobytes()
        )


@pytest.mark.parametrize("n", [2, 3, 17, 31, 32, 256])
@pytest.mark.parametrize("seed", range(5))
def test_extreme_exponents_and_cancellation(n, seed):
    def curve():
        rng = np.random.default_rng(31000 + n + seed * 1000)
        t = np.linspace(-1e100, 1e100, n)
        x = np.resize([1e12, -1e12, -0.0, np.nextafter(0.0, 1.0), 1e-250, 1e-145, 1.0], n)
        s = np.resize([1e-12, 1e12, 1e-4, 1.0, 1e5], n)
        rng.shuffle(x)
        rng.shuffle(s)
        return t, x, s

    expected = compare(curve, ncp_prior=1e-15)
    assert array_state(_native.bayesian_visits(*curve(), 1e-15)) == expected[0]
