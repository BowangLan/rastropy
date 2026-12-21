"""A small replay of all phase switches and independent mask checks on J1637."""

import csv
import itertools
import json
import math
import platform
from fractions import Fraction

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy as rt
from docs.benchmarks.doctor_check import (
    arithmetic,
    downloads,
    phase_data,
    round_grid,
    switches,
    windows,
)
from docs.benchmarks.doctor_check.catalog import HERE
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.weighted_bls import audit, study


@pytest.fixture(scope="module")
def records():
    return phase_data.load()


def test_recompute_full_figures_and_masks(records):
    meta, points = records
    assert len(points["observations"]) == 897 and len(points["trials"]) == 460
    assert sum(t["changed"] > 0 for t in points["trials"]) == 449
    assert sum(t["changed"] for t in points["trials"]) == 3583
    assert sum(x["periods"] for x in meta["fields"].values()) == 12740073
    assert sum(x["changed"] for x in meta["fields"].values()) == 2704952
    assert max(t["changed"] for t in points["trials"]) == 28
    for k, b in meta["fields"].items():
        assert b["ranks"]["100"] == {"same_trials": 100, "same_positions": 100}
        assert b["ranks"]["1000"]["same_positions"] == (1000 if k == "short" else 904)
        assert b["ranks"]["1000"]["same_trials"] == 1000
    sample = points["trials"][0]
    assert (
        sample["fitted"],
        windows.count(sample, 6),
        windows.count(sample, 2),
        windows.count(sample, 4),
    ) == (48, 43, 4, 3)
    assert (HERE / "compare.html").read_text() == (HERE / "window_view.html").read_text().replace(
        "__DATA__", canonical(points).decode()
    )
    for mobile in (False, True):
        path = HERE / ("windows-mobile.svg" if mobile else "windows.svg")
        assert path.read_text() == windows.diagram(sample, mobile)


def test_local_astropy_and_native_for_every_switched_fit(records):
    curve, _ = study.prepare(0, False)
    model = BoxLeastSquares(*curve[:3])
    before = methods.bls_impl
    for key, (p, widths, rows) in switches.select(curve, HERE).items():
        orig = p.copy(), widths.copy()
        stock = model.power(p, widths, objective="snr", method="fast")
        with rt.accelerate_transit_search(workers=1) as scope:
            rust = model.power(p, widths, objective="snr", method="fast")
        assert methods.bls_impl is before
        assert (scope.accepted, scope.declined, scope.restored) == (1, 0, True)
        assert all(np.array_equal(a, b) for a, b in zip(orig, (p, widths), strict=True))
        assert all(stock[k].tobytes() == rust[k].tobytes() for k in SCIENCE)
        # The position of the reference compiler switches can be tested
        # independently from matching the locally installed Astropy.
        if platform.system() == "Linux" and platform.machine() == "x86_64":
            values = json.loads((HERE / "switches.json").read_bytes())
            for field in SCIENCE[1:]:
                assert digest(stock[field]) == values["trials"][0]["bands"][key]["fields"][field]
        expected = [r for r in records[1]["trials"] if r["band"] == key]
        assert len(expected) == len(rows) == len(stock.power)
        for j, details in enumerate(expected):
            values = stock.transit_time[j], stock.power[j]
            exact = [k for k in ("x86", "arm") if float(rows[j][k + "_center"]) == values[0]]
            assert len(exact) == 1 and float(rows[j][exact[0] + "_snr"]) == values[1]
            mask = model.transit_mask(curve.time, p[j], stock.duration[j], values[0])
            bit = 2 if exact[0] == "x86" else 4
            assert np.flatnonzero(mask).tolist() == [
                i for i, _, code in details["points"] if code & bit
            ]


def fused(a, b, c):
    return float(Fraction(float(a)) * Fraction(float(b)) + Fraction(float(c)))


@pytest.mark.parametrize("band,trial", [("short", 8002), ("long", 1750345), ("long", 4993327)])
def test_scalar_replays_on_both_sides_of_padding(monkeypatch, band, trial):
    # Check 0 versus the first copied cell, a second padded cell, and
    # the largest change (one bin before the first copied cell).
    monkeypatch.setattr(math, "fma", fused, raising=False)
    with (HERE / "phase_choices.csv").open() as f:
        (row,) = [r for r in csv.DictReader(f) if r["band"] == band and int(r["trial"]) == trial]
    curve, _ = study.prepare(0, False)
    params = json.loads((HERE / "downloads/7/x86312.json").read_bytes())
    widths = params["stock"]["science"]["bands"][band]["widths"]
    p = float(row["period"])
    starts = set()
    fingerprints = set()
    for name, use in (("x86", False), ("arm", True)):
        result = audit.replay(*curve[:3], p, widths, "snr", fused=use)
        assert result["power"] == float(row[name + "_snr"])
        assert result["start"] == int(row[name + "_bin"])
        assert result["center"] == float(row[name + "_center"])
        assert result["duplicated"] == 0
        assert result["in_transit"] == int(row[name + "_mask"])
        starts.add(result["start"])
        fingerprints.add(result["bin_digest"])
        recovered = switches.identify(p, phase_data.STEP, result["duration"], result["center"], use)
        assert recovered == (result["start"], 10)
    assert len(starts) == 2 and len(fingerprints) == 1


def test_missing_fma_is_explicit(monkeypatch):
    monkeypatch.delattr(math, "fma", raising=False)
    t = np.arange(4.0)
    with pytest.raises(ValueError, match="3.13"):
        audit.replay(t, t, None, 1.0, [0.01], "snr", fused=True)


def test_top_power_ranking_is_stable_through_ties():
    for values in itertools.product((-1.0, -0.0, 0.0, 1.0), repeat=4):
        order = sorted(range(4), key=lambda i: -values[i])
        for n in range(1, 5):
            assert round_grid.sorted_top(np.array(values), n).tolist() == order[:n]
    x = np.array([0.0, -0.0, 4.0])
    assert round_grid.describe(x, abs(x))["count"] == 1
    for a, k in ((x, 0), (x, 4), (x[None], 3), (np.array([1, np.nan]), 1)):
        with pytest.raises(ValueError, match="ordered"):
            round_grid.sorted_top(a, k)


@pytest.mark.parametrize("change", ["choices", "active", "fields", "flags", "grid", "mask"])
def test_reject_changed_explanation(change):
    grids = downloads.read()[2]
    table = json.loads((HERE / "switches.json").read_bytes())
    explanation = json.loads((HERE / "rounding.json").read_bytes())
    entry = table["trials"][-1]
    if change == "choices":
        entry["bands"]["short"]["choices"] = "X" * 322
    elif change == "active":
        entry["build"]["active"].remove("bin")
    elif change == "fields":
        entry["bands"]["long"]["fields"]["power"] = "0" * 64
    elif change == "flags":
        entry["build"]["flags"].append("-ffast-math")
    elif change == "grid":
        grids["arm"]["bands"]["long"]["winner"] += 1
    else:
        explanation["fields"]["short"]["final_rounding"]["changed_cells"] = 1
    with pytest.raises(ValueError):
        phase_data.validate(table, explanation, grids)


def test_only_known_edits_to_the_temporary_c_source():
    src = arithmetic.variant(())
    assert digest(src) == arithmetic.SOURCE
    for name in arithmetic.STEPS:
        data = arithmetic.variant((name,))
        assert sum(a != b for a, b in zip(src.splitlines(), data.splitlines(), strict=True)) == 1
    with pytest.raises(ValueError, match="operations"):
        arithmetic.variant(("bin", "bin"))
    with pytest.raises(ValueError, match="operations"):
        arithmetic.variant(("invalid",))
