"""Independent reductions of the two observed ZTF samples and the plotted data."""

import itertools
import json
import re
from statistics import median
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.development355.analysis import (
    ARMS,
    COUNTS,
    HERE,
    SIZES,
    load,
    summarize,
    verdict,
)


@pytest.mark.parametrize("task", COUNTS)
def test_paired_timings_and_metadata(task):
    page = (HERE / "compare.html").read_text()
    groups = json.loads(re.search(r'type="application/json">(.+?)</script>', page, re.S)[1])
    assert set(groups) == set(COUNTS)
    record = load(task)
    expected = []
    for tier, entry, size in zip(SIZES, groups[task], COUNTS[task], strict=True):
        rows = record["series"][tier]
        assert len(rows) == 36
        indexed = {(v["index"], v["arm"]): v for v in rows}
        assert set(indexed) == set(itertools.product(range(9), ARMS))
        assert entry["name"].startswith(f"{size} ")
        for arm in ARMS:
            samples = [indexed[i, arm] for i in range(1, 9)]
            assert entry["times"][arm] == median(s["elapsed_ns"] for s in samples) / 1e9
            assert entry["cpu"][arm] == median(s["cpu_ns"] for s in samples) / 1e9
            assert entry["rss"][arm] == max(s["rss_kib"] for s in samples) / 1024
            for s in samples:
                assert s["calls"] == (size if arm in ("current", "previous") else 0)
                assert s["output"] == indexed[0, "stock"]["output"]
                assert s["input"] == indexed[0, "stock"]["input"]
        for key, top, bottom in [
            ("stock", "stock", "current"),
            ("extra", "previous", "current"),
            ("control", "stock", "control"),
        ]:
            ratios = [
                indexed[i, top]["elapsed_ns"] / indexed[i, bottom]["elapsed_ns"]
                for i in range(1, 9)
            ]
            resampled = np.random.default_rng(3552026).choice(ratios, size=(10000, 8))
            quantiles = np.quantile([median(sample) for sample in resampled], [0.025, 0.975])
            np.testing.assert_allclose(entry[key], [median(ratios), *quantiles], rtol=1e-13)
        repeat = entry["control"]
        ok = repeat[1] >= 0.95 and repeat[2] <= 1.05
        for tag, metric in [("decision", "stock"), ("incremental", "extra")]:
            status = "Faster" if entry[metric][1] > 1.05 else "Inconclusive"
            assert entry[tag] == (status if ok else "Unstable")
        expected.append(f"{entry['stock'][0]:.2f}×" if ok else "Noisy repeat")
    for suffix in ["", "-mobile"]:
        svg = ElementTree.parse(HERE / f"{task}{suffix}.svg")
        text = [t.text for t in svg.findall(".//{*}text")]
        assert [t for t in text if t and (t.endswith("×") or t == "Noisy repeat")] == expected


def test_reject_truncated_rounds_and_withhold_noisy_gains():
    rows = load("ztf")["series"]["medium"]
    with pytest.raises(ValueError, match="paired rounds"):
        summarize(rows[:-1])
    with pytest.raises(ValueError, match="paired rounds"):
        summarize(rows + [rows[-1]])
    gain = (150, 120, 160)
    assert verdict((1, 0.95, 1.05), gain) == "Faster"
    assert verdict((1, 0.949, 1.05), gain) == "Unstable"
    assert verdict((1, 0.95, 1.051), gain) == "Unstable"
    assert verdict((1, 0.95, 1.05), (1.2, 1.05, 1.3)) == "Inconclusive"
