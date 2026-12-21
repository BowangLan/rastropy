"""Archived native ARM64 runs must survive an independent review on any host."""

import csv
import hashlib
import io
import json
from statistics import median
from xml.etree import ElementTree as ET

import pytest

from docs.benchmarks.arm_bls import analysis, charts, study, verify


@pytest.fixture(scope="module")
def records():
    return verify.load()


def test_complete_records_and_previous_answers(records):
    assert set(records) == {"arm", "apple"}
    for label, r in records.items():
        assert r["tail"]["visits"] == 42
        assert r["result"] == verify.earlier(label)
        assert verify.differences(r["result"], verify.earlier("x86")) == ["transit_time"]
        assert r["result"]["sizes"] == [837, 6535967, 13]
        first, second = r["result"]["ties"]
        assert first["index"] == 974220 and second["index"] == 974221
        assert first["steps"] > 1 > second["steps"] and not r["result"]["recovered"]
        assert first["mask"] == second["mask"] and r["result"]["inside"] == 15
        for check in r["head"]["checks"].values():
            for objective in study.TESTS:
                row = check["objectives"][objective]
                assert row["cases"] == 8192
                assert row["compared"] + row["no_fit"] == 172808
                assert row["delegated"] > 0
        assert [list(group) for group in (r["warmup"], *r["rounds"])] == study.schedule()
    assert records["arm"]["result"] == records["apple"]["result"]


def test_display_times_and_decisions_are_independent_of_execution_order(records):
    panels = analysis.panels(records)
    for label, doc in panels.items():
        assert len(doc["visits"]) == 42
        measured = [v for v in doc["visits"] if v["round"] > 0]
        for clock, summary in doc["clock"].items():

            def times(arm):
                return [v[clock] for v in measured if v["arm"] == arm]

            for key in study.ARMS:
                assert len(times(key)) == 6
                assert median(times(key)) / 1e9 == summary["median"][key]
            for pair, row in summary["pairs"].items():
                a, b, c, d = study.PAIRS[pair]
                for x, y, r in (
                    (a, c, row["ratio"]),
                    (a, b, row["checks"][a]),
                    (c, d, row["checks"][c]),
                ):
                    ratios = [i / j for i, j in zip(times(x), times(y), strict=True)]
                    assert median(ratios) == r[0]
                diff = [(i - j) / 1e9 for i, j in zip(times(a), times(c), strict=True)]
                assert median(diff) == pytest.approx(row["saving"][0], abs=1.0e-12)
                ok = all(x >= 0.95 and y <= 1.05 for _, x, y in row["checks"].values())
                assert ok == (row["decision"] != "Withheld"), (label, clock, pair)
    cpu = panels["apple"]["clock"]["cpu"]
    assert cpu["checks"]["rust"][2] > 1.05
    assert cpu["pairs"]["stock / rust"]["decision"] == "Withheld"
    assert cpu["pairs"]["preview / rust"]["decision"] == "Withheld"
    assert cpu["pairs"]["stock / preview"]["decision"] == "Faster"


def test_all_published_artifacts_contain_the_same_rounds(records):
    files = charts.artifacts(records)
    for name, text in files.items():
        assert (verify.HERE / name).read_bytes() == text.encode(), name
        if name.endswith(".svg"):
            root = ET.fromstring(text)
            assert root.attrib["role"] == "img"
            assert "Unstable repeats" in "".join(root.itertext())
    doc = files["compare.html"]
    encoded = doc.split('<script id="records" type="application/json">', 1)[1].split(
        "</script>", 1
    )[0]
    assert json.loads(encoded) == json.loads(json.dumps(analysis.panels(records)))
    samples = list(csv.DictReader(io.StringIO(files["visits.csv"])))
    assert len(samples) == 84
    assert sum(r["round"] == "0" for r in samples) == 12
    assert sum(int(r["repeat"]) for r in samples) == 42
    estimates = list(csv.DictReader(io.StringIO(files["estimates.csv"])))
    assert len(estimates) == 12
    assert len({(r["host"], r["clock"], r["baseline"], r["candidate"]) for r in estimates}) == 12


@pytest.mark.parametrize(
    "entry,key,value,reason",
    [
        (0, "attempt", "2", "workflow"),
        (1, "arm", "rust", "launch"),
        (2, "science", "0" * 64, "periodogram"),
        (2, "restored", False, "state"),
        (2, "warnings", ["unexpected"], "state"),
        (2, "cpu", 0, "positive duration"),
        (2, "wall", 10**14, "wall enclosure"),
        (2, "serial", 1, "visit identity"),
        (3, "winner", 974221, "first maximum"),
        (3, "inside", 17, "tied membership"),
    ],
)
def test_resealed_records_still_check_the_actual_semantics(entry, key, value, reason):
    root = verify.HERE / "apple"
    checks = {k: json.loads((root / f"api{k}.json").read_bytes()) for k in ("7", "8")}
    lines = [json.loads(b) for b in (root / "journal.jsonl").read_bytes().splitlines()]
    obj = lines[entry]
    if entry == 2:
        obj = obj["record"]
    if entry == 3:
        obj = obj["science"]
    obj[key] = value
    prefix = b"".join(study.previous.canonical(r) for r in lines[:-1])
    lines[-1]["prefix"] = hashlib.sha256(prefix).hexdigest()
    with pytest.raises(ValueError, match=reason):
        verify.visits(prefix + study.previous.canonical(lines[-1]), "apple", checks)


def test_incomplete_or_ambiguous_input_cannot_supply_timings():
    with pytest.raises(ValueError, match="complete journal"):
        verify.visits(b"{}\n", "arm", {})
    with pytest.raises(ValueError, match="unique keys"):
        verify.canonical(b'{"arm":0,"arm":1}\n')
    assert verify.differences({"sha256": {}, "field": None}, {"sha256": {}}) == ["field"]
    assert analysis.stable((1, 0.95, 1.05))
    assert not analysis.stable((1, 0.9499999, 1.05))
    assert not analysis.stable((1, 0.95, 1.0500001))
