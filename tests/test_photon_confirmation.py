"""The held-out trial must preserve its slice, stock controls and decision rule."""

import copy
from collections import Counter
from contextlib import nullcontext

import numpy as np
import pytest
from astropy.io import fits

import rastropy as r
from benchmarks import photon_confirmation as trial


def test_disjoint_observations_and_real_histogram(tmp_path):
    values = np.random.default_rng(24).exponential(size=720).astype(">f4")
    path = tmp_path / "photons.fits"
    table = fits.BinTableHDU.from_columns(
        [fits.Column(name="ENERGY", format="E", unit="MeV", array=values)], name="EVENTS"
    )
    table.writeto(path)
    reference = trial.measure(path, nullcontext, 200, 512)["output"]
    trial.primary.check_output(reference, "spectrum", 512)
    assert reference["input"][-1] == trial.primary.array(values[200:712])[-1]
    assert reference["input"][-1] != trial.primary.array(values[:512])[-1]
    with r.capture_dispatch() as calls:
        actual = trial.measure(path, r.accelerate_bayesian_blocks, 200, 512)["output"]
    assert actual == reference
    assert calls["stats.bayesian_blocks", "rust", ""] == 1
    with pytest.raises(ValueError, match="extent"):
        trial.measure(path, nullcontext, 209, 512)


def test_balanced_order_and_sizes():
    plan = list(trial.plan())
    assert plan[:2] == [[-1, "A"], [-1, "C"]]
    assert len(plan) == 218 and trial.SIZE == 16384 and trial.START == 3000000
    for k in range(12):
        jobs = plan[2 + 18 * k : 2 + 18 * (k + 1)]
        assert [j[0] for j in jobs] == list(np.repeat(np.arange(k * 6, k * 6 + 6), 3))
        for column in range(3):
            assert Counter(j[1] for j in jobs[column::3]) == dict(A=2, B=2, C=2)


@pytest.fixture(scope="module")
def records():
    def signature(kind, n):
        return [kind, [n], [8], 1287, "b" * 64]

    n = trial.SIZE
    payload = dict(
        events=n,
        points=n,
        unique=n - 3,
        blocks=28,
        input=signature(">f4", n),
        weights=None,
        edges=signature("<f8", 29),
        counts=signature("<i8", 28),
        table_class="QTable",
        columns=[
            [k, "Quantity", u, signature("<f8", 28)]
            for k, u in zip(
                ["lo", "hi", "counts", "density"], ["MeV", "MeV", "ct", "ct / MeV"], strict=True
            )
        ],
    )
    source = trial.code()
    return [
        dict(
            job=job,
            file=trial.DATA[trial.FERMI][0],
            start=trial.START,
            rows=n,
            build=["c" * 64] * 3 if job[1] == "C" else None,
            runner=source,
            runtime=["3.12.16", "7.2.4", "2.5.5", "x86_64", 1],
            dispatch=trial.EXPECTED if job == [-1, "C"] else [],
            ns=17 if job[0] < 0 else (1 if job[1] == "C" else 100),
            cpu_ns=100,
            peak_kib=200 if job[0] < 0 else 20,
            output=payload,
        )
        for job in trial.plan()
    ]


def test_eligibility_at_limit_omits_gates(records):
    result = trial.audit(records)
    assert result["qualifies"] and result["stable"]
    assert result["ratio_ci"] == [100.0, 100.0] and result["control_ci"] == [1.0, 1.0]
    assert result["peak_kib"] == [20, 20, 20]


@pytest.mark.parametrize(
    "kind", ["slice", "order", "runtime", "drift", "content", "missing", "dispatch", "timing"]
)
def test_reject_tampering(records, kind):
    rows = list(records)
    row = rows[-1] = copy.deepcopy(rows[-1])
    if kind == "slice":
        row["start"] += 1
    elif kind == "order":
        rows[-1], rows[-2] = rows[-2], rows[-1]
    elif kind == "runtime":
        row["runtime"][-1] += 1
    elif kind == "drift":
        row["build"][0] = "a" * 64
    elif kind == "content":
        row["output"]["edges"][-1] = "e" * 64
    elif kind == "missing":
        rows.pop()
    elif kind == "dispatch":
        row["dispatch"] = trial.EXPECTED
    elif kind == "timing":
        row["ns"] = 0
    with pytest.raises(ValueError):
        trial.validate(rows)


def test_cycle_bootstrap_catches_temporal_drift_without_changing_the_median(monkeypatch):
    monkeypatch.setattr(trial, "SAMPLES", 4096)
    times = np.tile([200.0, 200.0, 1.0], (72, 1))
    times[:30, 1] = 100
    result = trial.estimate(times)
    assert result["ratio"] == 200 and result["control"] == 1
    assert result["control_ci"] == [1.0, 2.0]
    assert not result["qualifies"] and not result["stable"]
    times[:] = [99.0, 99.0, 1.0]
    assert not trial.estimate(times)["qualifies"]
    # Whole cycles retain the correlation of A, B and C through changing loads.
    common = times * np.arange(1, 73)[:, None]
    assert trial.estimate(common)["ratio_ci"] == [99.0, 99.0]
    with pytest.raises(ValueError, match="times"):
        trial.estimate(times[:-1])
