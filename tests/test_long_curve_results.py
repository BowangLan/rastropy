"""Check each individual time, measurement gate and published artifact without a timed fit."""

import csv
import io
import json
from xml.etree import ElementTree

import pytest

from docs.benchmarks.long_curve import analysis as a
from docs.benchmarks.long_curve import charts, run, verify


@pytest.fixture(scope="module")
def measured():
    return verify.read(samples=True)


def test_archive_uses_all_visits(measured):
    assert measured["complete"] and measured["digest"] == verify.RECORDED
    assert measured["rows"][-1]["visit"]["end"] <= measured["completed"]
    assert len({r["visit"]["pid"] for r in measured["rows"]}) == 27
    table = list(csv.DictReader(io.StringIO(a.visits(measured))))
    assert len(table) == 27
    assert [r["sequence"] for r in table[::3]] == [seq for _, seq in run.ORDERS]
    for record, saved in zip(measured["rows"], table, strict=True):
        v = record["visit"]
        assert v["arm"] == saved["arm"]
        assert int(saved["observations"]) == record["n"]
        assert int(saved["pid"]) == v["pid"]
        assert int(saved["peak_kib"]) == v["kib"]
        assert saved["edges_sha256"] == v["observation"]["edges"]["sha256"]
        assert list(map(int, saved["boundaries"].split())) == v["observation"]["boundaries"]
        for stage in a.STAGES:
            for clock in a.CLOCKS:
                assert int(saved[f"{stage}_{clock}_ns"]) == v[stage][clock]


def test_every_published_file_and_every_gate(measured):
    generated = charts.artifacts(measured)
    for name, content in generated.items():
        assert content.encode() == (run.HERE / name).read_bytes(), name
        if name.endswith(".svg"):
            assert ElementTree.fromstring(content).tag.endswith("}svg")
    payload = generated["compare.html"].split('id="records" type="application/json">', 1)[1]
    data = json.loads(payload.split("</script>", 1)[0])
    assert set(data) == {"100000", "1000000"}
    estimates = list(csv.DictReader(io.StringIO(generated["estimates.csv"])))
    assert len(estimates) == 16
    for row in estimates:
        n, stage, clock, arm = (row[k] for k in ("observations", "stage", "clock", "arm"))
        chart = data[n][stage][clock]
        entry = chart["comparisons"][arm]
        assert row["verdict"] == entry["status"]
        costs = {}
        for code in ("A", arm):
            costs[code] = [
                r["visit"][stage][clock]
                for r in measured["rows"]
                if str(r["n"]) == n and r["visit"]["arm"] == code
            ]
            assert len(costs[code]) == int(row["rounds"])
            assert chart["times"][code]["values"] == [x / a.SECOND for x in costs[code]]
        failure = any(100 * max(v) > 105 * min(v) for v in costs.values())
        columns = [row[key + "_ratio"] for key in ("median", "lower", "upper")]
        if failure:
            assert entry["ratio"] is None and row["verdict"] == "Withheld"
            assert columns == [""] * 3 and row["hundred"] == "False" and row["unstable"]
        else:
            assert entry["ratio"] == list(map(float, columns))
            assert not row["unstable"]


def encode(records):
    return b"".join(map(run.canonical, records))


@pytest.mark.parametrize(
    "mutate,message",
    [
        (lambda rec: rec[0].update(practice=True), "study identity"),
        (lambda rec: rec[1].update(index=1), "visit sequence"),
        (lambda rec: rec[2]["visit"].update(pid=rec[1]["visit"]["pid"]), "reused PID"),
        (lambda rec: rec[2]["visit"].update(start=rec[1]["visit"]["start"]), "overlapping"),
        (lambda rec: rec[1]["visit"].update(dispatch=[["unexpected"]]), "reference route"),
        (lambda rec: rec[2]["visit"].update(dispatch=[]), "dispatch"),
        (lambda rec: rec[2]["visit"]["package"].update(installed=176), "installation"),
        (lambda rec: rec[2]["visit"]["observation"]["boundaries"].pop(), "observation"),
        (lambda rec: rec[2]["visit"]["fit"].update(cpu=0), "clock order"),
        (lambda rec: rec[3]["visit"]["fit"].update(wall=True), "clock order"),
        (lambda rec: rec[-2]["visit"]["full"].update(wall=10**18), "journal prefix"),
        (lambda rec: rec[-1].update(visits=26), "completion"),
    ],
)
def test_mutation_rejected(mutate, message):
    records = [json.loads(line) for line in verify.JOURNAL.read_bytes().splitlines()]
    mutate(records)
    with pytest.raises(ValueError, match=message):
        verify.validate(encode(records))


def test_unsealed_journal_allows_audit_only():
    raw = verify.JOURNAL.read_bytes()
    for missing in (1, 2, 5, 27):
        prefix = b"".join(raw.splitlines(keepends=True)[:-missing])
        with pytest.raises(ValueError, match="incomplete journal"):
            verify.validate(prefix)
        doc = verify.validate(prefix, partial=True)
        assert not doc["complete"] and doc["completed"] is None
        with pytest.raises(ValueError, match="complete measurement"):
            charts.artifacts(doc)
    with pytest.raises(ValueError, match="incomplete line"):
        verify.validate(raw[:-1], partial=True)
