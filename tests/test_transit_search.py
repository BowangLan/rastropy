"""Differential checks against the installed Astropy C implementation."""

from concurrent.futures import ThreadPoolExecutor
from contextvars import Context

import astropy.units as u
import numpy as np
import pytest
from astropy.time import Time
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy as r


def model(n=513, *, weighted=True, absolute=False, flat=False):
    rng = np.random.default_rng(234)
    t = np.sort(rng.uniform(0, 45, n))
    y = np.ones(n)
    if not flat:
        y += rng.normal(0, 0.001, n)
        y[t % 2.125 < 0.13] -= 0.025
    dy = rng.uniform(0.001, 0.002, n) if weighted else None
    if absolute:
        t = Time(2455000 + t, format="jd", scale="tdb")
        y *= u.electron
        if dy is not None:
            dy *= u.electron
    return BoxLeastSquares(t, y, dy)


def exact(a, b):
    assert type(a) is type(b)
    if isinstance(a, Time):
        assert (a.scale, a.format) == (b.scale, b.format)
        exact(a.jd1, b.jd1)
        exact(a.jd2, b.jd2)
    elif isinstance(a, np.ndarray):
        assert getattr(a, "unit", None) == getattr(b, "unit", None)
        assert (a.dtype, a.shape, a.strides) == (b.dtype, b.shape, b.strides)
        assert a.flags.num == b.flags.num and type(a.base) is type(b.base)
        assert np.asarray(a).tobytes() == np.asarray(b).tobytes()
    else:
        assert a == b


def compare(a, b):
    assert type(a) is type(b) and list(a) == list(b)
    for name in a:
        exact(a[name], b[name])


@pytest.mark.parametrize("oversample", [1, 3, 10, 64])
@pytest.mark.parametrize("weighted,absolute", [(True, False), (False, True), (True, True)])
@pytest.mark.parametrize("n", [32, 513, 1027])
@pytest.mark.parametrize("objective", ["likelihood", "snr"])
def test_grid(n, weighted, absolute, oversample, objective):
    obj = model(n, weighted=weighted, absolute=absolute)
    p = np.r_[np.linspace(1, 8, 33), 2.125, 2.125, 1.0000000000000002]
    d = np.array([0.1, 0.25, 0.125, 0.375])
    if absolute:
        p *= u.day
        d *= u.day
    before = [np.asarray(a).tobytes() for a in (p, d, obj.y, obj._trel)]
    reference = obj.power(p, d, oversample=oversample, objective=objective)
    with r.accelerate_transit_search() as scope:
        candidate = obj.power(p, d, oversample=oversample, objective=objective)
    assert scope.restored and scope.accepted == 1
    compare(reference, candidate)
    assert before == [np.asarray(a).tobytes() for a in (p, d, obj.y, obj._trel)]
    assert not np.shares_memory(candidate.power, candidate.log_likelihood)


@pytest.mark.parametrize("n", [31, 32, 33, 34, 35, 1024])
@pytest.mark.parametrize("periods", [7, 8, 9])
@pytest.mark.parametrize("objective", ["likelihood", "snr"])
def test_exact_boundaries_first_tie_and_fallback(n, periods, objective):
    x = np.arange(n) / 16
    obj = BoxLeastSquares(x, np.ones(n))
    p = np.resize([1.0, np.nextafter(1.0, 0.0), np.nextafter(1.0, 2.0), 2.0], periods)
    d = np.array([0.125, 0.25, 0.125])
    reference = obj.power(p, d, objective=objective)
    with r.accelerate_transit_search() as scope:
        candidate = obj.power(p, d, objective=objective)
    compare(reference, candidate)
    assert scope.accepted == int(n >= 32 and periods >= 8)
    assert np.all(candidate.duration == d[0])


@pytest.mark.parametrize(
    "kwargs",
    [
        {"oversample": 0},
        {"objective": "bad"},
        {"method": "bad"},
        {"oversample": None},
    ],
)
def test_original_errors_and_restoration(kwargs):
    obj = model()
    original = methods.bls_impl
    args = (np.linspace(1, 2, 10), 0.2)
    with pytest.raises((TypeError, ValueError)) as ref:
        obj.power(*args, **kwargs)
    with pytest.raises(type(ref.value)) as candidate, r.accelerate_transit_search() as scope:
        obj.power(*args, **kwargs)
    assert ref.value.args == candidate.value.args
    assert scope.restored and methods.bls_impl is original


def test_prebound_methods_context_thread_and_policy(monkeypatch):
    power = model().power
    args = (np.linspace(1, 5, 17), 0.125)
    reference = power(*args)
    original = methods.bls_impl
    with r.accelerate_transit_search() as scope, r.capture_dispatch() as calls:
        compare(reference, power(*args))
        with r.use_backend("astropy"):
            compare(reference, power(*args))
        compare(reference, Context().run(power, *args))
        with ThreadPoolExecutor(max_workers=1) as executor:
            compare(reference, executor.submit(power, *args).result())
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        compare(reference, power(*args))
        assert scope.accepted == 1 and scope.declined == 2
        assert sum(calls.values()) == 3
        with pytest.raises(RuntimeError):
            with r.accelerate_transit_search():
                pass
        with pytest.raises(ValueError):
            Context().run(scope.__exit__, None, None, None)
    assert scope.restored and methods.bls_impl is original
    with pytest.raises(RuntimeError):
        with scope:
            pass


@pytest.mark.parametrize(
    "kwargs", [{"oversample": 65}, {"method": "slow"}, {"method": "slow", "objective": "snr"}]
)
def test_reference_paths(kwargs):
    obj = model(99)
    args = (np.linspace(1, 2, 9), 0.2)
    ref = obj.power(*args, **kwargs)
    with r.accelerate_transit_search() as scope:
        compare(ref, obj.power(*args, **kwargs))
    assert scope.accepted == 0


def test_foreign_binding_never_overwritten(monkeypatch):
    original = methods.bls_impl
    with monkeypatch.context() as patch:
        patch.setattr(methods, "bls_impl", None)
        with pytest.raises(RuntimeError, match="binding"):
            with r.accelerate_transit_search():
                pass
        assert methods.bls_impl is None
    try:
        with pytest.raises(RuntimeError, match="overwrite"):
            with r.accelerate_transit_search():
                methods.bls_impl = None
        assert methods.bls_impl is None
    finally:
        methods.bls_impl = original


def test_period_one_ulp_above_duration_overlaps_phase_padding():
    # With oversample=3, p / (duration / 3) rounds to exactly 3. The last
    # padding read sees the first write. A bulk memmove changes the peak.
    rng = np.random.default_rng(1141)
    t = np.r_[0.0, rng.uniform(0, 1, 33)]
    y = rng.normal(size=len(t))
    w = rng.uniform(0.5, 4.0, len(t))
    d = np.array([0.007])
    p = np.full(8, np.nextafter(d[0], np.inf))
    assert p[0] / (d[0] / 3) == 3
    reference = methods.bls_impl(t, y, w, p, d, 3, True)
    with r.accelerate_transit_search() as scope:
        result = methods.bls_impl(t, y, w, p, d, 3, True)
    assert scope.accepted == 1
    for a, b in zip(reference, result, strict=True):
        exact(a, b)


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("likelihood", [True, False])
def test_unsorted_weighted_grid_matches_all_seven_reference_arrays(seed, likelihood):
    rng = np.random.default_rng(seed)
    n = 129 + seed
    t = np.r_[0.0, rng.uniform(0, 300, n - 1)]
    rng.shuffle(t)
    y = rng.normal(0, 0.02, n)
    w = 10.0 ** rng.uniform(-1.0, 3.0, n)
    d = rng.uniform(0.03, 0.32, 6)
    p = np.r_[rng.uniform(0.4, 40, 10), np.nextafter(max(d), np.inf)]
    args = (t, y, w, p, d, 1 + seed, likelihood)
    expected = methods.bls_impl(*args)
    with r.accelerate_transit_search() as scope:
        actual = methods.bls_impl(*args)
    assert scope.accepted == 1
    for a, b in zip(expected, actual, strict=True):
        exact(a, b)


def test_unsupported_prepared_input_declines_without_mutation():
    from rastropy import _native

    t = np.arange(64, dtype=np.float64)
    y = np.linspace(-1, 1, 64)
    w = np.ones_like(t)
    p = np.linspace(1, 3, 8)
    d = np.array([0.125])
    for which, value in [
        (0, t + 1),
        (1, y[:-1]),
        (2, np.zeros_like(w)),
        (2, np.full_like(w, np.nan)),
        (3, np.full_like(p, np.inf)),
        (4, np.array([0.0])),
        (4, np.array([0.000001])),
        (5, 0),
    ]:
        args = [t, y, w, p, d, 10]
        args[which] = value
        before = [a.tobytes() for a in args[:5]]
        assert _native.bls_likelihood(*args) is None
        assert before == [a.tobytes() for a in args[:5]]


def test_generated_search_fixture_and_cost_guard():
    from benchmarks.run import _estimate, assert_parity
    from benchmarks.workloads import build

    case = build("transit_search", "smoke")
    with r.capture_dispatch() as reference_calls:
        ref = case.reference()
    assert not reference_calls
    with r.capture_dispatch() as calls:
        actual = case.candidate()
    assert_parity(actual, ref, 0, 0)
    assert calls[("BoxLeastSquares.power", "rust", "fast likelihood grid")] == 1
    assert len(actual["period"]) == case.fixture_metadata["trial_periods"]
    assert case.fixture_metadata["sample_period_pairs"] == 2000 * 32
    assert not _estimate("transit_search", "medium")[1]
    assert _estimate("transit_search", "large")[1]
    assert _estimate("transit_search", "super")[1]


@pytest.mark.parametrize("objective", ["likelihood", "snr"])
def test_large_period_grid(objective):
    obj = model(32, absolute=True)
    # A duplicate winner at the boundary and a final single-period Rust call.
    p = np.full(100_001, 1.0) * u.day
    d = [0.125, 0.25] * u.day
    reference = obj.power(p, d, objective=objective, oversample=1)
    with r.accelerate_transit_search(workers=2) as scope, r.capture_dispatch() as calls:
        candidate = obj.power(p, d, objective=objective, oversample=1)
    compare(reference, candidate)
    assert np.argmax(candidate.power) == 0
    assert not np.shares_memory(candidate.power, candidate.log_likelihood)
    assert (scope.accepted, scope.declined, scope.restored) == (1, 0, True)
    assert scope.last_workers in (1, 2)
    assert sum(calls.values()) == 1


def test_late_block_decline_returns_whole_reference(monkeypatch):
    from rastropy import _bls_scope

    monkeypatch.setattr(_bls_scope, "_CHUNK", 8)
    obj = model(64)
    # Only the last period exceeds the one-million-bin native limit.
    periods = np.r_[np.linspace(1, 2, 16), 12501.0]
    durations = [0.125, 0.25]
    reference = obj.power(periods, durations)
    with r.accelerate_transit_search() as scope, r.capture_dispatch() as calls:
        candidate = obj.power(periods, durations)
    compare(reference, candidate)
    assert (scope.accepted, scope.declined, scope.last_workers) == (0, 1, 0)
    assert sum(calls.values()) == 1
