"""Check the plotting comparisons using the raw time intervals and independent reductions."""

import json
import re
from statistics import median, quantiles

import numpy as np
import pytest

from docs.benchmarks.development353.analysis import HERE, decide


@pytest.mark.parametrize(
    "control, estimate, expected",
    [
        ((1, 0.95, 1.05), (1.06, 1.01, 1.2), "Faster"),
        ((1, 0.9499, 1), (2, 1.2, 3), "Unstable"),
        ((1, 1, 1.0501), (0.8, 0.7, 0.9), "Unstable"),
        ((1, 1, 1), (1.05, 1.04, 1.2), "Inconclusive"),
        ((1, 1, 1), (1.2, 1, 1.5), "Inconclusive"),
        ((1, 1, 1), (0.94, 0.7, 1), "Inconclusive"),
        ((1, 1, 1), (0.95, 0.8, 0.96), "Inconclusive"),
        ((1, 1, 1), (0.94, 0.7, 0.9999), "Slower"),
    ],
)
def test_thresholds(control, estimate, expected):
    assert decide(control, estimate) == expected


@pytest.mark.parametrize("tier", ["medium", "large", "super", "kepler"])
def test_paired_plot_data(tier):
    """Use Python medians and inclusive quantiles on the same registered round draws."""
    book = tier == "kepler"
    path = HERE / ("kepler.json" if book else f"sky/{tier}.json")
    runs = json.loads(path.read_bytes())["rounds"][1:]
    page = (HERE / "compare.html").read_text()
    data = re.search(r'<script id="timings" type="application/json">(.*?)</script>', page, re.S)
    rows = json.loads(data[1])[tier]
    n = 8 if book else 12
    assert len(runs) == n and len(rows) == (4 if book else 3)
    draws = (
        np.random.default_rng(2782026 if book else 3532026).integers(n, size=(10000, n)).tolist()
    )

    def value(row, idx):
        if not book:
            clock = row["clocks"][("job", "legend", "count")[idx]]
            batches = {"medium": 32, "large": 4, "super": 1}
            return clock["wall"] / (batches[tier] if idx == 2 else 1)
        if not idx:
            return row["elapsed_ns"]
        cells = [(19, 25, 29, 36, 39), (25,), (15, 32)][idx - 1]
        return sum(row["cell_wall_ns"][f"cell-{i}"] for i in cells)

    for idx, row in enumerate(rows):
        by_arm = {
            arm: [value(run["samples"][arm], idx) for run in runs] for arm in runs[0]["samples"]
        }
        assert row["times"] == {arm: median(t) / 1e9 for arm, t in by_arm.items()}
        comparisons = [("stock", "control", "control"), ("stock", "current", "stock")]
        if book:
            comparisons.append(("previous", "current", "extra"))
        for a, b, key in comparisons:
            ratios = [x / y for x, y in zip(by_arm[a], by_arm[b], strict=True)]
            medians = [median(ratios[i] for i in draw) for draw in draws]
            cuts = quantiles(medians, n=40, method="inclusive")
            assert row[key] == pytest.approx([median(ratios), cuts[0], cuts[-1]], rel=1e-14)
        assert (row["decision"] == "Unstable") == (
            row["control"][1] < 0.95 or row["control"][2] > 1.05
        )
