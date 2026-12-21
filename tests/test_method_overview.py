"""The front-page comparisons must stay traceable to qualified measurements."""

import json
import re
from xml.etree import ElementTree

import pytest

from docs.benchmarks.development275.schedule import ROOT
from docs.benchmarks.method_overview import charts, graphic
from docs.benchmarks.record_checks import qualify


def test_rebuild_download_and_project_denominator():
    charts.build(check=True)
    raw = (charts.HERE / "compare.html").read_text()
    payload = json.loads(
        re.search(r'<script id="records" type="application/json">(.*?)</script>', raw)[1]
    )
    assert payload == charts.annotate(charts.load())
    assert len(payload["projects"]) == 10
    assert {p["name"] for p in payload["projects"] if not p["eligible"]} == {
        "spectral-cube",
        "Astroplan",
    }
    assert [p["name"] for p in payload["projects"] if p["qualifies"]] == ["lenstronomy"]
    for p in payload["projects"]:
        assert p["stable"] and p["low"] > 1
        assert p["qualifies"] == (p["eligible"] and p["low"] >= 100)
    assert sum(s["prior"] == "p0=0.05" for s in payload["searches"].values()) == 1
    assert len({s["run"] for s in payload["searches"].values()}) == 5


@pytest.mark.parametrize("small", [True, False])
def test_every_bar_is_linear_with_no_minimum_width(small):
    rows = charts.load()["searches"]
    root = ElementTree.fromstring(graphic.plot(rows, small))

    def bars(key):
        return root.findall(".//{*}rect[@class='" + key + "']")[1:]  # skip the legend

    a, b = bars("stock"), bars("rust")
    assert len(a) == len(b) == 5
    for first, second, case in zip(a, b, rows.values(), strict=True):
        assert first.get("x") == second.get("x")
        assert int(float(first.get("y"))) < float(second.get("y"))
        view = case[case["clock"]]
        actual = float(second.get("width")) / float(first.get("width"))
        assert actual == pytest.approx(view["rastropy"] / view["astropy"], rel=5e-6)
        for clock in ("wall", "cpu"):
            estimate = case[clock]
            assert qualify(estimate["ratio"], estimate["checks"]) == "Faster"


def test_table_matches_paired_estimates():
    data = charts.load()["searches"]
    table = (charts.HERE / "README.md").read_text()
    lead = (ROOT / "README.md").read_text().split("### How many eclipsing binaries", 1)[0]
    for key, record in data.items():
        d = record[record["clock"]]
        a, b = map(graphic.duration, (d["astropy"], d["rastropy"]))
        speed, low, high = d["ratio"]
        assert f"| {a} | {b} | {speed:.2f}× | {low:.2f}–{high:.2f}× |" in table
        assert f"**{speed:.2f}× faster**" in lead
        assert (ROOT / "docs/benchmarks" / key / "REPORT.md").is_file()
    assert "one of ten" in lead
    assert "from astropy.stats import bayesian_blocks" in lead
    assert "from rastropy.stats import bayesian_blocks" in lead
    assert "rt.accelerate_transit_search(workers=1)" in lead


def test_missing_evidence_cannot_shrink_set():
    studies = charts.load()["searches"]
    del studies["bls_screen"]
    with pytest.raises(ValueError, match="five measured"):
        graphic.plot(studies)
