"""Reproduce every published forecast and detect changes to observations, visits and routes."""

import csv
import json
from copy import deepcopy
from fractions import Fraction

import pytest

from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_update import analysis, charts, study, verify


@pytest.fixture(scope="module")
def record():
    return verify.read()


@pytest.fixture(scope="module")
def results(record):
    return analysis.summarize(record)


def test_all_outcomes_and_evaluation_rows_are_present(results, record):
    assert results["trials"] == 1_597_506 and results["maxima"] == 3870
    assert results["no_fit"] == results["delegated"] == 0
    assert len(record["visits"]) == 36
    assert len({v["digest"] for v in record["visits"]}) == 1
    for r in record["visits"]:
        assert r["digest"] == digest(canonical(record["outcome"]))
    assert sum(s["evaluation"] for s in results["rows"]) == 9656
    assert sum(v["pairs"] for v in results["counts"].values()) == 690903
    c = results["contrasts"][0]
    assert (c["higher"], c["lower"], c["same"], c["common"]) == (22, 9, 2, 24)
    assert c["delta"] == pytest.approx(0.28468328994487657)
    assert c["common_delta"] == pytest.approx(0.3261557321944675)
    assert len(c["gains"]) == len(c["losses"]) == 3
    assert all(r["matches"] == 5 and r["supported"] == 0 for r in results["counts"].values())


def test_geometry_can_prevent_even_a_perfect_dip_from_passing(results):
    possible = []
    for key, counts in results["counts"].items():
        assert counts["limits"]["possible"] == 1
        for row in results["rows"]:
            fit = row["fits"][key]
            bound = fit["limit"]
            if bound["possible"]:
                possible.append((row["name"], key))
            if bound["fraction"] is not None:
                x = Fraction(*map(int, bound["fraction"]))
                assert (x <= Fraction(1, 1980)) is bound["possible"]
                if fit["phase"]["tail"] is not None:
                    assert x <= Fraction(*map(int, fit["phase"]["fraction"]))
    assert possible == [
        ("J1901+5309", "original"),
        ("J0609+3652", "refined"),
        ("J0609+3652", "updated"),
    ]
    one = results["rows"][0]
    assert one["name"] == "J1637+4917"
    rec = one["fits"]["updated"]
    assert not rec["match"] and rec["limit"]["reason"] == "timing"
    assert rec["phase"]["inside"] == 9 and rec["phase"]["fainter"] == 4043
    assert rec["phase"]["pairs"] == 4140 and rec["phase"]["contrast"] > 0.95


def test_readers_see_the_same_records_and_qualification(record, results):
    for clock in ("cpu", "wall"):
        cost = results["costs"][clock]
        assert cost["decision"] == "Withheld" and cost["checks"]["rust"][2] > 1.05
    for name, s in charts.artifacts(results, record).items():
        assert (study.HERE / name).read_bytes() == s.encode(), name
    with (study.HERE / "predictions.csv").open(encoding="ascii") as f:
        forecasts = list(csv.DictReader(f))
    assert len(forecasts) == 99
    assert sum(r["threshold_attainable"] == "True" for r in forecasts) == 3
    assert sum(r["limit_reason"] == "timing" for r in forecasts) == 83
    assert sum(r["limit_reason"] == "coverage" for r in forecasts) == 13
    for name in ("comparison.svg", "comparison-mobile.svg"):
        text = (study.HERE / name).read_text()
        assert "Speedup withheld" in text and "× faster" not in text
    raw = (study.HERE / "compare.html").read_text().split('id="records">')[1].split("</script>")[0]
    payload = json.loads(raw)
    assert all("ratio" not in t for t in payload["costs"].values())
    assert sum(len(r["points"]) for r in payload["rows"]) == 9656


@pytest.mark.parametrize("change", ["clock", "blank", "native", "route", "digest"])
def test_bad_visits_fail_even_with_same_csv(record, change):
    visit = deepcopy(next(v for v in record["visits"] if v["arm"] == "rust"))
    if change == "clock":
        visit["cpu"]["work"] += 1
    elif change == "blank":
        visit["wall"]["work"] = 0
    elif change == "native":
        visit["native"] = None
    elif change == "route":
        visit["routes"][study.PRACTICE]["refined"] = study.bridge.DELEGATED
    else:
        visit["digest"] = "0" * 64
    with pytest.raises(ValueError):
        study.check_visit(visit, "rust", record["outcome"])
