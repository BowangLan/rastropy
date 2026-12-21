"""Compare grouped eclipses with a separate stock Astropy fit at every trial."""

import itertools
from fractions import Fraction

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import _impl, methods

import rastropy as rt
from benchmarks.keller_bls import grid
from docs.benchmarks.eclipse_grid.study import SCIENCE
from docs.benchmarks.eclipse_grid.worker import snapshot
from examples import short_eclipse_search as example


def accepted(widths, period):
    """Use exact rational arithmetic on the rounded binary64 quotient at half-bin ties."""
    step = float(widths[0]) / 10
    result = []
    for interval in widths:
        count = int(Fraction(float(interval) / step) + Fraction(1, 2))
        if count * step <= float(period) / 2:
            result.append(interval)
    return np.array(result)


@pytest.mark.parametrize("name", ["short", "long"])
def test_nextafter_neighbors_repeated_periods_and_at_exactly_half(name):
    _, widths, _ = grid(name, 1)
    thresholds = example.fitted_widths(widths) * 2
    assert np.any(thresholds != 2 * widths)
    periods = np.array(
        sorted(
            [
                q
                for p in thresholds
                for q in (np.nextafter(p, np.inf), p, p, np.nextafter(p, 0))
                if q >= thresholds[0]
            ],
            reverse=True,
        )
    )
    found = list(example.groups(periods, widths))
    assert len(found) == len(widths)
    visited = []
    for region, used in found:
        assert region.stop > region.start
        visited.extend(range(region.start, region.stop))
        for p in periods[region]:
            assert np.array_equal(used, accepted(widths, p))
    assert visited == list(range(len(periods)))


def test_half_bin_rounds_up_even_when_ties_to_even_would_not():
    widths = np.array([10.0, np.nextafter(12.5, 0), 12.5, 12.5, np.nextafter(12.5, 13)])
    assert example.fitted_widths(widths).tolist() == [10, 12, 13, 13, 13]
    groups = list(example.groups(np.array([26.0, 24.5, 20.0]), widths))
    assert [len(w) for _, w in groups] == [5, 2, 1]


@pytest.mark.parametrize("p", [[], [0.0], [-1.0], [np.nan], [np.inf], [1, 2], [[2]], [0.249]])
def test_bad_periods(p):
    with pytest.raises(ValueError):
        list(example.groups(np.array(p, dtype=float), np.array([0.125])))


@pytest.mark.parametrize("d", [[], [0], [-1], [np.inf], [np.nan], [0.25, 0.125], [[0.125]]])
def test_bad_durations(d):
    with pytest.raises(ValueError):
        list(example.groups(np.array([1.0]), np.array(d, dtype=float)))


def stock(model, periods, widths, objective):
    return model.power(periods, widths, method="fast", objective=objective, oversample=10)


@pytest.mark.parametrize("band", ["short", "long"])
@pytest.mark.parametrize("objective", example.OBJECTIVES)
@pytest.mark.parametrize("weighted", [False, True])
def test_grouped_search_against_every_individual_period(band, objective, weighted):
    rng = np.random.default_rng(2181)
    t = np.r_[0.0, np.sort(rng.uniform(0, 381, 199)), 381.0]
    flux = rng.normal(0, 0.3, size=len(t))
    error = rng.uniform(0.05, 0.1, size=len(t))
    periods, widths, _ = grid(band, 0.03)
    model = BoxLeastSquares(t, flux, dy=error if weighted else None)

    def state():
        return (
            snapshot(model, t, flux, periods, widths),
            error.tobytes(),
            None if model.dy is None else model.dy.tobytes(),
            _impl.bls_impl,
            methods.bls_impl,
            np.geterr(),
        )

    before = state()
    fits = [stock(model, [p], accepted(widths, p), objective) for p in periods]
    unbounded = stock(model, periods, widths, objective)
    k = int(np.argmax([f.power[0] for f in fits]))
    solution = fits[k]
    allowed = []
    for region, use in example.groups(periods, widths):
        original = stock(model, periods[region], use, objective)
        with rt.accelerate_transit_search(workers=1) as scope:
            result = stock(model, periods[region], use, objective)
        assert scope.accepted == 1 and scope.restored and scope.declined == 0
        assert type(result) is type(original) and list(result) == list(original)
        assert original.objective == result.objective == objective
        assert np.all(result.duration <= result.period / 2)
        assert np.all(np.isfinite(result.power))
        for key in SCIENCE:
            a, b = original[key], result[key]
            assert a.tobytes() == b.tobytes() == b"".join(f[key].tobytes() for f in fits[region])
            assert (a.dtype, a.strides, a.flags.num) == (b.dtype, b.strides, b.flags.num)
        allowed.extend(result.power)
    assert np.all(unbounded.power >= allowed)
    chosen = unbounded.duration <= periods / 2
    assert np.array_equal(unbounded.power[chosen], np.array(allowed)[chosen])
    assert np.all(unbounded.power[~chosen] > np.array(allowed)[~chosen])
    args = model, t, periods, widths, objective
    answer = example.peak(*args)
    with rt.accelerate_transit_search(workers=1):
        assert example.peak(*args) == answer
    assert answer["index"] == k and answer["days"] == periods[k]
    assert answer["center"] == solution.transit_time[0]
    assert answer["power"] == solution.power[0]
    assert state() == before


def test_equal_power_across_groups_keeps_the_first_index_and_no_fit_is_distinct():
    t = np.linspace(0, 6, 150)
    p = np.array([1.0, 0.75, 0.5, 0.5])
    widths = np.array([0.125, 0.25, 0.375])
    for active in (False, True):
        with rt.accelerate_transit_search() if active else example.nullcontext():
            flat = example.peak(BoxLeastSquares(t, 0 * t), t, p, widths, "likelihood")
            assert flat["index"] == 0 and flat["power"] == 0
            zeros = np.zeros_like(t)
            assert example.peak(BoxLeastSquares(zeros, t), zeros, p, widths, "snr") is None


def test_largest_unrestricted_duration_cannot_hide_a_tie_with_an_allowed_fit():
    t = np.arange(8.0) / 8
    periods = np.array([1.0, 0.75, 0.625, 0.5])
    durations = np.array([0.125, 0.25, 0.375])
    counts = set()
    for flux in itertools.product((0.0, -1.0), repeat=8):
        model = BoxLeastSquares(t, np.array(flux))
        for score in example.OBJECTIVES:
            all_fits = stock(model, periods, durations, score)
            first = int(np.argmax(all_fits.power))
            restricted = example.peak(model, t, periods, durations, score)
            keep = bool(all_fits.duration[first] <= periods[first] / 2)
            counts.add(keep)
            if keep:
                assert restricted["index"] == first
                assert restricted["power"] == all_fits.power[first]
            else:
                assert restricted["power"] <= all_fits.power[first]
                if restricted["power"] == all_fits.power[first]:
                    assert restricted["index"] > first
    assert counts == {False, True}
