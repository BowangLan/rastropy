"""The forecast is evaluated once on the later dates, without changing the fit."""

import csv
from fractions import Fraction

import numpy as np
import pytest

from docs.benchmarks.score_forecast import analysis as a


def toy(width=1.0, in_count=5):
    p = 2640.0
    t = np.arange(2 * in_count, dtype=float) * (p / 2)
    y = (t % p == 0).astype(float)
    args = dict(days=p, center=0.0, duration=width)
    box = dict(
        **args,
        candidate=dict(**args, accepted=True),
        maxima=1,
        selected="long",
        mask=a.digest(y > 0),
        in_transit=in_count,
        rejected="",
        post=True,
        steps=0.0,
        closest_steps=0.0,
        direct=True,
    )
    return t, y, box


def test_earlier_cutoff_cannot_be_reused_even_for_identical_predictions():
    t, y, fit = toy(1.25)
    assert a.previous.evaluate(t, y, fit)["supported"]
    new = a.predict(t, y, t + 50 * fit["days"], y, fit)
    p = new["phase"]
    assert not p["supported"] and p["reason"] == "phase fraction"
    assert p["eligible"] and not new["limit"]["possible"]
    assert Fraction(*map(int, p["fraction"])) == Fraction(5, 4 * 2640)
    assert p["contrast"] == 1 and p["fainter"] == 25
    assert p["brighter"] == p["equal"] == 0


@pytest.mark.parametrize("direction", [-1, 0, 1])
def test_integer_lengths_exactly_on_either_side_of_the_threshold(direction):
    scale = 1 << 90
    phase = dict(n=10, inside=5, centered=25, fraction=[str(scale + direction), str(2640 * scale)])
    assert a.decide(phase)["supported"] is (direction <= 0)
    assert "supported" not in phase


@pytest.mark.parametrize("bad", [(0, 0), (-1, 1), (3, 2)])
def test_invalid_rotation_lengths_fail_closed(bad):
    with pytest.raises(ValueError, match="phase lengths"):
        a.decide(dict(n=10, inside=5, centered=1, fraction=bad))


@pytest.mark.parametrize("width", [0.0, 2640.0, 2641.0])
def test_invalid_window_has_no_coverage_and_no_fraction(width):
    t, y, fit = toy(width)
    f = a.predict(t, y, t, y, fit)
    assert f["phase"]["reason"] == "duration"
    assert f["phase"]["inside"] is f["phase"]["mask"] is f["limit"]["floor"] is None
    assert a.previous.rational(f["phase"]) == 0


def test_five_per_side_is_inclusive_and_pairs_count_ties():
    t, y, fit = toy()
    z = y.copy()
    z[0] = 0
    z[2] = -1
    f = a.predict(t, y, t, z, fit)
    p = f["phase"]
    assert (p["fainter"], p["equal"], p["brighter"]) == (15, 5, 5)
    assert p["pairs"] == 25 and p["centered"] == 10 and a.previous.rational(p) == Fraction(2, 5)
    assert p["supported"] and f["limit"]["possible"]
    low = t.copy()
    low[0] = 0.5  # An observation exactly at the endpoint stays out of the mask.
    sparse = a.predict(t, y, low, y, fit)["phase"]
    assert sparse["inside"] == 4 and sparse["pairs"] == 24 and sparse["centered"] == 20
    assert sparse["reason"] == "coverage" and a.previous.rational(sparse) == 0
    assert not sparse["supported"] and sparse["tail"] is None


def test_direction_uses_magnitude_and_does_not_change_attainability():
    t, y, fit = toy()
    for mag in (-y, y * 0):
        f = a.predict(t, y, t, mag, fit)
        assert f["limit"]["possible"] and f["phase"]["eligible"]
        assert f["phase"]["reason"] == "direction"
        assert not f["phase"]["supported"] and f["phase"]["tail"] is None
    assert a.predict(t, y, t, -y, fit)["phase"]["contrast"] == -1


@pytest.mark.parametrize("field", ["mask", "in_transit", "post", "days", "duration", "center"])
def test_reject_changed_discovery_results(field):
    t, y, fit = toy()
    fit[field] = "different" if field == "mask" else fit[field] + 1
    with pytest.raises(ValueError, match="peak|discovery mask|post-search"):
        a.predict(t, y, t, y, fit)


def test_joint_median_adjustment_and_time_origin():
    def obs(n, mag, band):
        return dict(expid=str(n), hjd=str(2450000 + n), mag=str(mag), filtercode=band)

    first = [obs(5, 13, "zr"), obs(7, 9, "zg")]
    second = [obs(8, 16, "zr"), obs(9, 14, "zg")]
    last = [obs(10, 20, "zr"), obs(20, 16, "zg")]
    t0, y0, t, y = a.dates(first, second, last)
    assert list(t0) == [0, 2] and list(y0) == [13, 13]
    assert list(t) == [3, 4, 5, 15] and list(y) == [16, 17, 20, 19]
    with pytest.raises(ValueError, match="reused detection"):
        a.dates(first, second, last + first)
    with pytest.raises(ValueError, match="overlapping"):
        a.dates(first, last, second)


def test_separate_changes_in_mask_and_contrast_and_full_denominator():
    t, y, fit = toy()
    f = a.predict(t, y, t, y, fit)
    g = dict(f, mask="different")
    other = t.copy()
    other[0] = 1
    h = a.predict(t, y, other, y, fit)
    rows = [
        dict(
            name=f"star{i}",
            pre=i == 0,
            fits=dict(zip(a.KEYS, (f, m, h, dict(m, post=False)), strict=True)),
            n=10,
            update=8,
            final=2,
        )
        for i, m in enumerate([g, h] + 31 * [f])
    ]
    stats = a.summary(rows)
    assert stats["divisor"] == 2640 and stats["predictions"] == 132
    d = stats["changes"][0]
    assert (d["same"], d["lower"], d["higher"]) == (32, 1, 0)
    assert d["changed_peak"] == 0 and d["changed_discovery"] == d["changed_later"] == 1
    assert d["common"] == 32 and d["common_delta"] == 0 and d["delta"] == -1 / 33
    assert d["fraction"] == ["-1", "33"]
    m = stats["methods"]["weighted_snr"]["selected"]
    assert m["all"]["supported"] == 32 and m["initial"]["supported"] == 1
    assert m["both"]["count"] == m["post"]["count"] == 0
    with pytest.raises(ValueError, match="132 forecasts"):
        a.summary(rows[:-1])


def test_exact_change_when_rounded_values_are_identical():
    large = 1 << 59

    def window(k):
        return dict(
            days=1,
            duration=0.1,
            center=0,
            mask="d",
            phase=dict(mask="m", eligible=True, centered=large - k, pairs=large),
        )

    row = dict(name="demo", fits=dict(likelihood=window(1), snr=window(0)))
    result = a.compare([row], 0, 1)
    assert result["higher"] == 1 and result["delta"] == 1 / large and result["same"] == 0


def test_equal_weight_forecasts_from_published_pair_counts():
    with (a.HERE / "equal.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 66 and all(r["weighted"] == "False" for r in rows)
    assert sum(int(r["later"]) for r in rows[::2]) == 45673
    deltas = {}
    for x, y in zip(rows[::2], rows[1::2], strict=True):
        assert (x["objective"], y["objective"]) == a.KEYS[:2]
        assert all(x[k] == y[k] for k in ("name", "origin", "time", "magnitude", "later", "period"))
        values = []
        for r in (x, y):
            p, q = int(r["inside"]), int(r["later"]) - int(r["inside"])
            assert min(p, q) >= 5 and int(r["pairs"]) == p * q
            v = Fraction(int(r["fainter"]) - int(r["brighter"]), p * q)
            assert v == Fraction(int(r["contrast_num"]), int(r["contrast_den"]))
            assert float(v) == float(r["contrast"])
            values.append(v)
            floor = Fraction(int(r["minimum_numerator"]), int(r["minimum_denominator"]))
            assert (floor <= Fraction(1, 2640)) == (r["threshold_attainable"] == "True")
            if v > 0:
                rotation = Fraction(int(r["phase_num"]), int(r["phase_den"]))
                assert floor <= rotation and rotation > Fraction(1, 2640)
            else:
                assert r["reason"] == "direction" and r["phase_num"] == ""
            assert r["supported"] == "False"
        deltas[x["name"]] = values[1] - values[0]
    assert len(deltas) == 33 and sum(d > 0 for d in deltas.values()) == 8
    assert sum(d < 0 for d in deltas.values()) == 4 and sum(d == 0 for d in deltas.values()) == 21
    assert sorted(deltas, key=deltas.get, reverse=True)[:3] == [
        "J0935+1619",
        "J1905+3134",
        "J1513+7037",
    ]
    assert float(sum(deltas.values()) / 33) == pytest.approx(0.05932376552739957)
    assert float(sum(sorted(deltas.values())[:-3]) / 30) == pytest.approx(-0.0000511239859)
