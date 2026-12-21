"""Reconstruct the published SDSS comparisons directly from the paired clocks."""

import json
import re
from copy import deepcopy
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.development347 import charts, report


@pytest.fixture(scope="module")
def jobs():
    return report.load()


def test_all_gather_charts(jobs):
    page = (report.HERE / "compare.html").read_text()
    assert page == charts.interactive(list(charts.panels(jobs)))
    assert "<script src=" not in page and "<link " not in page
    assert "records=False" in page and "table[positions]" in page
    panels = json.loads(page.split("const inputs=", 1)[1].split(";\n", 1)[0])
    assert [p["size"] for p in panels] == ["medium", "large", "super"]
    for p in panels:
        size = p["size"]
        assert [m["operation"] for m in p["rows"]] == ["gather", "selection", "fits job"]
        labels = []
        for row in p["rows"]:
            op = row["operation"]
            order = ["stock", "repeat", "previous", "rust"]
            raw = []
            for job in jobs:
                host = []
                for group in job[size]["rounds"][1:]:
                    values = {v["arm"]: v["ns"][op] for v in group}
                    host.append([values[a] for a in order])
                raw.append(host)
            times = np.asarray(raw)
            assert times.shape == (4, 8, 4, 2)
            for clock in (0, 1):
                t = times[:, :, :, clock]
                assert np.array_equal(report.timings(jobs, size, op, clock), t)
                m = report.metrics(t, op)
                if not clock:
                    assert m == row
                    if row["stable"]:
                        labels.append(f"{row['ratio']:.2f}×")
                for i, arm in enumerate(order):
                    assert m["scoped" if i == 3 else arm] == np.median(t[:, :, i]) / 1e6
                idx = np.random.default_rng(347202612).integers(8, size=(10000, 4, 8))
                for a, b, observed in (
                    (0, 1, m["control"]),
                    (0, 3, [m["ratio"], m["low"], m["high"]]),
                    (2, 3, m["additional"]),
                ):
                    pairs = t[:, :, a] / t[:, :, b]
                    samples = np.hstack([pairs[i][idx[:, i]] for i in range(4)])
                    limits = np.percentile(np.median(samples, axis=1), [2.5, 97.5])
                    if b == 1:
                        assert m["stable"] == (0.95 <= limits[0] <= limits[1] <= 1.05)
                    if m["stable"] or b == 1:
                        assert observed == [np.median(pairs), *limits]
                    else:
                        assert observed == [None] * 3
        for suffix in ("", "-mobile"):
            svg = ElementTree.parse(report.HERE / f"{size}{suffix}.svg")
            words = [v.text for v in svg.iter("{http://www.w3.org/2000/svg}text")]
            assert [s for s in words if s.endswith("×")] == labels
            assert words.count("Astropy") == words.count("Rastropy") == 3
            assert words.count("Columns") == 3
        if size == "large":
            home = (report.HERE.parents[2] / "docs/guide/catalogs.md").read_text()
            alt = re.search(r'development347/large\.svg" alt="([^"]+)"', home)
            assert alt and re.findall(r"[\d.]+×", alt[1]) == labels


def test_noisy_control_withholds_both_speedups():
    times = np.ones((4, 8, 4))
    times[:, :, 1] = 1.08
    m = report.metrics(times, "gather")
    assert m["stable"] is False
    assert m["additional"] == [m["ratio"], m["low"], m["high"]] == [None] * 3


@pytest.mark.parametrize("damage", ["route", "alias", "file", "order", "clock", "count", "rows"])
def test_corrupt_gather_evidence(jobs, damage):
    tiers = deepcopy(jobs[0])
    groups = tiers["large"]["rounds"]
    if damage == "route":
        del groups[0][-1]["routes"]["table.gather.records|rust|packed"]
    elif damage == "alias":
        groups[0][-2]["routes"]["table.gather.records|rust|packed"] = 1
    elif damage == "file":
        groups[1][-1]["observed"]["fits"] = "0" * 64
    elif damage == "order":
        groups[1].reverse()
    elif damage == "clock":
        ns = groups[2][0]["ns"]
        ns["gather"][1] = ns["selection"][1] - ns["positions"][1]
    elif damage == "count":
        next(v for v in groups[1] if v["arm"] == "rust")["relabel"]["record_gathers"] = 0
    else:
        groups[3][2]["observed"]["positions"] = "0" * 64
    with pytest.raises(ValueError):
        report.validate(0, {"slot": 0, "tiers": tiers}, report.previous.load()[0])
