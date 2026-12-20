"""A controlled CPU check of storing only BLS frequencies at lower precision."""

import copy
from collections import Counter
from struct import pack, unpack

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

import rastropy as rt
from benchmarks.keller_bls import BANDS, grid
from docs.benchmarks.bls_precision import study
from docs.benchmarks.eclipse_grid.study import SCIENCE, digest
from docs.benchmarks.eclipse_grid.worker import outcome, snapshot
from examples import keller_population as app


def single(x):
    """An independent scalar IEEE 754 conversion, without NumPy casts."""
    return unpack(">f", pack(">f", x))[0]


@pytest.mark.parametrize("band", list(BANDS))
@pytest.mark.parametrize("baseline", [1.0, 365.0, 655.36, 656.0, 730.0, 780.0])
def test_collisions_and_loss_in_grid_units(band, baseline):
    lo, hi, *_ = BANDS[band]
    df = 0.0005 / (hi * baseline)
    end = int(np.floor((hi / lo - 1) / 0.0005 * baseline))
    ids = np.arange(end - 1023, end + 1)
    p = 1.0 / np.minimum(1.0 / lo, 1.0 / hi + ids * df)
    before = p.tobytes()
    q, record = study.projection(p, df)
    scalar = [single(1.0 / float(v)) for v in p]
    assert p.tobytes() == before and not np.shares_memory(p, q)
    assert q.tolist() == [1.0 / v for v in scalar]
    assert q.tobytes() == study.projected_at(band, df, ids.tolist()).tobytes()
    assert record["original"] == digest(p)
    assert record["binary32"] == digest(np.array(scalar, dtype=np.float32))
    assert record["trials"] == 1024
    assert record["duplicates"] == sum(k - 1 for k in Counter(scalar).values())
    assert record["max_steps"] == max(
        abs(1.0 / float(x) - y) / df for x, y in zip(p, scalar, strict=True)
    )
    assert (record["duplicates"] > 0) == (band == "long" and baseline > 655.36)


def test_midpoint_round_to_even_and_duplicate_order():
    # The two central frequencies round to the same value. Compare
    # with an independent scalar cast after the reciprocal round trip.
    ulp = 2**-17
    f = 80.0 + ulp * np.array([-0.75, -0.5, 0.0, 0.5, 0.75, 1.5, 2.5])
    p = 1.0 / f
    projected, info = study.projection(p, ulp / 4)
    expected = [single(1.0 / float(v)) for v in p]
    assert projected.tolist() == [1.0 / v for v in expected]
    assert np.all(np.diff(projected) <= 0)
    assert info["duplicates"] == len(f) - len(set(expected))
    assert single(80.0 + ulp * 0.5) == 80.0
    assert single(80.0 + ulp * 1.5) == 80.0 + 2 * ulp


def test_collapsed_trials_around_chunk_boundary_keep_positions():
    rng = np.random.default_rng(936)
    t = np.sort(rng.uniform(0, 730.0, 64))
    flux = rng.normal(size=len(t))
    periods = 1.0 / (81.0 + np.arange(100_009) * 2.0**-21)
    cast, _ = study.projection(periods, 2.0**-21)
    assert cast[99_999] == cast[100_000]
    model = BoxLeastSquares(t, flux)
    options = ([0.0005, 0.0007],)
    before = cast.tobytes()
    reference = model.power(cast, *options)
    with rt.accelerate_transit_search(workers=1) as scope:
        fast = model.power(cast, *options)
    assert cast.tobytes() == before
    assert (scope.accepted, scope.declined, scope.restored) == (1, 0, True)
    assert fast.objective == reference.objective
    for field in SCIENCE:
        assert fast[field].tobytes() == reference[field].tobytes()
    assert int(fast.power.argmax()) == int(reference.power.argmax())


@pytest.mark.parametrize("band", ["short", "long"])
def test_reconstruct_ties_masks_and_grid_state(band):
    rng = np.random.default_rng(92)
    times = np.r_[0.0, np.sort(rng.uniform(0, 0.3, 85)), 0.3]
    flux = rng.normal(size=times.size)
    model = BoxLeastSquares(times, flux)
    raw, widths, df = grid(band, 0.3)
    p, info = study.projection(raw, df)
    args = (model, times, flux, p, widths)
    before = snapshot(*args)
    fit = app.peak(model, times, p, widths)
    b = outcome((*args, df, 0.01, None), fit, before)
    b.update(projection=info, candidate=app.candidate(fit))
    for full in (True, False):
        study.check_peak(times, flux, band, b, full)
    for key in ["observation", "grid", "tie", "mask", "duration"]:
        bad = copy.deepcopy(b)
        if key == "observation":
            bad["state"] = "0" * 64
        elif key == "grid":
            bad["projection"]["binary32"] = "1" * 64
        elif key == "tie":
            bad["ties"][0]["days"] *= 1.0001
        elif key == "mask":
            bad["ties"][0]["mask"] = "1" * 64
        else:
            bad["widths"][0] *= 1.001
        with pytest.raises(ValueError):
            study.check_peak(times, flux, band, bad, True)


def test_invalid_original_order():
    with pytest.raises(ValueError, match="ordering"):
        study.projection(np.array([0.01, 0.01, 0.02]), 1.0)
