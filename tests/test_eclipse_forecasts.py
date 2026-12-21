"""Check window scores, rounding, timing controls and accountability for missing forecasts."""

from fractions import Fraction
from itertools import product

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.eclipse_update import analysis as a
from docs.benchmarks.eclipse_update import study


def example(mag, inside):
    t = np.arange(len(mag), dtype=float)
    t[inside:] += 0.25
    return a.evaluate(t, np.asarray(mag, dtype=float), dict(days=1.0, duration=0.5, center=0.0))


@pytest.mark.parametrize("inside", [0, 1, 4, 5, 6, 7, 8, 11, 12])
@pytest.mark.parametrize("order", [1, -1, 0])
def test_tie_midranks_and_strict_window_edges(inside, order):
    # The second group sits exactly on the excluded boundary.
    mag = order * (np.arange(12) // 2)
    r = example(mag, inside)
    left = mag[:inside].tolist()
    right = mag[inside:].tolist()
    wins = [(x > y) - (x < y) for x, y in product(left, right)]
    assert r["pairs"] == len(wins) == inside * (12 - inside)
    assert r["inside"] == inside
    assert r["centered"] == sum(wins)
    assert [r[k] for k in ("brighter", "equal", "fainter")] == [wins.count(i) for i in (-1, 0, 1)]
    if 5 <= inside <= 7:
        assert a.rational(r) == Fraction(sum(wins), len(wins))
        assert r["eligible"] and r["contrast"] == sum(wins) / len(wins)
    else:
        assert r["reason"] == "coverage" and not r["eligible"]
        assert a.rational(r) == r["contrast"] == 0 and not r["supported"]


def test_invalid_duration_has_no_implicit_phase():
    for width in (0, 1, np.inf, np.nan):
        result = a.evaluate(np.arange(12.0), np.ones(12), dict(days=1, duration=width, center=0))
        assert result["reason"] == "duration" and result["inside"] is None
        assert result["contrast"] == 0 and not result["eligible"] and result["mask"] is None


def test_check_every_membership_against_public_astropy(monkeypatch):
    def wrong(self, t, *args):
        return np.zeros_like(t, dtype=bool)

    monkeypatch.setattr(BoxLeastSquares, "transit_mask", wrong)
    with pytest.raises(ValueError, match="membership"):
        example(np.arange(10), 5)


def test_direct_counts_would_catch_rank_sign_error(monkeypatch):
    f = a.later.assess

    def wrong(*args):
        result = f(*args)
        result["centered"] = -result["centered"]
        return result

    monkeypatch.setattr(a.later, "assess", wrong)
    with pytest.raises(ValueError, match="direct pairs"):
        example(np.arange(10), 5)


def row(name, x, y):
    values = [x, y]
    fits = {
        k: dict(
            phase=dict(
                eligible=v is not None,
                centered=v.numerator if v else 0,
                pairs=v.denominator if v else 1,
            ),
            match=bool(v),
        )
        for k, v in zip(study.FITS, values, strict=True)
    }
    return dict(name=name, subset=True, fits=fits)


def test_count_incomplete_coverage_as_zero_only_in_all_star_average():
    data = [
        row("missing", None, None),
        row("loss", Fraction(3, 4), None),
        row("gain", None, Fraction(1, 2)),
        row("common", -Fraction(1, 3), Fraction(1, 3)),
        row("equal", Fraction(0), Fraction(0)),
    ]
    obj = a.compare(data, *study.FITS)
    assert obj["higher"] == 2 and obj["lower"] == 1 and obj["same"] == 2
    assert obj["common"] == 2 and obj["common_delta"] == 1 / 3
    assert obj["delta"] == float((-Fraction(1, 4) + Fraction(2, 3)) / 5)
    assert obj["gains"] == ["gain"] and obj["losses"] == ["loss"]
    assert a.compare(data[:3], *study.FITS)["common_delta"] is None


def test_sign_is_decided_before_float_conversion():
    x = Fraction(1, 2)
    y = x + Fraction(1, 10**23)
    assert float(x) == float(y)
    assert a.compare([row("a", x, y)], *study.FITS)["higher"] == 1


def visits():
    rows = []
    for i, order in enumerate(study.schedule()):
        for j, arm in enumerate(order):
            work = 1 if not i else (2 if arm in study.RUST else 12)
            elapsed = work if arm != "repeat" else work * 2
            rows.append(
                dict(
                    arm=arm,
                    round=i,
                    position=j,
                    kib=i + 1,
                    wall=dict(work=elapsed * a.SECOND, audit=a.SECOND),
                    cpu=dict(work=work * a.SECOND, audit=a.SECOND),
                )
            )
    return rows


def test_separate_clocks_and_matched_resamples():
    records = visits()
    times = a.times(records)
    cpu = times["cpu"]
    assert times["wall"]["decision"] == "Withheld"
    assert cpu["decision"] == "Faster" and cpu["ratio"] == (6, 6, 6)
    assert cpu["saving"] == (10, 10, 10)
    assert cpu["median"] == dict(stock=12, control=12, rust=2, repeat=2)
    assert set(times["rss"].values()) == {9}
    with pytest.raises(ValueError, match="nine rounds"):
        a.times(records[4:])
    records[7], records[8] = records[8], records[7]
    with pytest.raises(ValueError, match="visit"):
        a.times(records)


def test_median_paired_ratios_and_seed_do_not_depend_on_visit_order():
    records = visits()
    x = np.array([10, 1, 7, 1, 8, 1, 3, 7])
    y = np.array([1, 3, 1, 3, 2, 3, 2, 3])
    for r in records:
        values = y if r["arm"] in study.RUST else x
        r["cpu"]["work"] = int(values[r["round"] - 1]) * a.SECOND
    result = a.times(records)["cpu"]
    rng = np.random.default_rng(3952026)
    draw = rng.integers(0, 8, size=(10000, 8))
    bounds = np.percentile(np.median(x[draw] / y[draw], axis=1), [2.5, 97.5], method="linear")
    assert result["ratio"] == (np.median(x / y), *bounds)
    assert result["ratio"][0] != np.median(x) / np.median(y)
    assert result["decision"] == "Inconclusive"
