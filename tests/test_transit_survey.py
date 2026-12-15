"""Check transit survey sampling, job balance, downstream outputs and audit rejects."""

import copy
from collections import Counter

import numpy as np
import pytest

from benchmarks import transit_survey as survey


def test_chosen_objects_and_visit_order():
    i = np.arange(5 * 66)
    rows = i // 66
    valid = (i != 67) & (i < 327)
    arrays = dict(
        object_row=rows,
        objectid=77 - rows,
        filterid=np.where(rows == 0, 1, 2),
        valid=valid,
        hmjd=i[::-1],
        mag=i,
        magerr=i * 0.01,
    )
    chosen = survey.select(arrays, 3)
    assert [key for key, _ in chosen] == [76, 75, 74]
    assert [a.shape for _, a in chosen] == [(3, 65), (3, 66), (3, 66)]
    np.testing.assert_array_equal(chosen[0][1][0], i[::-1][valid & (rows == 1)])
    with pytest.raises(ValueError, match="insufficient"):
        survey.select(arrays, 4)


@pytest.mark.parametrize("tier", survey.TIERS)
def test_paired_order_balance(tier):
    jobs = list(survey.schedule(tier))
    assert jobs[:4] == [(0, arm) for arm in survey.ARMS]
    for i in range(1, 9):
        assert sorted(arm for j, arm in jobs if j == i) == sorted(survey.ARMS)
    for slot in range(4):
        assert Counter(arm for _, arm in jobs[4 + slot :: 4]) == dict.fromkeys(survey.ARMS, 2)


def test_real_power_and_changed_output(tmp_path, monkeypatch):
    rng = np.random.default_rng(49)
    star = np.array([rng.uniform(55000, 57000, 81), rng.normal(15.0, 0.05, 81), np.full(81, 0.1)])
    # Exercise public grid creation, both downstream model calls and hashing.
    monkeypatch.setattr(survey, "TRIALS", 12)
    curves = [(927, star)]
    result = survey.search(curves)
    before = survey.state(result)
    result[0][-1][0] += 1.0
    assert survey.state(result)["sha256"] != before["sha256"]
    f = tmp_path / "stars.npz"
    np.savez(f, **{"927": star})
    current = survey.worker(f, "medium", "current")
    assert current["output"] == before
    native = {"current": current["native"]}
    survey.check_row(current, current, "medium", "current", native)
    for field, value in [
        ("output", survey.state(result)),
        ("input", "00"),
        ("native", None),
        ("elapsed_ns", 0),
        ("rss_kib", -1),
        ("calls", 0),
        ("warnings", ["unexpected"]),
        ("versions", []),
    ]:
        altered = copy.deepcopy(current)
        altered[field] = value
        with pytest.raises(ValueError):
            survey.check_row(altered, current, "medium", "current", native)


def test_grid_size_matches_literal_windows(monkeypatch):
    monkeypatch.setattr(survey, "TRIALS", 12)
    periods, durations = survey.grid()
    step = durations.min().to_value("day") / 10
    windows = 0
    for p in periods.to_value("day"):
        n = int(np.ceil(p / step)) + 10
        for d in durations.to_value("day"):
            windows += len(range(n - round(d / step) + 1))
    assert survey.counts([64, 65])["reference_windows"] == 2 * windows
