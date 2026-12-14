"""Check independent period workers, objective selection and post-search behavior."""

import os

import astropy.units as u
import numpy as np
import pytest
from astropy.time import Time
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy as r
from benchmarks.run import _estimate, assert_parity
from benchmarks.workloads import build
from rastropy import _native


def exact(a, b):
    assert type(a) is type(b)
    if isinstance(a, Time):
        assert (a.format, a.scale, a.precision) == (b.format, b.scale, b.precision)
        exact(a.jd1, b.jd1)
        exact(a.jd2, b.jd2)
    elif isinstance(a, dict):
        assert list(a) == list(b)
        for key in a:
            exact(a[key], b[key])
    elif isinstance(a, tuple):
        for left, right in zip(a, b, strict=True):
            exact(left, right)
    elif isinstance(a, (np.ndarray, np.generic)):
        assert getattr(a, "unit", None) == getattr(b, "unit", None)
        assert (a.shape, a.strides, a.dtype, a.flags.num, type(a.base)) == (
            b.shape,
            b.strides,
            b.dtype,
            b.flags.num,
            type(b.base),
        )
        assert np.asarray(a).tobytes() == np.asarray(b).tobytes()
    else:
        assert a == b


@pytest.mark.parametrize("workers", [-1, 0, 9, True, False, 1.0, np.int64(2), "2"])
def test_invalid_limits_do_not_install_anything(workers):
    original = methods.bls_impl
    with pytest.raises(ValueError, match="workers"):
        r.accelerate_transit_search(workers=workers)
    assert methods.bls_impl is original


def series(n=24931):
    rng = np.random.default_rng(17823)
    t = np.sort(rng.uniform(0, 360, n))
    t[0] = 0
    dy = rng.uniform(0.0009, 0.002, n)
    flux = 1 + rng.normal(0, dy)
    flux[t % 3.25 < 0.125] -= 0.034
    flux[t % 2.0 < 0.45] -= 0.003
    return t, flux, dy


@pytest.mark.parametrize("objective", ["snr", "likelihood"])
@pytest.mark.parametrize("workers", [1, 2, 3, 8, None])
def test_parallel_search_absolute_time_and_followup(objective, workers):
    t, y, dy = series()
    model = BoxLeastSquares(
        Time(t + 2457000, format="jd", scale="tdb"), y * u.electron, dy * u.electron
    )
    periods = np.r_[np.linspace(16, 1, 41), 3.25, 3.25, 2.0, 5.125] * u.day
    durations = [0.125, 0.25, 0.45, 0.125] * u.day
    expected = model.power(periods, durations, objective=objective)
    original = methods.bls_impl
    with r.capture_dispatch() as log, r.accelerate_transit_search(workers=workers) as scope:
        actual = model.power(periods, durations, objective=objective)
        assert 1 <= scope.last_workers <= (workers or 8)
        assert scope.accepted == 1 and not scope.declined
    assert log == {("BoxLeastSquares.power", "rust", f"fast {objective} grid"): 1}
    assert scope.restored and methods.bls_impl is original
    exact(actual, expected)

    def analyze(result):
        k = np.argmax(result.power)
        p, d, t0 = result.period[k], result.duration[k], result.transit_time[k]
        return (
            model.transit_mask(model.t, p, d, t0),
            model.model(model.t, p, d, t0),
            model.compute_stats(p, d, t0),
        )

    exact(analyze(actual), analyze(expected))
    # Mutating the objective must not modify its duplicate result field.
    sibling = "depth_snr" if objective == "snr" else "log_likelihood"
    assert not np.shares_memory(actual.power, actual[sibling])
    actual.power.value[1] = np.nan
    exact(actual[sibling], expected[sibling])
    exact(model.power(periods, durations, objective=objective), expected)


@pytest.mark.parametrize("likelihood", [True, False])
def test_worker_controls_and_all_or_nothing_decline(likelihood, monkeypatch):
    t, y, dy = series(16000)
    w = dy**-2
    periods = np.linspace(1, 30, 65)
    args = (t, y - 1, w, periods, np.array([0.05, 0.125, 0.3]), 10, likelihood)
    expected = methods.bls_impl(*args)
    monkeypatch.setenv("OMP_NUM_THREADS", "1,3")
    monkeypatch.setenv("RAYON_NUM_THREADS", "3")
    with r.accelerate_transit_search() as scope:
        exact(methods.bls_impl(*args), expected)
        assert scope.last_workers == 1
    with r.accelerate_transit_search(workers=3) as scope:
        exact(methods.bls_impl(*args), expected)
        assert (
            1
            <= scope.last_workers
            <= min(3, len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else 3)
        )
        with r.use_backend("astropy"):
            exact(methods.bls_impl(*args), expected)
        assert scope.last_workers == 0
        assert scope.accepted == scope.declined == 1
    # A period equal to exactly one cadence aliases every sample to phase zero.
    # No output escapes if one worker lacks a valid window. Do not inspect
    # Astropy's unspecified fields for that period.
    periods[31] = 1.0
    assert _native.bls_likelihood(np.arange(len(t), dtype=float), *args[1:], 3, True) is None


@pytest.mark.parametrize("objective", ["snr", "likelihood"])
def test_benchmark_has_cost_guard_and_strict_dispatch(objective):
    name = "transit_search" + ("_snr" if objective == "snr" else "")
    case = build(name, "smoke")
    assert case.fixture_metadata["objective"] == objective
    assert case.fixture_metadata["workers"] == 1
    assert case.fixture_metadata["project_votes"] == 0
    assert_parity(case.candidate(), case.reference(), 0, 0)
    assert _estimate(name, "super")[1]
    with r.use_backend("astropy"), pytest.raises(RuntimeError, match="single-worker"):
        case.candidate()


@pytest.mark.parametrize("objective", ["snr", "likelihood"])
@pytest.mark.parametrize("has_dy", [True, False])
def test_autopower_uses_the_same_grid_and_leaves_the_model_intact(objective, has_dy):
    t, y, dy = series(3072)
    # Reversed strided inputs and a nonzero time origin exercise public preparation.
    model = BoxLeastSquares(t[::-2] + 42, y[::-2], dy[::-2] if has_dy else None)
    options = dict(
        minimum_period=1.1,
        maximum_period=9.3,
        frequency_factor=10000,
        objective=objective,
        oversample=7,
    )
    duration = np.array([0.125, 0.25, 0.325])
    snapshot = tuple(x.copy() if x is not None else None for x in (model.t, model.y, model.dy))
    expected = model.autopower(duration, **options)
    with r.accelerate_transit_search() as scope:
        actual = model.autopower(duration, **options)
    assert scope.accepted == 1 and not scope.declined and scope.restored
    exact(actual, expected)
    for x, old in zip((model.t, model.y, model.dy), snapshot, strict=True):
        if old is None:
            assert x is old
        else:
            assert x.tobytes() == old.tobytes()


@pytest.mark.parametrize("amplitude", [2.0**-1074, 2.0**-1022, 1e-160, 1e-120, 1e-115, 1e30])
@pytest.mark.parametrize("weight", [1e-15, 1.0, 1e30])
def test_floor_underflow_and_score_cap(amplitude, weight):
    t, y, _ = series(1003)
    flux = np.where(y < 1.0, -amplitude, amplitude)
    flux[0] = -0.0
    periods = np.array([1.25, 1.9, 3.25, 10.3, 2.0, 2.0, 3.25, 1.5])
    args = (t, flux, np.full_like(t, weight), periods, np.array([0.125, 0.25]), 3)
    for likelihood in [False, True]:
        expected = methods.bls_impl(*args, likelihood)
        with r.accelerate_transit_search() as scope:
            result = methods.bls_impl(*args, likelihood)
        assert scope.accepted == 1 and not scope.declined and scope.restored
        exact(result, expected)


@pytest.mark.parametrize("exponent", [-90, -30, -4, -1, 0, 1, 4, 30, 90, 240])
def test_subnormal_squared_snr_keeps_the_later_larger_peak(exponent):
    # At exponent 0 both squared scores round to the same least positive
    # subnormal. Squaring an incumbent then multiplying by large weights
    # can otherwise make the pruning threshold too high.
    times = np.arange(32) / 8
    flux = np.tile([-9e-178, 1.9e-177, 0.0, 0.0, -1e-177, 0.0, 0.0, 0.0], 4)
    model = BoxLeastSquares(times, np.ldexp(flux, exponent), np.ones(32) / np.sqrt(9e29))
    options = dict(period=np.ones(8), duration=[0.125], oversample=1, objective="snr")
    before = model.power(**options)
    assert np.all(before.transit_time == 0.5625)
    with r.accelerate_transit_search() as scope:
        actual = model.power(**options)
    assert scope.restored and scope.accepted == 1 and scope.declined == 0
    exact(actual, before)
