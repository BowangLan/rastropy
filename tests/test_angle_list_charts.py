"""Independent replay of the DR24 paired ratios and generated outputs."""

import json
import re
from copy import deepcopy
from statistics import median
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.development361 import analysis, charts
from docs.benchmarks.development361.study import ARMS, CASES, SELECTED, SIZES, TASKS
from scripts.benchmark_charts import ROOT


@pytest.mark.parametrize("tier,n", [("medium", 24), ("large", 20), ("super", 16)])
def test_ztf_paired_results(tier, n):
    doc = analysis.read(tier)
    results = analysis.results(doc)
    assert len(doc["samples"]) == n
    assert doc["gate"]["catalog"]["rows"] == SELECTED[tier]
    assert doc["gate"]["positions"]["rows"] == SIZES[tier]
    draws = np.random.default_rng(3612026).integers(n, size=(10000, n))
    for key in CASES:
        sample = results[key]
        times = {}
        for arm in ARMS:
            seq = [record["arms"][arm][key] for record in doc["samples"]]
            assert {r["output"] for r in seq} == {doc["warmup"]["stock"][key]["output"]}
            assert all(r["count"] == 1 and r["calls"] == {} for r in seq)
            times[arm] = [r["wall"] for r in seq]
            assert sample["times"][arm] == median(times[arm]) / 1e6
        for arm, label in (("current", "stock"), ("array", "alternative"), ("control", "control")):
            ratios = [a / b for a, b in zip(times["stock"], times[arm], strict=True)]
            medians = np.array([median(ratios[k] for k in indexes) for indexes in draws])
            expected = (median(ratios), *np.quantile(medians, [0.025, 0.975]))
            assert sample[label] == expected
        assert sample["stable"] == (sample["control"][1] >= 0.95 and sample["control"][2] <= 1.05)


def test_labels_reject_corruption_and_withhold_a_noisy_run():
    doc = analysis.read("medium")
    alt = deepcopy(doc)
    for sample in alt["samples"]:
        for case in CASES:
            sample["arms"]["control"][case]["wall"] = sample["arms"]["stock"][case]["wall"] * 2
    for row in analysis.results(alt).values():
        assert row["decision"] == row["other_decision"] == "Unstable"
        assert analysis.for_chart(row)["ratio"] is None
        assert analysis.comparison(row, "stock") == "Withheld"
    for field, value in (("calls", {"fake": 1}), ("output", "bad"), ("count", 3), ("wall", 0)):
        trial = deepcopy(doc)
        trial["samples"][-1]["arms"]["current"]["catalog"][field] = value
        with pytest.raises(ValueError):
            analysis.results(trial)


def test_static_charts_and_saved_interactive_data():
    groups = charts.data()
    assert set(groups) == set(CASES)
    for path, content in charts.build(groups):
        assert path.read_bytes() == content.encode()
        if path.suffix == ".html":
            assert "<script src=" not in content
            block = content.split('id="timings" type="application/json">', 1)[1].split("</script>")[
                0
            ]
            assert json.loads(block) == json.loads(json.dumps(groups))
            continue
        root = ElementTree.fromstring(content)
        key = path.stem.removesuffix("-mobile")
        records = charts.labels(groups, key)
        width = 148 if path.stem.endswith("-mobile") else 220
        for g, (_, _, row) in zip(root.findall("{*}g"), records, strict=True):
            a, b = [float(bar.get("width")) for bar in g.findall("{*}rect")]
            max_time = max(row["stock"], row["scoped"])
            assert a == pytest.approx(width * row["stock"] / max_time, abs=0.00051)
            assert b == pytest.approx(width * row["scoped"] / max_time, abs=0.00051)
    readme = (ROOT / "docs/guide/coordinates.md").read_text()
    alt = re.search(r'development361/overview\.svg" alt="([^"]+)"', readme).group(1)
    expected = [
        f"{r['ratio']:.2f}×" for _, _, r in charts.labels(groups, "overview") if r["stable"]
    ]
    assert re.findall(r"[\d.]+×", alt) == expected
    assert 'srcset="../benchmarks/development361/overview-mobile.svg"' in readme
    assert all([entry["task"] for entry in entries] == list(TASKS) for entries in groups.values())
