"""The held-out measurements and multiplicity for the three nested ZTF searches."""

import csv
import math
from collections import Counter
from fractions import Fraction

import numpy as np
import pytest

from docs.benchmarks.bls_resolution import later


def test_whole_archive():
    early, late, stars = later.observations()
    assert len(early) == len(late) == len(stars) == 33
    assert sum(map(len, early.values())) == 20_879
    assert sum(map(len, late.values())) == 36_017
    assert min(map(len, late.values())) == 51 and max(map(len, late.values())) == 2819
    counts = Counter(r["filtercode"] for rows in late.values() for r in rows)
    assert counts == {"zr": 17_321, "zg": 14_733, "zi": 3963}
    assert sum(r["nonzero_flags"] for r in stars.values()) == 817
    with (later.archive.HERE / "epochs.csv").open() as f:
        assert list(csv.DictReader(f)) == [r for rows in early.values() for r in rows]
    for name, group in late.items():
        assert stars[name]["status"] == "eligible"
        assert len(group) == stars[name]["window"]
        origin = early[name][0]["hjd"]
        t, y = later.aligned(group, origin)
        assert t[0] == float(group[0]["hjd"]) - float(origin) > 0
        assert all(58849 <= float(r["mjd"]) < 60310 for r in group)
        assert all(1 <= int(r["programid"]) <= 3 for r in group)
        bands = np.array([r["filtercode"] for r in group])
        for band in set(bands):
            rmag = [float(r["mag"]) for r in group if r["filtercode"] == "zr"]
            assert np.median(y[bands == band]) == pytest.approx(np.median(rmag), abs=1e-13, rel=0)


def row(i, **fields):
    return (
        dict(
            mjd=58849.0,
            hjd=2459000 + i,
            expid=i,
            programid=1,
            filtercode="zr",
            catflags=0,
            magerr=0.03,
            mag=18.0,
        )
        | fields
    )


def test_exact_window_filters_ordering_and_no_duplicate_survivor():
    data = [row(k) for k in range(10, 0, -1)]
    data.extend(
        [
            row(
                11, filtercode="zi", programid=3, catflags=32767, mjd=np.nextafter(60310.0, -np.inf)
            ),
            row(12, mjd=60310),
            row(13, mjd=np.nextafter(58849.0, -np.inf)),
            row(14, programid=4),
            row(15, catflags=32768),
            row(16, catflags=-1),
            row(17, filtercode="zu"),
            row(18, expid=3, mag=math.nan),
            row(19, hjd=2459004.0),
            row(20, magerr=0.0),
            row(21, mag=math.inf),
            row(22, hjd=math.nan),
            row(23, magerr=-1),
            row(24, expid=5, hjd=2459006),
        ]
    )
    clean, meta = later.selected(data)
    assert [r["expid"] for r in clean] == [1, 2, 7, 8, 9, 10, 11]
    assert meta == dict(
        window=18,
        duplicate_exposure=4,
        duplicate_time=3,
        invalid=4,
        used=7,
        filters=dict(zr=6, zi=1),
        nonzero_flags=1,
        status="too few",
    )
    assert later.selected([row(i, filtercode="zg") for i in range(10)])[1]["status"] == "no r"
    assert later.selected([row(i) for i in range(10)])[1]["status"] == "eligible"


def test_bands_aligned_on_later_sample_only():
    _, mag = later.aligned(
        [
            row(0, mag=10),
            row(1, mag=11, filtercode="zg"),
            row(2, mag=14),
            row(3, mag=13, filtercode="zg"),
            row(4, mag=20, filtercode="zi"),
        ],
        0,
    )
    np.testing.assert_array_equal(mag, [10, 11, 14, 13, 12])


def test_fixed_adjustment_even_when_predictions_are_identical():
    # The second fraction rounds to the same binary64 value as the cutoff.
    n = 2**63
    assert later.supported([str(n), str(1980 * n)])
    assert not later.supported([str(n + 1), str(1980 * n)])
    assert later.supported([0, 1])
    assert not later.supported([1, 1280])
    for bad in ((-1, 20), (0, 0), (21, 20)):
        with pytest.raises(ValueError, match="phase lengths"):
            later.supported(bad)


def exhaustive(t, m, fit):
    """Independent rational circular intervals with fresh membership at each midpoint."""
    p = Fraction(fit["days"])
    h = Fraction(fit["duration"]) / 2
    positions = [(Fraction(x) - Fraction(fit["center"])) % p for x in t]
    ranks = [sum((y > z) - (y < z) for z in m) for y in m]

    def quality(center):
        included = [
            r
            for x, r in zip(positions, ranks, strict=True)
            if min((x - center) % p, (center - x) % p) < h
        ]
        n = len(included)
        if min(n, len(t) - n) < 5 or sum(included) <= 0:
            return None
        return Fraction(sum(included) ** 2, n * (len(t) - n))

    level = quality(0)
    if level is None:
        return None
    edges = sorted({0, p} | {(x + d) % p for x in positions for d in (h, -h)})
    total = Fraction(0)
    for a, b in zip(edges, edges[1:], strict=False):
        value = quality((a + b) / 2)
        if value is not None and value >= level:
            total += b - a
    return total / p


@pytest.mark.parametrize("seed", range(22))
def test_prediction_vs_exhaustive_rational_rotation(seed):
    rng = np.random.default_rng(seed)
    # Exactly representable, with repeated phases, boundary hits, tied ranks and wraps.
    t = [(i + int(x) / 32) for i, x in enumerate(rng.integers(0, 32, 24))]
    m = [
        int(v) + 5 * (x % 1 in (0, 1 / 32, 2 / 32, 3 / 32, 4 / 32))
        for x, v in zip(t, rng.integers(0, 4, len(t)), strict=True)
    ]
    fit = dict(days=1.0, center=1 / 8, duration=(seed % 6 + 1) / 8)
    result = later.assess(t, m, fit)
    exact = exhaustive(t, m, fit)
    if exact is None:
        assert result["tail"] is None and not result["supported"]
    else:
        assert Fraction(*map(int, result["fraction"])) == exact
        assert result["supported"] == (exact <= Fraction(1, 1980))


def test_report_declines_and_strict_windows():
    t = list(range(5)) + [x + 1 / 8 for x in range(5, 10)]
    fit = dict(days=1.0, center=0.0, duration=1 / 4)
    y = [1] * 5 + [0] * 5
    result = later.assess(t, y, fit)
    assert result["inside"] == 5 and result["tail"] == 1 / 8
    assert result["reason"] == "phase fraction"
    assert later.assess(t, y[::-1], fit)["reason"] == "direction"
    assert later.assess(t, y, fit | {"center": 1 / 16})["reason"] == "coverage"
    assert later.assess(t, y, fit | {"duration": 1.0})["reason"] == "duration"
    assert later.assess([], [], fit, "too few")["reason"] == "too few"
    narrow = later.assess(t, y, fit | {"duration": 1 / 2048})
    assert narrow["supported"] and narrow["tail"] == 1 / 2048
