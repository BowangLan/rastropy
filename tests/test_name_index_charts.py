"""Independently recover paired estimates and reject changed SDSS evidence."""

import json
import re
from copy import deepcopy
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.development350 import charts, report


@pytest.fixture(scope="module")
def archive():
    return report.load()


def test_name_index_clocks(archive):
    draw = np.random.default_rng(350202612).integers(8, size=(10000, 4, 8))
    for clock in range(2):
        for size in ("medium", "large", "super", "redshift"):
            rows = report.rows(archive, size, clock)
            assert [m["operation"] for m in rows] == [
                "read",
                "index",
                "selection",
                "write",
                "fits job",
            ]
            for m in rows:
                samples = []
                for job in archive:
                    host = []
                    for group in job[size]["rounds"][1:]:
                        by_arm = {v["arm"]: v["ns"][m["operation"]][clock] for v in group}
                        host.append([by_arm[a] for a in ("stock", "repeat", "previous", "rust")])
                    samples.append(host)
                raw = np.asarray(samples)
                assert raw.shape == (4, 8, 4)
                for i, name in enumerate(("stock", "repeat", "previous", "scoped")):
                    assert m[name] == np.median(raw[..., i]) / 1e6
                for a, b, interval in (
                    (0, 1, m["control"]),
                    (0, 3, [m["ratio"], m["low"], m["high"]]),
                    (2, 3, m["additional"]),
                ):
                    ratios = raw[..., a] / raw[..., b]
                    draws = np.hstack([v[draw[:, i]] for i, v in enumerate(ratios)])
                    low, high = np.percentile(np.median(draws, axis=1), [2.5, 97.5])
                    if b == 1:
                        assert m["stable"] == (0.95 <= low <= high <= 1.05)
                    assert interval == (
                        [np.median(ratios), low, high] if b == 1 or m["stable"] else [None] * 3
                    )


def test_name_index_charts(archive):
    stages = charts.panels(archive)
    groups = {"large": charts.overview(stages), **stages}
    html = (charts.HERE / "compare.html").read_text()
    assert html == charts.interactive(groups)
    assert "<script src=" not in html and "<link " not in html
    assert json.loads(html.split("const panels=", 1)[1].split(";\n", 1)[0]) == groups
    assert list(groups) == ["large", "index", "selection", "job"]
    for case, panel in groups.items():
        rows = panel["rows"]
        if case == "large":
            for m, key in zip(rows, stages, strict=True):
                assert m["size"] == "large"
                for metric in ("stock", "scoped", "ratio", "low", "high"):
                    assert m[metric] == stages[key]["rows"][1][metric]
        else:
            assert [m["size"] for m in rows] == ["medium", "large", "super", "redshift"]
        expected = [f"{m['ratio']:.2f}×" for m in rows if m["stable"]]
        for suffix in ("", "-mobile"):
            path = charts.HERE / f"{case}{suffix}.svg"
            assert path.read_text() == charts.graphics(case, panel, bool(suffix))
            labels = [
                e.text for e in ElementTree.parse(path).iter("{http://www.w3.org/2000/svg}text")
            ]
            assert [word for word in labels if word.endswith("×")] == expected
            assert labels.count("Astropy") == labels.count("Rastropy") == len(rows)
            assert labels.count("Prior") == (len(rows) if case == "job" else 0)
            assert labels.count("—") == labels.count("Noisy repeat") == len(rows) - len(expected)
        if case == "index":
            assert labels.count("Catalog order · Rust sort") == 3
            assert labels.count("Redshift order · Astropy sort") == 1
        if case == "large":
            home = (charts.HERE.parents[2] / "docs/guide/catalogs.md").read_text()
            alt = re.search(r'development350/large\.svg" alt="([^"]+)"', home)
            assert alt and re.findall(r"[\d.]+×", alt[1]) == expected


@pytest.fixture(scope="module")
def previous():
    return report.prior.load()[0]


@pytest.mark.parametrize(
    "damage", ["sort", "fallback", "source", "timing", "index", "flags", "order", "scope", "slot"]
)
def test_name_index_rejects_damaged_evidence(archive, previous, damage):
    data = {"slot": 0, "tiers": deepcopy(archive[0])}
    groups = data["tiers"]["super"]["rounds"]
    red = data["tiers"]["redshift"]
    route = "column.argsort|rust|bytes"
    if damage == "sort":
        groups[0][-1]["routes"].pop(route)
    elif damage == "fallback":
        red["rounds"][0][-1]["routes"][route] = 1
    elif damage == "source":
        red["info"]["source_fits"] = "0" * 64
    elif damage == "timing":
        groups[-1][2]["ns"]["index"][0] = 0
    elif damage == "index":
        red["rounds"][2][1]["observed"]["input"][-1] = "0" * 64
    elif damage == "flags":
        red["rounds"][3][1]["observed"]["input"][0] = "0" * 64
    elif damage == "order":
        groups[2].reverse()
    elif damage == "scope":
        groups[0][-2]["routes"][route] = 1
    else:
        data["slot"] = 2
    with pytest.raises(ValueError):
        report.validate(0, data, previous)
