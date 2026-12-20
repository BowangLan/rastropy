"""Read raw SDSS wall clocks and independently check every displayed bar."""

import json
import re
from statistics import median
from xml.etree import ElementTree

import pytest

from docs.benchmarks.development357.run import HERE


@pytest.mark.parametrize("tier", ["medium", "large", "super", "intro"])
@pytest.mark.parametrize("mobile", [True, False])
def test_sdss_headers(tier, mobile):
    name = tier + ("-mobile" if mobile else "") + ".svg"
    groups = ElementTree.parse(HERE / name).findall("{*}g")
    html = (HERE / "compare.html").read_text()
    embedded = json.loads(
        re.search(r'<script id="timings" type="application/json">(.*?)</script>', html, re.S)[1]
    )
    key = "large" if tier == "intro" else tier
    rounds = json.loads((HERE / (key + ".json")).read_bytes())["rounds"]
    assert len(rounds) == 21
    arms = {"stock": "stock", "repeat": "repeat", "current": "both", "previous": "copies"}
    observations = [{r["arm"]: r for r in block} for block in rounds[1:]]
    for clock, element, row in zip(
        ("strip", "primary", "maps"), groups, embedded[key], strict=True
    ):
        batch = 1 if clock == "maps" else 8
        ns = {
            label: [obs[arm]["clocks"][clock][0] for obs in observations]
            for label, arm in arms.items()
        }
        ms = {label: median(times) / (batch * 1e6) for label, times in ns.items()}
        for label, value in ms.items():
            assert row["times"][label] == pytest.approx(value / 1000, rel=1e-14)
        for label, ref, den in (
            ("control", "stock", "repeat"),
            ("stock", "stock", "current"),
            ("extra", "previous", "current"),
        ):
            ratio = median(a / b for a, b in zip(ns[ref], ns[den], strict=True))
            if label == "control":
                assert 0.95 <= ratio <= 1.05
            else:
                assert row[label][0] == pytest.approx(ratio, rel=1e-14)
        text = [node.text for node in element.findall("{*}text")]
        assert row["name"] in text and row["detail"] in text
        assert f"{row['stock'][0]:.2f}×" in text
        visible = {"stock": "stock", "previous": "previous", "scoped": "current"}
        if tier == "intro":
            del visible["previous"]
        scale = (148 if mobile else 220) / max(ms[a] for a in visible.values())
        for bar, (style, arm) in zip(element.findall("{*}rect"), visible.items(), strict=True):
            assert f"{ms[arm]:,.3f} ms" in text
            assert bar.get("class") == style
            assert float(bar.get("width")) == pytest.approx(ms[arm] * scale, abs=0.00051)
