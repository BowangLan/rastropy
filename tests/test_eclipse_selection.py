"""Independent small oracles for sample eligibility, phase support and simulated eclipses."""

import math
from collections import Counter
from fractions import Fraction

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.eclipse_selection import phases, sample, signals


def points(n=150):
    values = np.random.default_rng(4505).standard_normal(n)
    return [
        dict(
            filtercode=("zr", "zg", "zi")[i % 3],
            hjd=2458700 + i / 256,
            mjd=58699.5 + i / 256,
            expid=i,
            programid=1,
            catflags=0,
            mag=18 + (i % 3) / 4 + 0.04 * v,
            magerr=0.03 + (i % 10) / 1000.0,
            limitmag=21.0,
            exptime=30,
        )
        for i, v in enumerate(values)
    ]


def test_catalog_and_quality_rules():
    rows = points()
    assert sample.status(rows[:99]) == "too few"
    assert sample.status(rows[:100]) == "included"
    assert sample.status([r | {"filtercode": "zg"} for r in rows]) == "no r band"
    assert sample.status(rows[::-1]) == "nonunique time"
    assert sample.status(rows + [rows[0]]) == "duplicate exposure"
    for key in ("mag", "magerr", "limitmag", "exptime", "mjd", "hjd"):
        assert sample.status([rows[0] | {key: np.nan}, *rows[1:]]) == "invalid photometry"
    for field in ("magerr", "exptime"):
        assert not sample.valid(rows[0] | {field: 0.0})
    assert sample.in_window(rows[0] | dict(mjd=58848))
    assert not sample.in_window(rows[0] | dict(mjd=58849))
    assert sample.later(rows[0] | dict(mjd=58849))
    assert not sample.later(rows[0] | dict(mjd=60310))
    assert not sample.later(rows[0] | dict(mjd=60000, catflags=32768))
    assert not sample.in_window(rows[0] | dict(mjd=58848, programid=2))
    assert sample.in_window(rows[0] | dict(mjd=58483, programid=2))
    assert sample.near_known(dict(RA_ICRS=249.43121, DE_ICRS=49.294556))
    assert not sample.near_known(dict(RA_ICRS=0, DE_ICRS=0))


def test_assignment_is_balanced_blind_and_paired():
    rows = points()
    changed = [r | dict(mag=1234.5) for r in rows]
    labels = [signals.assign(i, rows) for i in range(64)]
    assert [signals.assign(i, changed) for i in range(64)] == labels
    assert Counter((s.band, s.seconds) for s in labels) == dict.fromkeys(signals.GROUPS, 16)
    assert len({s.period for s in labels}) == 64
    for s in labels:
        lo, hi = (0.004, 0.01) if s.band == "short" else (0.01, 0.1)
        assert lo <= s.period < hi and 0 <= s.center < s.period
    with pytest.raises(ValueError):
        signals.assign(64, rows)


def direct_coverage(time, seconds, signal):
    # Physical intersection of each interval with individual transits, no modulo.
    length = seconds / 86400
    radius = signal.seconds / (2 * 86400)
    left, right = time - length / 2, time + length / 2
    i = math.floor((left - signal.center) / signal.period) - 1
    j = math.ceil((right - signal.center) / signal.period) + 1
    total = 0.0
    for k in range(i, j + 1):
        x = signal.center + k * signal.period
        total += max(0.0, min(x + radius, right) - max(x - radius, left))
    return total / length


@pytest.mark.parametrize("index", (2, 8, 11, 18, 36, 48))
def test_exposure_integration(index):
    s = signals.assign(index, points())
    rng = np.random.default_rng(index)
    t = rng.uniform(-1.0, 1.0, 400)
    dt = rng.choice([5, 30, 45, 90, 300, 600, 900, 10000], len(t))
    expected = [direct_coverage(x, y, s) for x, y in zip(t, dt, strict=True)]
    q = signals.coverage(t, dt, s)
    np.testing.assert_allclose(q, expected, atol=1e-11, rtol=0)
    factor = 10 ** (-0.4 * 0.2)
    assert np.all((0 <= q) & (q <= 1))
    loss = signals.magnitude_loss(q, 0.2)
    np.testing.assert_allclose(10 ** (-0.4 * loss), (1 - q) + factor * q, atol=5e-16, rtol=0)
    for invalid in (0, -0.1, np.nan, np.inf):
        with pytest.raises(ValueError):
            signals.coverage(t, np.full_like(dt, invalid, dtype=float), s)
        with pytest.raises(ValueError):
            signals.magnitude_loss(q, invalid)


def test_ingress_egress_and_limit():
    rows = points()
    epoch = rows[0]["hjd"]
    s = signals.Signal("short", 1 / 128, 0.0, 108, 0.1, epoch)
    contacts = np.array([0, s.period / 2, -s.period, 108 / 172800, -108 / 172800])
    q = signals.coverage(contacts, np.full(len(contacts), 30.0), s)
    np.testing.assert_allclose(q, [1, 0, 1, 0.5, 0.5], atol=1e-14)
    np.testing.assert_array_equal(signals.magnitude_loss(q[:3], 0.7), [0.7, 0.0, 0.7])
    full = signals.prepare(rows, 3, "depth4", s)
    same = signals.prepare(rows, 3, "limit4", s)
    assert same.info == full.info and full.info["affected"] == 75
    np.testing.assert_array_equal(same.flux, full.flux)
    limited = [r | dict(limitmag=r["mag"] + 0.3) for r in rows]
    fewer = signals.prepare(limited, 3, "limit4", s)
    assert not fewer.info["eligible"] and fewer.info["lost"] == 75
    assert fewer.flux is None
    future = [r | dict(hjd=r["hjd"] + 730) for r in limited]
    later = signals.prepare(future, 3, "limit4", s, later=True)
    assert later.info["eligible"] and later.info["lost"] == 75
    assert later.time[0] == 730 + 1 / 256
    assert not signals.prepare([], 3, "observed", s, later=True).info["eligible"]


def test_permutation_and_original_state():
    rows = points()
    original = [r.copy() for r in rows]
    s = signals.assign(8, rows)
    a = signals.prepare(rows, 8, "observed", s)
    b = signals.prepare(rows, 8, "shuffled", s)
    c = signals.prepare(rows, 8, "shuffled", s, later=True)
    np.testing.assert_array_equal(a.time, b.time)
    for k in range(3):

        def pairs(series):
            return sorted(zip(series.flux[k::3], series.error[k::3], strict=True))

        assert pairs(a) == pairs(b) == pairs(c)
    assert not np.array_equal(a.flux, b.flux)
    assert not np.array_equal(c.flux, b.flux)
    assert a.info["pre"]["accepted"] == b.info["pre"]["accepted"]
    assert rows == original


def direct_tail(offsets, p, h, mags):
    # Exhaustively intersect all masks between exact breakpoints. Compute
    # ranks by pairwise comparisons, independently of the sweep and sorting.
    ranks = [sum(int(a > b) - int(a < b) for b in mags) for a in mags]
    n = len(offsets)
    bounds = {Fraction(0), p}
    for r in offsets:
        bounds.update(((r - h) % p, (r + h) % p))

    def at(x):
        pick = [v for r, v in zip(offsets, ranks, strict=True) if min((r - x) % p, (x - r) % p) < h]
        m = len(pick)
        if not (5 <= m <= n - 5) or sum(pick) <= 0:
            return 0
        return Fraction(sum(pick) ** 2, m * (n - m))

    original = at(0)
    if original == 0:
        return None
    bounds = sorted(bounds)
    return (
        sum(
            (
                (b - a)
                for a, b in zip(bounds[:-1], bounds[1:], strict=True)
                if at((a + b) / 2) >= original
            ),
            start=Fraction(0),
        )
        / p
    )


def test_conditional_tail_against_exhaustive_masks():
    valid = 0
    for seed in range(48):
        rng = np.random.default_rng(seed)
        x = rng.integers(-16, 16, 22) / 32.0
        mags = rng.integers(0, 5, 22) - 20 * np.abs(x) * (seed % 2)
        h = (4 + seed % 6) / 32.0
        ranks = phases.centered_ranks(mags)
        assert ranks.sum() == 0
        out = phases.support(x, 1.0, h, ranks)
        assert out["inside"] == int(np.sum(np.abs(x) < h))
        exact = direct_tail(list(map(Fraction, x)), Fraction(1), Fraction(h), mags)
        if exact is None:
            assert out["tail"] is None and not out["supported"]
        else:
            assert Fraction(*map(int, out["fraction"])) == exact
            assert out["tail"] == float(exact)
            assert out["supported"] == (exact <= Fraction(1, 1280))
            valid += 1
    assert valid >= 20


def test_prediction_uses_strict_astropy_window_and_keeps_dip_direction():
    times = np.arange(16, dtype=np.float64) + np.r_[np.zeros(6), [-1 / 8, 1 / 8], np.full(8, 1 / 3)]
    fit = dict(days=1, duration=0.25, center=0)
    mags = np.r_[np.ones(6), np.zeros(10)]
    mask = BoxLeastSquares(times, -mags).transit_mask(times, 1, 0.25, 0)
    result = phases.prediction(times, mags, fit)
    assert int(mask.sum()) == result["inside"] == 6
    assert result["tail"] == 0 and result["supported"]
    assert not phases.prediction(times, -mags, fit)["supported"]
    assert phases.prediction(times, np.zeros_like(mags), fit)["tail"] is None
    with pytest.raises(ValueError):
        phases.prediction(times[::-1], mags, fit)
    with pytest.raises(ValueError):
        phases.prediction(times, mags, fit | dict(duration=0))


def test_exact_rotations_on_either_side_of_decision():
    # Five indistinguishable faint points and five bright ones, half a cycle apart.
    x = np.repeat([0.0, 0.5], 5)
    ranks = phases.centered_ranks(-x)
    for h, allowed in ((1 / 4096, True), (1 / 2048, False)):
        result = phases.support(x, 1.0, h, ranks)
        assert result["tail"] == h * 2 and result["supported"] is allowed
