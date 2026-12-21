"""Check the smallest attainable fixed-window tail without approximating rotation length."""

from fractions import Fraction
from itertools import combinations_with_replacement

import numpy as np
import pytest

from docs.benchmarks import phase_coverage as check
from docs.benchmarks.bls_resolution import later


def direct(values, period, half):
    p, h = Fraction(period), Fraction(half)
    residues = [Fraction(v) for v in values]
    cuts = sorted({Fraction(0), p, *((z + s * h) % p for s in (-1, 1) for z in residues)})

    def mask(center):
        return [abs((z - center + p / 2) % p - p / 2) < h for z in residues]

    actual = mask(0)
    return (
        sum(
            (b - a for a, b in zip(cuts, cuts[1:], strict=False) if mask((a + b) / 2) == actual),
            Fraction(0),
        )
        / p
    )


@pytest.mark.parametrize("half", [1, 2, 3])
def test_all_small_circular_masks_including_endpoint_coincidences(half):
    for v in combinations_with_replacement(range(-4, 4), 4):
        assert check.minimum(v, 8, half) == direct(v, 8, half)


def test_same_mask_in_multiple_disjoint_regions():
    # Both detections are outside at the tested center. Shifting the
    # window can preserve that same empty mask on two separate arcs.
    assert check.minimum([-2, 2], 8, 1) == Fraction(1, 2)
    assert check.minimum([-1, 1], 4, 1) == 0
    assert check.minimum([0, 0, 0], 8, 1) == Fraction(1, 4)


@pytest.mark.parametrize(
    "values",
    [
        [np.nextafter(0.125, 0), 0.125, np.nextafter(0.125, 1), -0.125, 0.25],
        [-0.125, 0, 0, 0, -0.5, 0.25, 0.25],
        [-0.01, 0.03, -0.262756, 0.25, np.nextafter(0.0, 1.0)],
    ],
)
def test_adjoining_binary64_values_including_a_subnormal(values):
    assert check.minimum(values, 1, 0.125) == direct(values, 1, 0.125)


def toy(width=1.0):
    period = 1980.0
    t = np.sort(np.r_[period * np.arange(5), period * (np.arange(5) + 0.5)])
    c = dict(days=period, center=0, duration=width)
    return t, c, (t % period == 0).astype(float)


@pytest.mark.parametrize("width,possible", [(0.5, True), (1, True), (2, False)])
def test_exact_threshold_and_independence_from_measured_magnitudes(width, possible):
    t, c, y = toy(width)
    result = None
    for mag in (y, -y, np.zeros_like(y), np.arange(len(t))):
        p = later.assess(t, mag, c)
        d = check.diagnostic(t, c, p)
        assert d["possible"] is possible
        assert Fraction(*map(int, d["fraction"])) == Fraction(width) / 1980
        if result is not None:
            assert result == d
        result = d
    assert later.assess(t, y, c)["supported"] is possible


def test_no_observations_and_inadequate_coverage_are_not_testable():
    t, c, y = toy()
    sparse = dict(c, center=495.0)
    v = check.diagnostic(t, sparse, later.assess(t, y, sparse))
    assert v == dict(possible=False, reason="coverage", floor=None, fraction=None)
    wide = dict(c, duration=1980.0)
    assert check.diagnostic(t, wide, later.assess(t, y, wide))["reason"] == "window"


def test_reject_impossible_fractions_and_membership():
    t, c, y = toy(2.0)
    measured = later.assess(t, y, c)
    with pytest.raises(ValueError, match="impossible observed"):
        check.diagnostic(t, c, dict(measured, fraction=["1", "1980"]))
    with pytest.raises(ValueError, match="impossible phase"):
        check.diagnostic(t, c, dict(measured, supported=True))
    with pytest.raises(ValueError, match="detection count"):
        check.diagnostic(t[:-1], c, measured)
    with pytest.raises(ValueError, match="coverage"):
        check.diagnostic(t, c, dict(measured, inside=4, supported=True))
    with pytest.raises(ValueError, match="threshold"):
        check.diagnostic(t, c, measured, 0)
    with pytest.raises(ValueError, match="membership"):
        check.diagnostic(np.r_[t, 11000.0], c, dict(measured, inside=6, n=11))


@pytest.mark.parametrize(
    "samples,p,h",
    [
        ([], 2, 0.25),
        ([1.01], 2, 0.25),
        ([np.nan], 2, 0.25),
        ([0], np.inf, 0.25),
        ([0], 1, 0),
        ([0], 1, 0.5),
        ([0], 1, np.inf),
    ],
)
def test_invalid_geometry(samples, p, h):
    with pytest.raises(ValueError):
        check.minimum(samples, p, h)
