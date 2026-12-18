"""Reconstruct the README bars directly from paired visits without the generator."""

import json
import re
from statistics import mean, median
from xml.etree import ElementTree

import pytest

from docs.benchmarks.development356.run import HERE


def load(name):
    return json.loads((HERE / f"{name}.json").read_bytes())["rounds"][1:]


def interactive(key):
    html = (HERE / "compare.html").read_text()
    body = re.search(r'<script id="timings" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(body[1])[key]


@pytest.mark.parametrize("mobile", [False, True])
def test_common_seconds_axis(mobile):
    doc = ElementTree.parse(HERE / ("breakdown-mobile.svg" if mobile else "breakdown.svg"))
    width, margin = (360, 14) if mobile else (900, 24)
    groups = load("super")
    assert len(groups) == 8
    parts = []
    for arm in ("stock", "previous", "current"):
        rows = [g["entries"][arm] for g in groups]
        coadds = mean(sum(row["clocks"]["stages"]) for row in rows)
        exports = mean(sum(row["render"]["saves"].values()) for row in rows)
        total = mean(row["clocks"]["wall"] for row in rows)
        parts.append([coadds, exports, total - coadds - exports])
    bars = [e for e in doc.findall("{*}rect") if e.get("height") == "18"]
    assert len(bars) == 9
    scale = (width - 2 * margin) / max(map(sum, parts))
    for i, components in enumerate(parts):
        left = margin
        for j, ns in enumerate(components):
            rect = bars[3 * i + j]
            assert rect.get("class") == f"c{j}"
            assert float(rect.get("x")) == pytest.approx(left, abs=0.0001)
            assert float(rect.get("width")) == pytest.approx(ns * scale, abs=0.0001)
            left += ns * scale
        assert left <= width - margin + 1e-5


def check_row(row, visits, clock):
    data = {
        a: [clock(g["entries"][a]) for g in visits]
        for a in ("stock", "previous", "current", "control")
    }
    assert row["times"] == {k: median(v) / 1e9 for k, v in data.items()}
    for key, a in (("stock", "stock"), ("extra", "previous")):
        speed = median(n / d for n, d in zip(data[a], data["current"], strict=True))
        assert row[key][0] == speed


def test_standalone_rows():
    job = load("super")
    total, first, last, exports = interactive("guide")
    check_row(total, job, lambda r: r["clocks"]["wall"])
    check_row(first, job, lambda r: r["clocks"]["stages"][0])
    check_row(last, job, lambda r: r["clocks"]["stages"][-1])
    check_row(exports, job, lambda r: sum(r["render"]["saves"].values()))
    for row, tier in zip(interactive("color"), ("medium", "large", "super"), strict=True):
        visits = load(f"warm-{tier}")
        assert len(visits) == 24
        check_row(row, visits, lambda r: mean(c[0] for c in r["clocks"]))
