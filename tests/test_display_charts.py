"""Recompute image display intervals and dashboard rows from individual paired visits."""

import json
import re
from statistics import median, quantiles

import numpy as np
import pytest

from docs.benchmarks.development354.study import HERE


@pytest.mark.parametrize("tier,n", [("guide", 24), ("medium", 16), ("large", 12), ("super", 8)])
def test_paired_timings(tier, n):
    raw = json.loads((HERE / (tier + ".json")).read_bytes())
    html = (HERE / "compare.html").read_text()
    data = json.loads(
        re.search(r'<script id="timings" type="application/json">(.*?)</script>', html, re.S)[1]
    )
    group = data["overview"][["guide", "medium", "large", "super"].index(tier)]
    if tier != "guide":
        assert all(
            group[k] == data[tier][0][k]
            for k in ("times", "control", "stock", "extra", "decision", "incremental")
        )
    rows = [group] if tier == "guide" else data[tier]
    runs = raw["rounds"][1:]
    assert len(runs) == n
    draws = np.random.default_rng(3542026).integers(n, size=(10000, n)).tolist()
    for row, key in zip(
        rows, ["wall"] if tier == "guide" else ["wall", "normalize", "color"], strict=True
    ):
        intervals = {arm: [r["entries"][arm][key] for r in runs] for arm in raw["audit"]}
        assert row["times"] == {arm: median(values) / 1e9 for arm, values in intervals.items()}
        for which, a, b in [
            ("control", "stock", "control"),
            ("stock", "stock", "current"),
            ("extra", "previous", "current"),
        ]:
            ratios = [x / y for x, y in zip(intervals[a], intervals[b], strict=True)]
            boot = [median(ratios[i] for i in idx) for idx in draws]
            cuts = quantiles(boot, n=40, method="inclusive")
            assert row[which] == pytest.approx([median(ratios), cuts[0], cuts[-1]], rel=1e-14)
        assert 0.95 <= row["control"][1] <= row["control"][2] <= 1.05
        assert row["decision"] == "Faster" and row["stock"][1] > 1.05
        if tier == "guide":
            assert row["incremental"] == "Inconclusive" and 1 < row["extra"][0] < 1.05
        else:
            assert row["incremental"] == "Faster" and row["extra"][1] > 1.05
