"""Differential tests for screening dense, unweighted BLS windows for both objectives."""

import itertools
import warnings
from pathlib import Path

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy as rt
from benchmarks.keller_bls import grid
from docs.benchmarks.bls_screen import bounds
from docs.benchmarks.keller_sample.archive import catalog
from docs.benchmarks.snr_screen import bounds as snr_bounds
from examples.keller_population import read

HERE = Path(__file__).resolve().parents[1] / "docs/benchmarks/keller_sample"


def test_exact_rational_margins():
    bounds.check()
    snr_bounds.check()


def exact(expected, actual):
    assert type(expected) is type(actual) and list(expected) == list(actual)
    for k, a in expected.items():
        b = actual[k]
        if k == "objective":
            assert a == b and type(a) is type(b)
            continue
        assert type(a) is type(b)
        assert (a.shape, a.dtype, a.flags.num, a.strides, type(a.base)) == (
            b.shape,
            b.dtype,
            b.flags.num,
            b.strides,
            type(b.base),
        )
        assert a.tobytes() == b.tobytes(), k
    values = [a for k, a in actual.items() if k != "objective"]
    assert all(not np.shares_memory(a, b) for a, b in itertools.combinations(values, 2))


def compare(t, y, p, widths, pad=10, weights=None, *, workers=1, objective="likelihood"):
    model = BoxLeastSquares(t, y, weights)
    args = [a for a in (t, y, weights, p, widths, model._trel, model.y, model.dy) if a is not None]
    before = [a.tobytes() for a in args]
    original = methods.bls_impl
    kwargs = dict(oversample=pad, method="fast", objective=objective)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        expected = model.power(p, widths, **kwargs)
        assert np.isfinite(expected.power).all()
        with rt.capture_dispatch() as log, rt.accelerate_transit_search(workers=workers) as scope:
            result = model.power(p, widths, **kwargs)
    assert scope.accepted == 1 and scope.declined == 0 and scope.restored
    assert methods.bls_impl is original
    assert dict(log) == {("BoxLeastSquares.power", "rust", f"fast {objective} grid"): 1}
    assert before == [a.tobytes() for a in args]
    exact(expected, result)
    for key in ("power", "log_likelihood", "duration", "period"):
        assert not any(np.shares_memory(result[key], a) for a in args)
    k = np.argmax(expected.power)
    assert k == np.argmax(result.power)

    def mask(entry):
        return model.transit_mask(t, entry.period[k], entry.duration[k], entry.transit_time[k])

    if expected.duration[k] >= expected.period[k]:
        # power accepts a strictly shorter input, then rounds a bin width
        # back up to the period. transit_mask validates the rounded result.
        with pytest.raises(ValueError, match="maximum transit duration") as a:
            mask(expected)
        with pytest.raises(ValueError) as b:
            mask(result)
        assert type(a.value) is type(b.value) and a.value.args == b.value.args
    else:
        assert np.array_equal(mask(expected), mask(result))
    return result


@pytest.mark.parametrize("samples", [32, 33, 247, 1024, 8191, 8192, 8193])
@pytest.mark.parametrize("widths", [3, 4, 13, 32])
@pytest.mark.parametrize("pad", [1, 10, 64])
@pytest.mark.parametrize("objective", ["likelihood", "snr"])
def test_counts_widths_and_tail_sizes(samples, widths, pad, objective):
    rng = np.random.default_rng([5069, samples, widths, pad])
    t = np.sort(rng.uniform(0, 240, size=samples))
    y = rng.normal(size=samples)
    p = np.r_[np.linspace(1.1, 2.5, 21), 2.0, 1.625, 2.0, 1.625]
    d = np.geomspace(0.08, 0.5, widths)
    rng.shuffle(d)
    compare(t, y, p, d, pad, objective=objective)


@pytest.mark.parametrize("count", [8191, 8192, 8193])
@pytest.mark.parametrize("unit", [True, False])
@pytest.mark.parametrize("objective", ["likelihood", "snr"])
def test_dense_scratch_and_one_nonunit_weight(count, unit, objective):
    t = np.random.default_rng(3).uniform(0.0, 540.0, 1094)
    y = np.sin(1.23 * t)
    dy = np.ones(len(t))
    if not unit:
        dy[31] = np.nextafter(1.0, np.inf)
    # Step 1/32, with oversample 8 and the extra bin for prefix zero.
    periods = (count - 9 - np.arange(9)) / 32
    compare(t, y, periods, np.array([0.25, 0.75, 0.5, 0.25]), 8, dy, objective=objective)


SCALES = (
    0.0,
    np.nextafter(1e-8, 0),
    1e-8,
    np.nextafter(1e-8, np.inf),
    1e-3,
    1.0,
    np.nextafter(1e8, 0),
    1e8,
    np.nextafter(1e8, np.inf),
)


@pytest.mark.parametrize("scale", SCALES)
@pytest.mark.parametrize("objective", ["likelihood", "snr"])
@pytest.mark.parametrize("pad", [1, 4, 16])
def test_aliased_phases_equal_inputs_and_one_ulp_dips(scale, objective, pad):
    n = 513
    t = (np.arange(n) % 32) / 32
    y = np.zeros(n)
    y[1::16] = scale
    y[3::16] = -scale
    y[-1] = np.nextafter(scale, 0)
    p = np.array([1.0, 1.25, 1.0, 2.0, np.nextafter(1.0, 0), np.nextafter(1.0, 2), 1.0, 1.875])
    d = np.array([0.375, 0.25, 0.125, 0.0625, 0.0625])
    compare(t, y, p, d, pad, objective=objective)


@pytest.mark.parametrize("objective", ["likelihood", "snr"])
def test_dense_and_sparse_reuse_and_parallel_interleaving(objective):
    rng = np.random.default_rng(101)
    t = rng.uniform(0, 640, size=391)
    y = rng.normal(size=len(t))
    p = np.resize([0.052, 2.125, 0.048, 0.005, 0.056, 0.007, 0.005, 0.15, 0.18], 2805)
    d = np.array([0.0005, 0.0007, 0.001, 0.002])
    compare(t, y, p, d, workers=3, objective=objective)


@pytest.mark.parametrize(
    "pad,hex_width",
    [
        (9, "0x1.7d7a49f86a02ap-1"),
        (15, "0x1.f4ab8304cff55p-2"),
        (21, "0x1.9eb6c32ac9305p-4"),
        (27, "0x1.f90a6850856f5p-1"),
        (63, "0x1.f9a053ceea275p-2"),
    ],
)
@pytest.mark.parametrize("objective", ["likelihood", "snr"])
def test_padding_can_read_its_own_first_copy(pad, hex_width, objective):
    width = float.fromhex(hex_width)
    p = np.nextafter(width, np.inf)
    # Binary64 rounds p / step down even though p is strictly longer.
    assert p > width and p / (width / pad) == pad
    t = np.arange(500) / 111
    compare(t, np.sin(23 * t), np.repeat(p, 20), np.repeat(width, 4), pad, objective=objective)


@pytest.mark.parametrize("index", [0, 9, 15, 22, 25, 27, 30])
def test_selected_observed_grids_and_frequency_perturbations(index):
    name = catalog()[index]["name"]
    t, flux, _ = read(HERE / "epochs.csv", name)
    for band in ("short", "long"):
        raw, widths, _ = grid(band, np.ptp(t))
        p = raw[np.linspace(0, len(raw) - 1, 97, dtype=int)]
        del raw
        cast = 1.0 / (1.0 / p).astype(np.float32).astype(np.float64)
        for objective in ("likelihood", "snr"):
            compare(t, flux, np.r_[p, cast, p[::-1]], widths, objective=objective)


@pytest.mark.parametrize("inside", [1, 2, 4095, 4096, 4097, 8190, 8191])
@pytest.mark.parametrize("scale", [1.0e-8, 1.0, 1.0e8])
def test_snr_extreme_count_products_and_empty_windows(inside, scale):
    # At 4096 the count product is exactly 2**24. Both sides of
    # that boundary and both one-observation classes are reachable.
    n = 8192
    t = np.r_[np.zeros(n - inside), np.full(inside, 0.375)]
    y = np.where(t == 0, scale, -scale)
    p = np.repeat(1.0, 8)
    widths = np.array([0.125, 0.25, 0.125, 0.0625])
    result = compare(t, y, p, widths, pad=8, objective="snr")
    assert np.all(result.power == result.depth_snr)
    assert np.all(result.depth > 0)


def test_seven_snr_periods_still_delegate_the_complete_grid():
    t = np.arange(64, dtype=float) / 8
    p = np.ones(7)
    widths = np.array([0.125, 0.25, 0.125, 0.0625])
    model = BoxLeastSquares(t, np.sin(t))
    expected = model.power(p, widths, objective="snr", method="fast")
    with rt.capture_dispatch(details=True) as trace, rt.accelerate_transit_search() as scope:
        result = model.power(p, widths, objective="snr", method="fast")
    assert scope.accepted == 0 and scope.declined == 1 and scope.restored
    assert list(trace.values()) == [1]
    ((name, backend, reason),) = trace
    assert (name, backend) == ("BoxLeastSquares.power", "astropy")
    assert "at least 8 periods" in reason
    exact(expected, result)


def test_snr_refits_width_instead_of_rescoring_the_likelihood_winner():
    t = np.arange(64, dtype=float) / 8
    t[np.arange(64) % 8 != 0] += 1 / 64
    y = np.tile([0.75, 0, 0, 0, -1.0, 0, 0, 0], 8)
    periods = np.ones(8)
    widths = np.array([0.125, 0.25, 0.5, 0.75, 0.875])
    ll = compare(t, y, periods, widths, pad=4)
    sn = compare(t, y, periods, widths, pad=4, objective="snr")
    assert np.all(ll.duration == 0.875)
    assert np.all(sn.duration == 0.125)
    assert np.all(sn.depth_snr > ll.depth_snr)
    assert np.all(ll.log_likelihood > sn.log_likelihood)
    model = BoxLeastSquares(t, y)
    for fit, expected in ((ll, 56), (sn, 8)):
        mask = model.transit_mask(t, 1.0, fit.duration[0], fit.transit_time[0])
        assert np.count_nonzero(mask) == expected


def test_bad_width_still_raises_and_restores():
    t = np.arange(100.0, dtype=float)
    model = BoxLeastSquares(t, np.cos(t))
    p = np.linspace(1.0, 3.0, 30)
    d = np.array([0.02, 0.04, 0.08, 1.0])
    old = methods.bls_impl
    with pytest.raises(ValueError) as first:
        model.power(p, d, method="fast")
    with pytest.raises(ValueError) as second:
        with rt.accelerate_transit_search() as scope:
            model.power(p, d, method="fast")
    assert type(first.value) is type(second.value) and first.value.args == second.value.args
    assert scope.restored and scope.declined == scope.accepted == 0 and methods.bls_impl is old
