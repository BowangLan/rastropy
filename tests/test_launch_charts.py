"""The script comparison must keep startup time, controls and negative evidence visible."""

from html import unescape
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.development358 import analysis
from docs.benchmarks.development358.charts import page
from docs.benchmarks.development358.verify import check


def test_launch_chart_matches_each_raw_clock_and_paired_ratio():
    plotted = list(analysis.rows())
    assert [v["tier"] for _, _, v in plotted] == ["maps", "medium", "large", "super"]
    for (label, _, m), tier in zip(plotted, analysis.CASES, strict=True):
        doc = analysis.read(tier)
        visits = doc["measurements"]["visits"]
        assert len(visits) == 25
        times = {
            arm: np.asarray([next(v["wall_ns"] for v in r if v["arm"] == arm) for r in visits[1:]])
            for arm in ("stock", "repeat", "rastropy")
        }
        for key, arm in (("stock", "stock"), ("repeat", "repeat"), ("scoped", "rastropy")):
            assert np.median(times[arm]) / 1e6 == m[key]
        assert np.median(times["stock"] / times["rastropy"]) == m["ratio"]
        assert m["stable"] and (m["note"] == "Below 5% gain") == (tier == "maps")
        article = unescape(page([(label, "", m)]))
        assert article.count("python -m rastropy --scope ") == 1
        assert article.count(doc["measurements"]["script"]) == 2
        assert article.count('class="row repeat"') == 1
        assert f"{m['ratio']:.2f}×" in article
    for stem, width in (("scripts", 220), ("scripts-mobile", 148)):
        root = ElementTree.parse(analysis.HERE / (stem + ".svg")).getroot()
        groups = root.findall("{*}g")
        for group, (name, _, m) in zip(groups, plotted, strict=True):
            bars = group.findall("{*}rect")
            assert [b.get("class") for b in bars] == ["stock", "scoped"]
            assert name in "".join(group.itertext())
            assert float(bars[0].get("width")) == width
            assert float(bars[1].get("width")) == round(width * m["scoped"] / m["stock"], 3)


@pytest.mark.parametrize("damage", ["clock", "order", "output", "scope", "warmup", "control"])
def test_reject_corrupted_launch_records(damage):
    doc = analysis.read("large")
    m = doc["measurements"]
    if damage == "clock":
        m["visits"][1][0]["wall_ns"] += 1
    elif damage == "order":
        m["visits"][1] = m["visits"][2]
    elif damage == "output":
        m["visits"][-1][-1]["output"] = "0" * 64
    elif damage == "scope":
        m["scopes"] = ["fits-header-edits"]
    elif damage == "warmup":
        m["visits"][0][2]["dispatch"][0]["calls"] -= 1
    else:
        doc["summary"]["stock_over_repeat"][1] = 0.99
    with pytest.raises(ValueError):
        check("large", doc)
