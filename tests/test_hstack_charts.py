"""Independently replay matched DR9 timings, including the stock-only comparison."""

import json
import re
from copy import deepcopy
from statistics import median
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.development362 import analysis, charts
from docs.benchmarks.development362.study import ARMS, CLOCKS, LAYOUTS, TASKS
from scripts.benchmark_charts import ROOT


def interval(a, b, indexes):
    ratios = [x / y for x, y in zip(a, b, strict=True)]
    medians = np.array([median(ratios[k] for k in row) for row in indexes])
    return (median(ratios), *np.quantile(medians, [0.025, 0.975]))


@pytest.mark.parametrize(
    "tier,n,size,saved",
    [
        ("medium", 30, 16384, 2210),
        ("large", 24, 131072, 17231),
        ("super", 18, 2014996, 264833),
    ],
)
def test_pairs(tier, n, size, saved):
    doc = analysis.read(tier)
    results, projection = analysis.results(doc)
    assert len(doc["samples"]) == n
    assert doc["gate"]["wide"]["job"] == doc["gate"]["projected"]["job"]
    assert doc["gate"]["wide"]["job"]["rows"] == saved
    draws = np.random.default_rng(3622026).integers(n, size=(10000, n))
    jobs = {}
    for layout in LAYOUTS:
        stack = doc["gate"][layout]["stack"]
        assert stack["rows"] == size
        assert stack["fields"] == (129 if layout == "wide" else 19)
        for clock in CLOCKS:
            summary = results[f"{layout}-{clock}"]
            times = {}
            for arm in ARMS:
                key = f"{layout}-{arm}"
                rows = [s["arms"][key] for s in doc["samples"]]
                assert {r["output"] for r in rows} == {doc["warmup"][f"{layout}-stock"]["output"]}
                assert all(r["calls"] == {} for r in rows)
                times[arm] = [r[clock]["wall"] for r in rows]
                assert summary["times"][arm] == median(times[arm]) / 1e6
            if clock == "job":
                jobs[layout] = times["stock"]
            assert summary["paired"] == interval(times["stock"], times["current"], draws)
            c = summary["control"]
            assert c == interval(times["stock"], times["repeat"], draws)
            assert summary["stable"] == (c[1] >= 0.95 and c[2] <= 1.05)
    assert projection["paired"] == interval(jobs["wide"], jobs["projected"], draws)
    assert projection["stable"] is all(results[f"{k}-job"]["stable"] for k in LAYOUTS)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_unstable_job_also_withholds_projection(layout):
    doc = analysis.read("medium")
    for s in doc["samples"]:
        s["arms"][layout + "-repeat"]["job"]["wall"] *= 2
    scores, alt = analysis.results(doc)
    job = scores[layout + "-job"]
    assert alt["decision"] == job["decision"] == "Unstable"
    assert analysis.for_chart(job)["ratio"] is None
    assert analysis.comparison(alt) == analysis.comparison(job) == "Withheld"
    assert all(scores[k + "-stack"]["stable"] for k in LAYOUTS)
    for path, field, val in (("job", "wall", 5), ("stack", "wall", -1), ("stack", "cpu", True)):
        damaged = deepcopy(doc)
        damaged["samples"][0]["arms"][layout + "-current"][path][field] = val
        with pytest.raises(ValueError):
            analysis.results(damaged)


def test_legacy_charts():
    groups = charts.data()
    assert set(groups) == {f"{k}-{clock}" for k in LAYOUTS for clock in CLOCKS}
    for path, content in charts.build(groups):
        assert path.read_bytes() == content.encode()
        if path.suffix == ".html":
            data = re.search(
                r'<script id="timings" type="application/json">(.*?)</script>', content, re.S
            )
            assert json.loads(data.group(1)) == json.loads(json.dumps(groups))
            continue
        root = ElementTree.fromstring(content)
        key = path.stem.removesuffix("-mobile")
        records = charts.labels(groups, key)
        width = 148 if path.stem.endswith("-mobile") else 220
        for g, (label, detail, row) in zip(root.findall("{*}g"), records, strict=True):
            captions = [x.text for x in g.findall("{*}text")]
            assert label in captions and detail in captions
            assert "Astropy" in captions and "Rastropy" in captions
            assert (f"{row['ratio']:.2f}×" if row["stable"] else "—") in captions
            longest = max(row["stock"], row["scoped"])
            for key, rect in zip(("stock", "scoped"), g.findall("{*}rect"), strict=True):
                assert rect.get("class") == key
                assert float(rect.get("width")) == pytest.approx(
                    width * row[key] / longest, abs=0.00051
                )
    readme = (ROOT / "docs/guide/catalogs.md").read_text()
    alt = re.search(r'development362/overview\.svg" alt="([^"]+)"', readme).group(1)
    ratios = [f"{m['ratio']:.2f}×" for _, _, m in charts.labels(groups, "overview") if m["stable"]]
    assert re.findall(r"[\d.]+×", alt) == ratios
    assert 'srcset="../benchmarks/development362/overview-mobile.svg"' in readme
    assert all([entry["task"] for entry in entries] == list(TASKS) for entries in groups.values())
