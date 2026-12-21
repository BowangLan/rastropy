"""Compare equal work using ratios and equal budgets using signed time."""

import json
from copy import deepcopy

import numpy as np
import pytest

from docs.benchmarks.eclipse_budget import analysis as a
from docs.benchmarks.eclipse_budget import study, verify
from docs.benchmarks.eclipse_grid.study import SCIENCE, digest
from docs.benchmarks.eclipse_selection import sample
from docs.benchmarks.eclipse_selection.completion import ties


def panel(*, stock=12, cost=8, repeat=None):
    batches = []
    for index in range(8):
        methods = {}
        for arm in study.ARMS:
            factor = dict(stock_screen=stock, stock_all=100, rust_screen=2, rust_all=cost)
            value = factor[arm.removesuffix("_repeat")]
            if arm == "rust_all_repeat" and repeat:
                value = repeat
            # Each runner has a different amount of work. Verification is extra.
            x = value * (1 + index) * 10**9
            audit = (index + 2) * 10**9
            methods[arm] = {"cpu": dict(total=x + audit, audit=audit, work=x)}
        batches.append(dict(index=index, methods=methods))
    return batches


def test_measured_interval_excludes_only_explicit_checks():
    batches = panel()
    times = a.statistics(batches, "cpu")
    assert times["sums"]["stock_screen"]["work"] == 432 * a.SECOND
    assert times["sums"]["rust_all"]["work"] == 288 * a.SECOND
    assert times["policies"]["all"]["ratio"] == [12.5] * 3
    assert times["policies"]["screen"]["ratio"] == [6.0] * 3
    assert times["budget"]["saving"][0] == 144.0
    assert times["budget"]["decision"] == "Fits"
    assert "ratio" not in times["budget"]
    assert a.statistics(panel(cost=15), "cpu")["budget"]["decision"] == "Exceeds"
    assert a.statistics(panel(cost=12), "cpu")["budget"]["decision"] == "Inconclusive"
    with pytest.raises(ValueError, match="panel"):
        a.statistics(batches[:-1], "cpu")
    batches[5]["methods"]["rust_all"]["cpu"]["work"] += 1
    with pytest.raises(ValueError, match="time accounting"):
        a.statistics(batches, "cpu")


def test_withhold_affected_claims_when_one_repeat_moves():
    result = a.statistics(panel(repeat=10), "cpu")
    assert result["budget"]["decision"] == "Withheld"
    assert result["policies"]["screen"]["decision"] == "Faster"
    assert result["policies"]["all"]["decision"] == "Withheld"
    controls = [[1, 0.95, 1.05]] * 2
    assert a.budget_result([1, 0.001, 2], 0, controls) == "Fits"
    assert a.budget_result([1, 0, 2], 1, controls) == "Inconclusive"
    assert a.budget_result([-1, -2, -0.01], 0.01, controls) == "Inconclusive"
    assert a.budget_result([1, 0.01, 2], -0.01, controls) == "Inconclusive"


def test_bootstrap_once_per_runner_sum_before_division():
    sample = panel()
    visits = sample[-1]["methods"]
    for arm in ("rust_all", "rust_all_repeat"):
        visits[arm]["cpu"]["work"] += 200 * a.SECOND
        visits[arm]["cpu"]["total"] += 200 * a.SECOND
    costs = a.statistics(sample, "cpu")
    # Independent scalar enumeration of the same complete-batch resamples.
    ratios, margin = [], []
    for ids in np.random.default_rng(3922026).integers(0, 8, (10_000, 8)):
        expected = sum(int(i) + 1 for i in ids)
        actual = 8 * expected + 200 * sum(int(i == 7) for i in ids)
        ratios.append(100 * expected / actual)
        margin.append(12 * expected - actual)
    assert costs["policies"]["all"]["ratio"][0] == 3600 / 488
    assert costs["policies"]["all"]["ratio"][1:] == np.percentile(ratios, (2.5, 97.5)).tolist()
    assert costs["budget"]["saving"][1:] == np.percentile(margin, (2.5, 97.5)).tolist()
    assert costs["budget"]["decision"] == "Inconclusive"


@pytest.mark.parametrize("key", ["ties", "candidate", "state", "missing", "mask", *SCIENCE])
def test_cross_study_check_rejects_even_one_changed_result(key):
    earlier = json.loads((sample.HERE / "cohort00.json").read_bytes())
    group = earlier["pairs"][0]["science"]["bands"]["short"]
    fields = group["sha256"].copy()
    mask = fields.pop("mask")
    result = dict(
        input=group["input_sha256"],
        state=group["state"],
        mask=mask,
        arrays=fields,
        periods=group["sizes"][1],
        candidate=deepcopy(group["candidate"]),
        maxima=len(group["ties"]),
        ties=digest(ties.indices(group).astype("<i8")),
        no_fit=0,
        missing=digest(b""),
    )
    verify.compare_band(result, group)
    if key in SCIENCE:
        result["arrays"][key] = "0" * 64
    elif key == "candidate":
        result[key]["depth"] += 1e-9
    else:
        result[key] = "0" * 64
    with pytest.raises(ValueError, match="differing fit"):
        verify.compare_band(result, group)
