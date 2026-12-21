"""Check the decision rule and resampling on data constructed independently of the timings."""

import csv
import io
from copy import deepcopy

import numpy as np
import pytest

from docs.benchmarks.bls_complete import allocations, analysis, reference, study, verify
from docs.benchmarks.development275.schedule import ROOT, sha


def runner(shard, ready=True):
    row = dict(shard=shard, run="run", hardware=dict(eligible=ready))
    if not ready:
        return row
    visits = []
    # Synthetic observations with a 3:2 gain and stable repeats.
    for i, setting, arm in study.schedule(shard, False):
        unit = (i + 1) * (3 if arm in study.ARMS[:2] else 2)
        visits.append(
            dict(
                arm=arm,
                index=i,
                setting=setting,
                timings={k: dict(cpu=unit, wall=unit * 2) for k in analysis.STAGES},
                wide=0,
                kib=500 + i,
                outcome="example",
            )
        )
    return dict(row, visits=visits, dense=4 * reference.DENSE if shard == 0 else 0)


@pytest.fixture(scope="module")
def data():
    first = [runner(i, i < 4) for i in range(5)]
    other = [runner(4, False), runner(4)]
    return analysis.compare(first, other)


def test_frozen_followup_protocol():
    for path, expected in allocations.PROTOCOL.items():
        assert sha(ROOT / path) == expected
    with pytest.raises(ValueError, match="six absent"):
        verify.inspect({}, 3, run=allocations.SUPPLEMENT[0][0])


def test_per_job_draws_equal_slices_of_joint_draws():
    original = analysis.draws(list(range(33)))
    np.testing.assert_array_equal(original, analysis.sample.intervals())
    first = np.asarray([i for i in range(33) if i % 5 < 4])
    np.testing.assert_array_equal(first[analysis.draws(first)], original[:, :27])
    for i in range(5):
        ids = np.arange(i, 33, 5)
        group = analysis.draws(ids)
        assert group.shape == (10_000, len(ids))
        np.testing.assert_array_equal(ids[group], original[:, original[0] % 5 == i])
    for bad in (list(range(32)), [4, 4, 9, 14, 19, 24, 29], list(range(29, 0, -5))):
        with pytest.raises(ValueError, match="strata"):
            analysis.draws(bad)


def test_stop_at_first_eligible_job_and_never_repeat_completed_work():
    initial = [runner(i, i < 4) for i in range(5)]
    missing = [runner(4, False) for _ in range(3)]
    assert list(allocations.groups(initial, missing)) == ["initial"]
    with pytest.raises(ValueError, match="six-system jobs"):
        allocations.groups(initial, [*missing, runner(4)])
    with pytest.raises(ValueError, match="six-system jobs"):
        allocations.groups(initial, [runner(0)])
    for later in [runner(4), runner(4, False)]:
        with pytest.raises(ValueError, match="repeat"):
            allocations.groups(initial, [runner(4), later])
    initial[4] = runner(4)
    with pytest.raises(ValueError, match="repeat"):
        allocations.groups(initial, [runner(4)])
    initial[4]["visits"].pop()
    with pytest.raises(ValueError, match="complete job"):
        allocations.groups(initial, [])


def test_select_all_and_only_complete_jobs(data):
    metrics, observations = data
    groups = metrics["groups"]
    assert [len(g["stars"]) for g in groups.values()] == [27, 6, 33]
    assert [g["observations"] for g in groups.values()] == [432, 96, 528]
    full = groups["combined"]["settings"]
    for key in analysis.KEYS:
        for clock in ("wall", "cpu"):
            stats = full[key][clock]
            factor = (2 if clock == "wall" else 1) * (4 if key == "all" else 1)
            assert stats["totals"]["avx2"] == sum(range(34)) * 15 * factor
            assert stats["totals"]["wide"] == sum(range(34)) * 10 * factor
            for name in ("sum", "median"):
                assert stats[name] == {
                    "decision": "Faster",
                    "ratio": [1.5] * 3,
                    "controls": [[1.0] * 3, [1.0] * 3],
                }
    assert metrics["candidates"] == dict.fromkeys(study.SETTINGS, True)
    exported = list(csv.DictReader(io.StringIO(analysis.table(observations).decode())))
    assert len(exported) == 528 and all(int(x["wall_ns"]) == 2 * int(x["cpu_ns"]) for x in exported)
    with pytest.raises(ValueError, match="one observation"):
        analysis.units([observations[0], *observations])
    with pytest.raises(ValueError, match="one observation"):
        analysis.units(observations[1:])


@pytest.mark.parametrize("arm", [1, 3])
def test_bad_repeats_withhold_both_estimators(arm):
    matrix = np.tile([100, 100, 25, 25], (33, 1))
    matrix[:, arm] *= 2
    indices = analysis.draws(list(range(33)))
    for metric in ("sum", "median"):
        stats = analysis.paired(matrix, indices, metric)
        assert stats["decision"] == "Withheld" and stats["ratio"] is None


def test_distinguish_total_gain_from_typical_slowdown():
    matrix = np.tile([1, 1, 2, 2], (33, 1))
    matrix[:5] = (10000, 10000, 100, 100)
    indices = analysis.draws(list(range(33)))
    total = analysis.paired(matrix, indices, "sum")
    med = analysis.paired(matrix, indices, "median")
    assert total["decision"] == "Faster" and total["ratio"][0] == 50028 / 556
    assert med["decision"] == "Slower" and med["ratio"][0] == 0.5


@pytest.mark.parametrize("where", ["job", "full"])
@pytest.mark.parametrize("metric", ["sum", "median"])
def test_no_promotion_if_cpu_slower(data, where, metric):
    summary = deepcopy(data[0])
    jobs = list(summary["jobs"].values())
    first = summary["groups"]["initial"]
    full = summary["groups"]["combined"]
    target = jobs[3] if where == "job" else full
    with pytest.raises(ValueError, match="complete sample"):
        analysis.qualify_setting(first, jobs, "snr")
    assert not analysis.qualify_setting(None, jobs, "snr")
    target["settings"]["snr"]["cpu"][metric]["decision"] = "Slower"
    assert not analysis.qualify_setting(full, jobs, "snr")
    assert analysis.qualify_setting(full, jobs, "weighted_snr")
    with pytest.raises(ValueError, match="scientific setting"):
        analysis.qualify_setting(full, jobs, "all")
