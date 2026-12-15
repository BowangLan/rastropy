"""Audit the archived Kepler-69 and ZTF evidence without survey downloads."""

import copy
import json
import re
import runpy
from pathlib import Path

import pytest

STUDY = Path(__file__).resolve().parents[1] / "docs/benchmarks/development272"
REPORT = runpy.run_path(str(STUDY / "report.py"))


@pytest.fixture(scope="module")
def records():
    return json.loads((STUDY / "measurements.json").read_bytes())


def test_trials_and_chart(records):
    REPORT["audit"](records, published=True)
    stars = json.loads((STUDY / "individual-summary.json").read_bytes())
    assert REPORT["report"](records, stars) == (STUDY / "REPORT.md").read_text()
    match = re.search(
        r'<script type="application/json" id="records">(.*?)</script>',
        (STUDY / "results.html").read_text(),
    )
    assert match and json.loads(match[1]) == REPORT["comparisons"](records)
    for row in REPORT["comparisons"](records):
        assert len(row["a"]) == len(row["b"]) == (5 if row["base"] == "reference" else 8)


def test_ceiling_uses_both_stock_runs_and_excludes_warmup(records):
    note = copy.deepcopy(records["notebook"])
    original = REPORT["search_limits"](note)
    assert [round(value, 2) for value in original] == [1.74, 2.53]
    note["rounds"][0]["samples"].clear()
    for r in note["rounds"][1:]:
        del r["samples"]["candidate"]
        r["samples"]["control"]["search_cell_ns"] = 0
    assert REPORT["search_limits"](note)[0] < original[0]


@pytest.mark.parametrize(
    "location,value",
    [
        (["notebook", "rounds", 1, "warmup"], True),
        (["notebook", "rounds", 1, "samples", "control", "observation"], "a" * 64),
        (["notebook", "rounds", 1, "samples", "candidate", "cell_wall_ns", "cell-15"], 2),
        (["notebook", "rounds", 0, "samples", "candidate", "transit", "accepted"], 1),
        (["notebook", "rounds", 0, "checks", "reference", "inline_pngs_reference"], 8),
        (["notebook", "rounds", 4, "checks", "control", "different_observations"], ["mask"]),
        (["notebook", "rounds", 3, "samples", "candidate", "index"], 0),
        (["survey", "plan", "native", "current"], "9" * 64),
        (["survey", "plan", "stars", 0, 1], 0),
        (["survey", "series", "medium", 1, "calls"], -1),
        (["survey", "series", "super", 2, "output", "peaks", 0, 1], -1),
        (["survey", "series", "super", 3, "output", "sha256"], "a" * 64),
        (["survey", "series", "large", 4, "elapsed_ns"], 0),
        (["survey", "series", "large", 8, "index"], 20),
        (["survey", "memory", "medium", "current", "peak_kib"], 0),
        (["survey", "memory", "super", "stock", "input"], "z"),
        (["survey", "series", "large", 9, "warnings"], ["new warning"]),
    ],
)
def test_reject_changed_evidence(records, location, value):
    edited = copy.deepcopy(records)
    obj = edited
    for key in location[:-1]:
        obj = obj[key]
    obj[location[-1]] = value
    with pytest.raises(ValueError):
        REPORT["audit"](edited, published=True)


def test_control_can_withhold_verdict(records):
    edited = copy.deepcopy(records)
    rows = edited["survey"]["series"]["super"]
    for row in rows:
        if row["arm"] == "control":
            row["elapsed_ns"] *= 10
    scores = [r for r in REPORT["comparisons"](edited) if r["name"] == "super"]
    assert [r["status"] for r in scores] == [
        "unstable",
        "inconclusive",
        "inconclusive",
        "inconclusive",
    ]


def test_installed_astropy_results():
    data = json.loads((STUDY / "compatibility.json").read_bytes())
    assert len(data["common_upstream_outcomes"]) == 56
    assert set(data["common_upstream_outcomes"].values()) == {"passed"}
    profiles = data["profiles"]
    assert {v["differential"]["numpy"] for v in profiles.values()} == {"2.4.6", "2.5.5"}
    assert len({v["differential"]["output_bytes_sha256"] for v in profiles.values()}) == 1
    for v in profiles.values():
        r = v["differential"]
        assert r["accepted"] == {"likelihood": 1995, "snr": 1995}
        assert r["trials"] == {"likelihood": 32236, "snr": 32236}
        assert r["raw_declines"] == {"likelihood": 21, "snr": 21}
        assert r["restored"] and sum(n for _, route, _, n in v["dispatch"] if route == "rust") == 17


def test_individual_runs_and_paired_control(records):
    function = runpy.run_path(str(STUDY / "individual.py"))["summarize"]
    samples = json.loads((STUDY / "individual.json").read_bytes())
    summary = function(samples, records["survey"])
    assert summary == json.loads((STUDY / "individual-summary.json").read_bytes())
    for index in range(3):
        seq = copy.deepcopy(samples)
        seq["samples"][index][1] = "different treatment"
        with pytest.raises(ValueError):
            function(seq, records["survey"])
    for s in samples["samples"]:
        if s[1] == "control":
            s[2] *= 100
    changed = function(samples, records["survey"])
    assert not changed["stable"] and not changed["faster"]
