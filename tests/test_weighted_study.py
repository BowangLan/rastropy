"""Test the experimental comparison independently of the weighted kernel corpus."""

from copy import deepcopy

import numpy as np
import pytest
from astropy.timeseries import BoxLeastSquares

import rastropy as rt
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from docs.benchmarks.weighted_bls import study, worker
from examples.compare_bls_scores import peak


def test_same_arm_order_and_trial_counts_for_both_scores():
    n = periods = 0
    for objective in study.OBJECTIVES:
        visits = []
        for shard in range(5):
            batch = study.plan(objective, shard)
            assert study.plan(objective, shard, True) == batch[:1]
            visits.extend(batch)
        assert sorted(visits) == [[i, arms] for i, arms in enumerate(study.timing.PLAN)]
        assert sum(len(arms) for i, arms in visits) == 198
    for i in range(33):
        series = study.read(i, False)
        _, old = study.prepare(i, False)
        assert canonical(study.metadata(i, False, series)) == canonical(old)
        n += len(series.time)
        for lo, hi, *_ in study.BANDS.values():
            periods += int(np.floor((hi / lo - 1) / 0.0005 * np.ptp(series.time))) + 1
    assert n == 20879 and periods == 428950215 and periods * 12 == 5147402580


@pytest.mark.parametrize(
    "objective,shard,practice",
    [
        ("power", 1, False),
        ("snr", True, False),
        ("snr", -1, False),
        ("likelihood", 5, True),
        ("likelihood", 2, 1),
    ],
)
def test_skip_invalid_requests(objective, shard, practice):
    with pytest.raises(ValueError):
        study.plan(objective, shard, practice)


def compressed():
    t, x, error, info = study.read(0, False)
    return study.base.signals.LightCurve(t * (0.003 / t[-1]), x, error, info)


@pytest.mark.parametrize("objective", study.OBJECTIVES)
@pytest.mark.parametrize("key", study.BANDS)
def test_uncertainty_is_part_of_the_fit_and_the_snapshot(objective, key):
    s = compressed()
    t, x, e = s[:3]
    stock, cost = worker.search(s, key, objective, None)
    measured, other = worker.search(s, key, objective, rt)
    assert cost["route"] is None and other["route"] == [1, 0, 1, True]
    assert canonical(stock) == canonical(measured)
    study.check_band(key, measured, s, objective)
    p, w, _ = study.grid(key, np.ptp(t))
    model = BoxLeastSquares(t, x, dy=e)
    assert stock["state"] == digest(canonical(snapshot(model, t, x, p, w)[0]))
    original = peak(model, t, p, w, objective)[0]
    unit = peak(BoxLeastSquares(t, x), t, p, w, objective)[0]
    assert stock["sha256"]["power"] == digest(original.power) != digest(unit.power)
    for changed, rule in (
        (dict(df=0.0), "spacing"),
        (dict(winner=-1), "maximum"),
        (dict(input_sha256="0" * 64), "input order"),
        (dict(no_fit=[stock["winner"]]), "no missing"),
        (dict(sha256=stock["sha256"] | {"mask": "0" * 64}), "mask"),
        (dict(candidate=stock["candidate"] | {"in_transit": -1}), "membership"),
    ):
        with pytest.raises(ValueError, match=rule):
            study.check_band(key, stock | changed, s, objective)
    alt = "snr" if objective == "likelihood" else "likelihood"
    with pytest.raises(ValueError, match="objective"):
        study.check_band(key, stock, s, alt)


def test_uniform_error_rescaling_preserves_winner_and_rescales_power():
    s = compressed()
    other = deepcopy(s)
    other.error[:] *= 2
    a = study.metadata(0, True, s)
    b = study.metadata(0, True, other)
    assert a["dy"] != b["dy"] and a["fingerprint"] != b["fingerprint"]
    for objective, scale in (("snr", 2), ("likelihood", 4)):
        left = worker.search(s, "short", objective, None)[0]
        right = worker.search(other, "short", objective, None)[0]
        assert left["state"] != right["state"]
        assert left["input_sha256"] == right["input_sha256"]
        assert left["winner"] == right["winner"] and left["ties"] == right["ties"]
        assert left["peak"] == right["peak"] * scale
    other.error[2] = 0
    with pytest.raises(ValueError, match="uncertainties"):
        study.metadata(0, True, other)
