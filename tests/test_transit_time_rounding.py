"""Rounding, wraps and strict membership in the public observed-grid comparison."""

import json
import math
from decimal import Decimal, localcontext
from fractions import Fraction

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.release_replay import public, round_scalar, rounding

STEP = 0.00005


def test_recorded_full_array_and_masks():
    path = public.HERE / "rounding.json"
    assert public.sha(path) == "c31b1d9312b759af09bcc9d12531d90abe10ea150cc5886d4e7b801a90785e5f"
    report = json.loads(path.read_bytes())
    for host in ("x86", "arm", "apple"):
        f = public.HERE / (host + ".json")
        answer = json.loads(f.read_bytes())
        public.check(answer)
        assert public.sha(f) == report["files"][host]
        key = "x86" if host == "x86" else "arm"
        assert report[key] == answer["original"]["science"]["sha256"]["transit_time"]
    assert (report["observations"], report["periods"]) == (837, 6_535_967)
    assert report["changed"] == 1_224_994 and report["ambiguous"] == 0
    assert not report["changed_ties"]
    t, u = report["worst_values"]
    assert t - u == report["max_days"] == 2**-56
    assert report["max_seconds"] == (t - u) * 86400
    assert report["masks"] == dict(
        compared=837 * 1_224_994,
        changed_trials=0,
        changed_cells=0,
        first=[],
        differing_indices=digest(b""),
    )


def test_position_of_last_window_only_wraps_after_rounding():
    period = 0.09966308643702342
    d = 0.0005
    center = 0.00028691356297659565
    assert center > d * 0.5
    assert round((center - d * 0.5) / STEP) == 1
    assert round_scalar.position(center, d, period, STEP, 10) == 1994
    expected = float(Fraction(1994) * Fraction(STEP) + Fraction(d / 2)) % period
    y, duplicates = rounding.rebuild(
        np.array([period]), np.array([d]), np.array([center]), STEP, 10
    )
    assert duplicates == 0 and y.tolist() == [expected]


@pytest.mark.parametrize("width", [10, 13, 20, 126, 158])
def test_rebuild_matches_exact_decimal_and_scalar(width):
    p = np.linspace(0.01003, 0.1, 250)
    d = np.full_like(p, width * STEP)
    size = np.ceil(p / STEP).astype(np.int64) + 10 - width
    starts = np.random.default_rng(482).integers(0, size + 1)
    starts[-4:] = size[-4:]
    centers = (starts * STEP + d / 2) % p
    got, _ = rounding.rebuild(p, d, centers, STEP, 10)
    with localcontext() as ctx:
        ctx.prec = 180
        for duration, period, s, t, actual in zip(d, p, starts, centers, got, strict=True):
            i = round_scalar.position(t, duration, period, STEP, 10)
            assert i == s
            exact = (
                Decimal.from_float(STEP) * Decimal(int(i)) + Decimal.from_float(float(duration)) / 2
            )
            assert float(exact) % period == actual
            if hasattr(math, "fma"):
                assert math.fma(i, STEP, duration / 2) % period == actual


def test_a_different_layout_or_irreproducible_center_is_rejected():
    t, d, p = (np.array([v]) for v in (0.001, 0.0005, 0.02))
    with pytest.raises(ValueError, match="unresolved x86"):
        rounding.rebuild(p, d, np.nextafter(t, np.inf), STEP, 10)
    with pytest.raises(ValueError, match="durations"):
        rounding.rebuild(p, np.nextafter(d, np.inf), t, STEP, 10)
    with pytest.raises(ValueError, match="vectors"):
        rounding.rebuild(p, d, t[:, None], STEP, 10)
    with pytest.raises(ValueError, match="no valid center"):
        round_scalar.position(float(np.nextafter(t[0], np.inf)), d[0], p[0], STEP, 10)


def test_mask_comparison_detects_nonwinning_edge_changes():
    x = np.arange(128, dtype=np.float64) / 64
    p = np.array([0.5, 0.75, 1.0])
    d = np.array([0.125] * 3)
    t = np.array([0.125, 0.0, 0.25])
    u = t.copy()
    u[2] += 2**-50
    model = BoxLeastSquares(x, np.ones_like(x))
    expected = []
    for a in (t, u):
        true = np.stack([model.transit_mask(x, b, c, v) for b, c, v in zip(p, d, a, strict=True)])
        np.testing.assert_array_equal(true, rounding.memberships(x, p, d, a))
        expected.append(true)
    mismatch = rounding.membership_differences(x, p, d, t, u, np.array([2]))
    assert mismatch["first"] == [2] and mismatch["changed_trials"] == 1
    assert mismatch["changed_cells"] == np.sum(expected[0] != expected[1]) > 0
    assert not expected[0][2, 12] and not expected[0][2, 20]
