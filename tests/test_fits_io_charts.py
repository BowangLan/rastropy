"""Recompute the published read, write and full-job charts from raw visits."""

import json
import re
from copy import deepcopy
from xml.etree import ElementTree

import numpy as np
import pytest

from docs.benchmarks.development349 import charts, report, survey_report


@pytest.fixture(scope="module")
def archive():
    return report.load(), survey_report.load()


def check_intervals(raw, row, draw):
    for i, name in enumerate(
        ("stock", "repeat", "previous", "scoped")
        if raw.shape[-1] == 4
        else ("stock", "repeat", "scoped")
    ):
        assert row[name] == np.median(raw[..., i]) / 1e6
    pairs = [(0, 1, row["control"]), (0, -1, [row["ratio"], row["low"], row["high"]])]
    if raw.shape[-1] == 4:
        pairs.append((2, 3, row["additional"]))
    for a, b, interval in pairs:
        ratios = raw[..., a] / raw[..., b]
        draws = np.hstack([v[draw[:, i]] for i, v in enumerate(ratios)])
        low, high = np.percentile(np.median(draws, axis=1), [2.5, 97.5])
        if b == 1:
            assert row["stable"] == (0.95 <= low <= high <= 1.05)
        assert interval == (
            [np.median(ratios), low, high] if b == 1 or row["stable"] else [None] * 3
        )


def test_rebuild_all_clocks_and_intervals(archive):
    jobs, survey = archive
    draw = np.random.default_rng(349202612).integers(8, size=(10000, 4, 8))
    for clock in range(2):
        for size in ("medium", "large", "super", "stress"):
            rows = report.rows(jobs, size, clock)
            assert len(rows) == (3 if size == "stress" else 5)
            for m in rows:
                samples = []
                for job in jobs:
                    host = []
                    for group in job[size]["rounds"][1:]:
                        by_arm = {v["arm"]: v["ns"][m["operation"]][clock] for v in group}
                        host.append([by_arm[a] for a in ("stock", "repeat", "previous", "rust")])
                    samples.append(host)
                raw = np.asarray(samples)
                assert raw.shape == (4, 8, 4)
                check_intervals(raw, m, draw)
        for i, m in enumerate(survey_report.rows(survey, clock)):
            samples = []
            for group in survey["cases"][m["size"]]["rounds"][1:]:
                by_arm = {v["arm"]: v["ns"][clock] for v in group}
                samples.append([by_arm[a] for a in ("stock", "repeat", "rust")])
            draw1 = np.random.default_rng(34912024 + i).integers(18, size=(10000, 1, 18))
            check_intervals(np.array([samples]), m, draw1)


def test_pages_have_correct_scales_labels_and_noisy_controls(archive):
    groups = charts.panels(*archive)
    html = (charts.HERE / "compare.html").read_text()
    assert html == charts.interactive(groups)
    assert "<script src=" not in html and "<link " not in html
    assert json.loads(html.split("const panels=", 1)[1].split(";\n", 1)[0]) == groups
    for case, panel in groups.items():
        rows = panel["rows"]
        expected = [f"{m['ratio']:.2f}×" for m in rows if m["stable"]]
        for suffix in ("", "-mobile"):
            path = charts.HERE / f"{case}{suffix}.svg"
            assert path.read_text() == charts.graphics(case, panel, bool(suffix))
            nodes = ElementTree.parse(path).iter("{http://www.w3.org/2000/svg}text")
            labels = [e.text for e in nodes]
            assert [word for word in labels if word.endswith("×")] == expected
            assert labels.count("Astropy") == labels.count("Rastropy") == len(rows)
            assert labels.count("Prior") == (0 if case == "survey" else len(rows))
            assert labels.count("—") == labels.count("Noisy repeat") == len(rows) - len(expected)
        if case == "job":
            home = (charts.HERE.parents[2] / "docs/guide/fits.md").read_text()
            alt = re.search(r'development349/job\.svg" alt="([^"]+)"', home)
            assert alt and re.findall(r"[\d.]+×", alt[1]) == expected


@pytest.mark.parametrize(
    "damage",
    [
        "reader",
        "release",
        "old",
        "stimulus",
        "counts",
        "time",
        "query",
        "stress",
        "slot",
        "order",
        "repeat",
    ],
)
def test_full_report_rejects_bad_evidence(archive, previous, damage):
    data = {"slot": 0, "tiers": deepcopy(archive[0][0])}
    groups = data["tiers"]["large"]["rounds"]
    new = groups[0][-1]
    if damage == "reader":
        new["routes"].pop("fits.table_read|rust|complete")
    elif damage == "release":
        new["routes"].pop("fits.table_release|python|parent")
    elif damage == "old":
        groups[0][-2]["routes"] = new["routes"]
    elif damage == "stimulus":
        data["tiers"]["stress"]["info"]["source_fits"] = "0" * 64
    elif damage == "counts":
        new["relabel"]["accepted"] = 2
    elif damage == "time":
        groups[-1][2]["ns"]["fits job"][1] = 1
    elif damage == "query":
        new["observed"]["query"] = "0" * 64
    elif damage == "stress":
        data["tiers"]["stress"]["rounds"][-1][1]["observed"]["columns"].pop()
    elif damage == "slot":
        data["slot"] = 2
    elif damage == "order":
        groups[2].reverse()
    else:
        groups[3].pop()
    with pytest.raises(ValueError):
        report.validate(0, data, previous)


@pytest.fixture(scope="module")
def previous():
    return report.prior.load()[0]


@pytest.mark.parametrize("damage", ["dispatch", "warning", "field", "cpu", "width", "order"])
def test_survey_rejects_bad_evidence(archive, damage):
    data = deepcopy(archive[1])
    case = data["cases"]["large"]
    if damage == "dispatch":
        case["rounds"][0][2]["routes"].clear()
    elif damage == "warning":
        case["observations"]["warnings"][0][1] += "!"
    elif damage == "field":
        case["fields"][0] = "0" * 64
    elif damage == "cpu":
        case["rounds"][1][0]["ns"][1] = 0
    elif damage == "width":
        case["observations"]["columns"][0][1] = "S12"
    else:
        case["rounds"][1].reverse()
    with pytest.raises(ValueError):
        survey_report.validate(data)
