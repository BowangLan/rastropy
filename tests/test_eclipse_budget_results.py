"""Audit the budget and method comparisons independently of chart construction."""

import csv
import io
import json
from copy import deepcopy
from xml.etree import ElementTree

import pytest

from docs.benchmarks.eclipse_budget import analysis, charts, study, verify
from docs.benchmarks.eclipse_grid.study import canonical


@pytest.fixture(scope="module")
def panel():
    docs = verify.all_records()
    return docs, analysis.compare(docs)


def test_screening_is_not_a_speedup(panel):
    docs, result = panel
    assert len(docs) == 8 and all(len(x["visits"]) == 8 for x in docs)
    for clock in ("cpu", "wall"):
        sums = {k: 0 for k in study.ARMS}
        for d in docs:
            for v in d["visits"]:
                t = v[clock]
                assert t["total"] == t["work"] + t["audit"]
                sums[v["arm"]] += t["total"] - t["audit"]
        tab = result[clock]
        assert sums == {k: v["work"] for k, v in tab["sums"].items()}
        assert set(tab["policies"]) == {"all", "screen"}
        for key in tab["policies"]:
            assert tab["policies"][key]["ratio"][0] == sums["stock_" + key] / sums["rust_" + key]
        delta = tab["budget"]
        assert "ratio" not in delta
        assert delta["saving"][0] == (sums["stock_screen"] - sums["rust_all"]) / 1e9
        assert delta["repeat"] == (sums["stock_screen_repeat"] - sums["rust_all_repeat"]) / 1e9


def test_complete_csv_and_no_fit_case(panel):
    docs, result = panel
    assert [r["source"] for r in result["stars"]] == list(study.signals.sources())
    assert len({s["source"] for s in result["stars"]}) == 64
    assert sum(s["selected"] for s in result["stars"]) == 7
    assert result["counts"]["screen"]["searched"] == 7
    assert result["counts"]["all"]["searched"] == 64
    for key, total in verify.BOTH.items():
        counts = result["counts"][key]
        assert counts["examined"] == 64 and counts["periods"] == total
        rows = analysis.rows(docs, key)
        assert len(rows) == 64 and sum(r["epochs"] for r in rows) == 23_462
        assert sum(r["periods"] for r in rows) == total
    assert result["counts"]["screen"]["leads"] == 0
    assert result["counts"]["all"]["leads"] == 1
    assert result["counts"]["all"]["delegated"] == 1
    assert result["counts"]["all"]["no_fit"] == 2398
    assert result["stars"][19]["grid"]["short"]["no_fit"] == 2398
    assert set(result["follow_up"]) == {"1621838406122355072"}
    phase = result["follow_up"]["1621838406122355072"]
    assert phase["n"] == 2975 and phase["inside"] == 1129
    assert phase["fraction"] == ["4080448782112258", "12009922946991538"]
    assert phase["supported"] is False


@pytest.mark.parametrize("field", ["binaries", "stack", "batch", "Source"])
def test_refuse_reassignment_and_mixed_builds(panel, field):
    docs = deepcopy(panel[0])
    if field == "Source":
        docs[0]["outcomes"]["all"]["rows"][1]["Source"] = "changed"
    else:
        docs[0][field] = None
    with pytest.raises(ValueError):
        verify.coverage(docs)


def test_exact_artifacts_and_displayed_numbers(panel):
    docs, result = panel
    products = charts.artifacts(result, docs)
    for path, rendered in products.items():
        assert (study.HERE / path).read_bytes() == rendered.encode()
    assert len(list(csv.DictReader(io.StringIO(products["visits.csv"])))) == 64
    for key in ("screen", "all"):
        rows = list(csv.DictReader(io.StringIO(products[f"observed-{key}.csv"])))
        assert [r["Source"] for r in rows] == list(study.signals.sources())
        assert sum(int(r["periods"]) for r in rows) == verify.BOTH[key]
    for name in ("budget.svg", "budget-mobile.svg"):
        root = ElementTree.fromstring(products[name])
        body = " ".join(root.itertext())
        assert all(label in body for label in ("Astropy", "Rastropy", "64"))
    records = products["compare.html"].split('<script id="records" type="application/json">')[1]
    assert canonical(json.loads(records.split("</script>")[0])) == canonical(result)
    assert "__DATA__" not in records
