"""Survey membership, photometric cuts, harmonic scoring and two-band calls."""

import csv
import json
from collections import Counter

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.keller_sample.archive import HERE, catalog, in_window
from docs.benchmarks.keller_sample.scoring import distances, labels, score
from examples import keller_population as example


def test_windows_and_programs():
    def select(band="zg", program=1, mjd=58194, flag=0):
        return in_window(
            dict(filtercode=band, programid=str(program), mjd=str(mjd), catflags=str(flag))
        )

    assert select() and select("zr", 1, 58848, 4096) and select("zi", 3, 58483, 32767)
    assert not select("zi", 1) and not select(flag=32768)
    assert not select(program=2, mjd=58483.001) and not select(mjd=58848.001)
    assert not select(mjd=58193.999) and not select(program=4)


def test_fixed_population():
    entries = catalog()
    raw = json.loads((HERE / "provenance.json").read_bytes())
    stats = Counter()
    clear = Counter()
    with (HERE / "epochs.csv").open() as f:
        for row in csv.DictReader(f):
            assert in_window(row)
            stats[row["name"]] += 1
            clear[row["name"]] += int(row["catflags"]) == 0
    assert set(raw) == {r["name"] for r in entries} == set(stats)
    assert sum(v["returned"] for v in raw.values()) == 75945
    assert sum(stats.values()) == 20879 and sum(clear.values()) == 20604
    assert clear["J0219+4623"] == 0
    for row in entries:
        key = row["name"]
        assert labels(key)["keller"] == float(row["period_days"])
        assert stats[key] == raw[key]["used"] >= 100 and clear[key] == raw[key]["clear"]
        if row["table"] == "A4":
            assert "burdge" in labels(key)


def test_harmonic_and_tie_are_separate():
    target = "J1637+4917"
    truth = labels(target)["keller"]
    grid = {
        "long": dict(peak=1, df=0.01, ties=[{"days": truth / 2}, {"days": truth}]),
        "short": dict(peak=0.5, df=0.04, ties=[{"days": 0.009}]),
    }
    s = score(target, grid)
    assert s["selected"] == "long"
    a = s["labels"]["keller"]
    assert not a["direct"] and a["harmonic"] == 2 and a["closest_equal"][0] == 0
    grid["short"]["peak"] = 1.0
    assert score(target, grid)["selected"] == "short"
    assert distances(1 / 32, 1 / 8, 1) == [24, 16, 0]
    assert distances(1 / 9, 1 / 8, 1)[0] == 1


def test_faint_cut_uses_magnitude_sign():
    x = np.r_[np.zeros(95), -np.ones(5)]
    assert example.cuts(x, np.full(100, 0.01))["accepted"]
    assert not example.cuts(x[:-1], np.full(99, 0.01))["accepted"]
    assert not example.cuts(-x, np.full(100, 0.01))["accepted"]
    with pytest.raises(ValueError, match="constant"):
        example.cuts(np.ones(100), np.ones(100))


@pytest.mark.parametrize("band", example.BANDS)
def test_public_call_on_small_grids(band):
    rng = np.random.default_rng(383)
    t = np.sort(rng.uniform(0, 365, 259))
    flux = rng.normal(size=len(t))
    model = BoxLeastSquares(t, flux)
    p = np.linspace(0.004, 0.01, 83) if band == "short" else np.linspace(0.01, 0.1, 131)
    widths = np.array([0.0005, 0.0009])
    stock = example.peak(model, t, p, widths)
    import rastropy as rt

    with rt.accelerate_transit_search(workers=1):
        fast = example.peak(model, t, p, widths)
    assert example.candidate(fast) == example.candidate(stock)
    assert stock[1] == fast[1]
    for key in stock[0]:
        if key != "objective":
            assert stock[0][key].tobytes() == fast[0][key].tobytes()
    assert fast[2].tobytes() == stock[2].tobytes()
