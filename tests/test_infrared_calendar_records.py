"""Check the public WISE trial journal, dose comparisons and denominator choices."""

import csv
import json
import statistics
from fractions import Fraction

import pytest

from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_cadence import charts, search, verify


def test_public_identifiers_and_equal_files():
    doc = verify.publication()
    assert doc["run"] == 50769146353 and doc["job"] == 156667219296
    assert doc["files"]["stock.json.xz"] == doc["files"]["rust.json.xz"]
    for name in ("stock.json.xz", "journal.jsonl"):
        assert digest((verify.EVIDENCE / name).read_bytes()) == doc["files"][name]


def test_replaced_publication_fails_before_using_an_altered_digest(tmp_path, monkeypatch):
    doc = verify.publication()
    doc["journal"] = "0" * 64
    (tmp_path / "record.json").write_bytes(canonical(doc))
    monkeypatch.setattr(search, "HERE", tmp_path)
    with pytest.raises(ValueError, match="publication record"):
        verify.publication()


@pytest.mark.parametrize(
    "part", ["order", "overlap", "pid", "clock", "binding", "route", "warning", "outcome"]
)
def test_recomputing_the_seal_does_not_allow_impossible_visits(part):
    source = (verify.EVIDENCE / "journal.jsonl").read_bytes()
    rows = list(map(json.loads, source.splitlines()))
    launch, done = rows[13:15]
    trial = done["record"]
    if part == "order":
        launch["arm"] = "wrong"
    elif part == "overlap":
        launch["start"] = rows[1]["start"]
    elif part == "pid":
        trial["pid"] = rows[2]["record"]["pid"]
    elif part == "clock":
        trial["timings"]["fit_cpu"] += 1
    elif part == "binding":
        trial["package"] = {"active": False}
    elif part == "route":
        rows[4]["record"]["dispatch"][0][3] -= 1
    elif part == "warning":
        trial["warnings"].append("unexpected")
    elif part == "outcome":
        trial["result"]["edges"] = "0" * 64
    raw = b"".join(canonical(r) + b"\n" for r in rows[:-1])
    rows[-1]["prefix"] = digest(raw)
    forged = raw + canonical(rows[-1]) + b"\n"
    assert forged != source
    with pytest.raises(ValueError):
        verify.journal(forged, practice=False)


def test_paired_times_exclude_warmup_and_show_same_work():
    summary = json.loads((search.HERE / "summary.json").read_bytes())
    with (search.HERE / "visits.csv").open() as f:
        visits = list(csv.DictReader(f))
    assert len(visits) == 36 and len({v["pid"] for v in visits}) == 36
    for key in ("cpu", "wall", "fit_cpu", "fit_wall"):
        by_round = [
            {v["arm"]: int(v[key]) / 10**9 for v in visits if int(v["round"]) == r}
            for r in range(1, 9)
        ]
        assert all(set(row) == {"stock", "rust", "control", "repeat"} for row in by_round)
        result = summary["costs"][key]
        assert result["decision"] == "Faster"
        assert result["hundred"] == key.startswith("fit_")
        assert result["ratio"][0] == pytest.approx(
            statistics.median(r["stock"] / r["rust"] for r in by_round)
        )
        for solver in by_round[0]:
            assert result["median"][solver] == pytest.approx(
                statistics.median(r[solver] for r in by_round)
            )


def test_raw_ticks_distinguish_overall_and_eligible_only_recovery():
    with (search.HERE / "sources.csv").open() as f:
        sources = list(csv.DictReader(f))
    with (search.HERE / "rates.csv").open() as f:
        rates = [v for v in csv.DictReader(f) if v["group"] == "All sources"]
    assert len(sources) == 582 * 7 and len(rates) == 35
    for row in rates:
        subset = [r for r in sources if r["days"] == row["days"]]
        assert len({r["field"] for r in subset}) == len(subset) == 582
        total = sum(int(r["calendar_ticks"]) for r in subset)
        usable = sum(int(r["eligible_ticks"]) for r in subset)
        found = sum(int(r[row["amplitude"] + "_recovered_ticks"]) for r in subset)
        assert 0 <= found <= usable <= total
        assert float(Fraction(found, total)) == float(row["recovered"])
        if usable:
            assert float(Fraction(found, usable)) == float(row["conditional"])
        else:
            assert row["conditional"] == "" and int(row["days"]) in (30, 90)


def test_published_charts_reproduce_from_verified_runs_and_calendar():
    charts.generate(check=True)
