"""Keep the statistic controlled and the injection comparison paired."""

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import methods

import rastropy as rt
from docs.benchmarks.bls_objective import study, worker
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.eclipse_selection.completion import bridge, ties
from examples import compare_bls_scores as example
from examples import keller_population as app


def test_same_period_requires_refitting_the_phase_and_width():
    before = methods.bls_impl
    stock = example.compare()
    accelerated = example.compare(rust=True)
    assert methods.bls_impl is before
    assert canonical(stock) == canonical(accelerated)
    assert list(stock) == ["likelihood", "snr"]
    t, x, p, w = example.demonstration()
    model = BoxLeastSquares(t, x)
    default = model.power(p, w, oversample=4)
    assert np.all(default.duration == 7 / 8)
    assert np.all(default.power == stock["likelihood"]["power"])
    for objective, width, members in (("likelihood", 7 / 8, 56), ("snr", 1 / 8, 8)):
        result = stock[objective]
        assert result["index"] == 0 and result["days"] == 1
        assert result["duration"] == width and result["in_transit"] == members
        assert result["accepted"] is (members == 8)
    assert stock["snr"]["power"] > max(default.depth_snr)


def test_all_scenarios_paired_without_changing_the_prior_orders():
    def flatten(group):
        return sorted(
            row for shard in range(study.PARTS[group]) for row in study.plan(group, shard)
        )

    known = flatten("known")
    assert len(known) == 33
    for index, row in enumerate(known):
        assert row == (index, "known", study.timing.PLAN[index])
        assert set(row[2]) == set(study.timing.ARMS)
    gaia = flatten("gaia")
    expect = sorted(
        (i, case, list(arms))
        for shard in range(study.gaia.SHARDS)
        for i, case, arms in study.gaia.schedule(shard)
    )
    assert gaia == expect and len(gaia) == 64 * 6
    assert len({(i, c) for i, c, _ in gaia}) == len(gaia)
    assert sum(order[0] == "rust" for _, _, order in gaia) == 192
    assert len(study.plan("known", 0, True)) == 1 and len(study.plan("gaia", 0, True)) == 6


@pytest.mark.parametrize(
    "group,shard", [("known", -1), ("gaia", 22), ("other", 0), ("known", True)]
)
def test_reject_unknown_shard(group, shard):
    with pytest.raises(ValueError, match="job"):
        study.plan(group, shard)


def test_mixed_no_fit_grid_is_delegated_without_hiding_defined_fields():
    s, _ = study.prepare(19, "observed")
    model, grid, w, _ = app.prepare(s.time, s.flux, "short")
    missing = np.array([74892, 89455, 187669, 245920])
    p = grid[np.stack((missing, missing + 1), axis=1).ravel()]
    args = (s.time, s.flux, p, w)
    before = snapshot(model, *args)
    stock = example.peak(model, s.time, p, w, "snr")
    with rt.accelerate_transit_search(workers=1) as scope:
        candidate = example.peak(model, s.time, p, w, "snr")
    assert snapshot(model, *args) == before
    assert [scope.accepted, scope.declined, scope.last_workers, scope.restored] == bridge.DELEGATED
    (a, k, m), ids = bridge.defined(stock, args)
    (b, j, n), other = bridge.defined(candidate, args)
    assert k == j and np.array_equal(m, n)
    assert ids == other == [0, 2, 4, 6] and k not in ids
    assert digest(a.power) == digest(a.depth_snr)
    for field in SCIENCE:
        assert digest(a[field]) == digest(b[field])
        assert a[field][1::2].tobytes() == stock[0][field][1::2].tobytes()
    with pytest.raises(ValueError, match="no valid fitted window"):
        example.peak(model, s.time, p[::2], w, "snr")


@pytest.mark.parametrize("size", [8, 4097, 10001])
def test_compressed_masks_match_stock_including_tail_and_padding(size):
    t, x, _, w = example.demonstration()
    t, x = t[:-1].copy(), x[:-1].copy()
    model = BoxLeastSquares(t, x)
    p = np.ones(size)
    before = snapshot(model, t, x, p, w)
    answer = example.peak(model, t, p, w, "snr")
    result, k, mask = answer
    assert k == 0
    ids = np.arange(size)
    packed = worker.packed(model, t, result, ids, mask)
    payload = dict(
        sizes=[len(t), len(p), len(w)], ties=packed, winner=k, sha256=dict(mask=digest(mask))
    )
    expected = np.broadcast_to(np.packbits(mask, bitorder="little"), (size, 8))
    assert np.array_equal(ties.memberships(payload), expected)
    if size > ties.LIMIT:
        checked, missing = bridge.defined(answer, (t, x, p, w))
        doc = worker.record((model, t, x, p, w, 1.0), checked, before)
        assert not missing and doc["objective"] == "snr" and doc["ties"] == packed
        assert np.array_equal(ties.indices(doc), ids)


def test_mask_boundaries_and_wrap_match_astropy():
    centers = np.array([0.125, -0.125, 1.875, 4, 100])
    widths = np.array([0.125, 0.25, 0.5, 0.75, 0.5])
    periods = np.array([1.0, 0.5, 1.5, 4, 365.25])
    edges = np.r_[centers - widths / 2, centers + widths / 2]
    t = np.r_[edges, np.nextafter(edges, -np.inf), np.nextafter(edges, np.inf)]
    model = BoxLeastSquares(t, np.ones_like(t))
    got = worker.masks(t, periods, centers, widths)
    for i in range(len(periods)):
        expected = model.transit_mask(t, periods[i], widths[i], centers[i])
        assert np.array_equal(got[i], expected)
    assert not got[0, 0] and not got[0, len(centers)]
