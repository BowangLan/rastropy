"""Check disjoint subsets, first ties and every defined field against monolithic Astropy."""

import csv
from collections import Counter
from itertools import pairwise, permutations

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.bls_resolution import study
from docs.benchmarks.eclipse_grid.study import ARMS, SCIENCE
from docs.benchmarks.keller_sample import archive
from examples import ztf_resolution as app


def direct(band, t, density):
    low, high, *_ = app.BANDS[band]
    baseline = float(t.max() - t.min())
    # The published ranges correspond to exactly 3000 or 18000 original
    # steps per day. Keep these independent of the subset count formula.
    rate = 3000 if band == "short" else 18000
    last = int(np.floor((density * rate) * baseline))
    step = 0.0005 / (high * baseline)
    frequencies = 1 / high + np.arange(last + 1) * (step / density)
    frequencies[-1] = min(frequencies[-1], 1.0 / low)
    return 1 / frequencies


def test_quarter_step_endpoint_matches_the_original_operation_order():
    span = 1500.25 / 3000
    # Moving the division past the multiplication loses the exact endpoint.
    assert 4 * 1.5 * span / 0.0005 < 6001
    assert 4 * (1.5 / 0.0005) * span == 6001
    assert [app.size("short", span, i) for i in range(4)] == [1501, 1501, 1500, 1500]
    t = np.array([0.0, span])
    _, p, _, _ = app.prepare(t, np.array([1.0, 0.0]), "short", 1)
    assert p[-1] == 0.004 and len(direct("short", t, 4)) == 6002


@pytest.mark.parametrize("band", ["short", "long"])
@pytest.mark.parametrize("density", [1, 2, 4])
@pytest.mark.parametrize("fraction", [0, 0.125, 0.25, 0.5, 0.75, 0.875])
def test_indices_cover_every_endpoint_once(band, density, fraction):
    rate = 3000 if band == "short" else 18000
    t = np.array([0.0, (1500 + fraction) / rate])
    y = np.array([-0.2, 0.1])
    slots = app.SLOTS[density]
    expected = direct(band, t, density)
    parts = []
    for rank, slot in enumerate(slots):
        _, p, _, _ = app.prepare(t, y, band, slot)
        assert len(p) == app.size(band, t[-1], slot)
        assert p.tobytes() == expected[rank::density].tobytes()
        parts.extend(range(rank, len(expected), density))
    assert sorted(parts) == list(range(len(expected)))


@pytest.mark.parametrize("band", ["short", "long"])
@pytest.mark.parametrize("density", [1, 2, 4])
@pytest.mark.parametrize("n", [37, 141])
def test_original_single_call_and_split_are_identical(band, density, n):
    import rastropy

    rng = np.random.default_rng([n, 3942026])
    t = np.sort(rng.uniform(0.0, 0.065, n))
    t[0] = 0.0
    y = rng.normal(size=n)
    p = direct(band, t, density)
    _, widths, _ = app.grid(band, np.ptp(t))
    model = BoxLeastSquares(t, y)
    ref, k, mask = app.original.peak(model, t, p, widths)
    assert np.isfinite(ref.power).all()
    split = {}
    for j, slot in enumerate(app.SLOTS[density]):
        sub, periods, w, _ = app.prepare(t, y, band, slot)
        assert periods.tobytes() == p[j::density].tobytes()
        assert widths.tobytes() == w.tobytes()
        with rastropy.accelerate_transit_search(workers=1) as scope:
            result = app.original.peak(sub, t, periods, w)
        assert scope.restored
        for name in SCIENCE:
            measured = result[0][name]
            original = ref[name][j::density]
            assert measured.dtype == original.dtype and measured.tobytes() == original.tobytes()
        assert result[0].objective == ref.objective
        split[slot] = result
    winner = max(split, key=lambda s: (split[s][0].power[split[s][1]], -(4 * split[s][1] + s)))
    _, inside, membership = split[winner]
    assert (4 * inside + winner) == k * (4 // density)
    assert mask.tobytes() == membership.tobytes()


def test_first_index_breaks_ties_across_calls_not_first_call():
    order = (0, 1, 2, 3)
    fits = {b + str(i): dict(power=1.0, index=40 - i) for b in app.BANDS for i in order}
    assert app.winner(fits, order)["slot"] == 3
    assert app.winner(fits, order)["band"] == "short"
    fits["long0"]["index"] = 0
    assert app.winner(fits, tuple(reversed(order)))["band"] == "short"
    assert app.winner(fits, app.SLOTS[2])["slot"] == 2
    fits["long0"]["power"] = np.nextafter(1.0, np.inf)
    assert app.winner(fits, order)["band"] == "long"
    fits["short2"]["power"] = np.nan
    with pytest.raises(ValueError, match="finite"):
        app.winner(fits, order)
    with pytest.raises(ValueError, match="no trials"):
        app.winner({}, ())


def test_fixed_trial_totals_from_raw_times_and_slots():
    times = {name: [] for name in study.TARGETS}
    with (archive.HERE / "epochs.csv").open() as file:
        for row in csv.DictReader(file):
            times[row["name"]].append(float(row["hjd"]))
    for q, slots in app.SLOTS.items():
        for j, band in enumerate(app.BANDS):
            total = sum(
                app.size(band, t[-1] - t[0], slot) for t in times.values() for slot in slots
            )
            assert total == study.TOTALS[q][j]
    assert sum(study.TOTALS[4]) == 1_715_800_744
    plan = app.search(archive.HERE / "epochs.csv", study.TARGETS[0], density=4, plan=True)
    assert plan["trials"] == dict(short=7280041, long=43680245)


def test_balance_and_failures():
    assert len(study.PLAN) == 33 and len({tuple(x) for x in study.PLAN[:4]}) == 4
    for start in range(0, 32, 4):
        sequences = study.PLAN[start : start + 4]
        assert all(order[-1] == "extra" for order in sequences)
        assert all(set(items) == set(ARMS) for items in list(zip(*sequences, strict=True))[:-1])
        assert Counter(k for row in sequences for k in pairwise(row[:4])) == Counter(
            permutations(ARMS, 2)
        )
    assert len(study.keys("extra")) == 6
    assert set(study.keys("stock")).isdisjoint(study.keys("extra"))
    assert set(study.keys("extra")) | set(study.keys("control")) == set(study.keys("rust"))
    for slot in (-1, 4):
        with pytest.raises(ValueError, match="slot"):
            app.size("short", 1, slot)
    with pytest.raises(ValueError, match="density"):
        app.search(None, "invalid", density=3)
    with pytest.raises(ValueError, match="span"):
        app.prepare(np.array([0.0, 1e-9]), np.ones(2), "short", 3)
