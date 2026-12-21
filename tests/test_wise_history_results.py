"""Public journal, answer reconstruction, paired populations and first-hit recovery."""

import csv
import json
import xml.etree.ElementTree as ET
from collections import Counter

import numpy as np
import pytest

from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.wise_history import analysis as a
from docs.benchmarks.wise_history import charts, study, tables, verify

ROOT = study.HERE


@pytest.fixture(scope="module")
def study_data():
    v, answers, timing = verify.read()
    science, rows = tables.science(v, answers)
    return v, answers, timing, science, rows


def test_wheel_agreement_and_eligible_histories(study_data):
    sample, answers, timing, science, _ = study_data
    assert len(sample.times) == 10723 and len(sample.parents) == 1164
    assert sum(max(0, n - 2) for n in np.diff(sample.offsets)) == 8989
    checks = timing["checks"]
    reference = checks["astropy"]["result"]
    assert (reference["boundaries"], reference["alerts"], reference["sources"]) == (
        81398,
        1181,
        237,
    )
    for m in ("direct", "scope"):
        assert checks[m]["result"] == reference
        assert checks[m]["dispatch"] == [["stats.bayesian_blocks", "rust", "measures", 17978]]
    assert all(len(updates) == 8989 for bases, updates in answers)
    assert science["observed"]["field"]["decisions"] == dict(
        neither=3405, lost=0, gained=1, retained=0
    )


def test_first_any_and_repeat_counts(study_data):
    *_, science, rows = study_data
    host = science["observed"]["host"]
    assert host["decisions"] == dict(neither=4403, lost=0, gained=922, retained=258)
    assert host["first"]["transitions"] == dict(neither=499, lost=1, gained=6, retained=76)
    assert host["first"]["change"] == (5.0, 0.0, 10.0)
    assert host["any"]["transitions"] == dict(neither=379, lost=0, gained=103, retained=100)
    assert host["repeats"]["blocks"] == 944 and host["repeats"]["plain"] == 42
    (lost,) = [r for r in rows["sources"] if r["plain_first"] and not r["blocks_first"]]
    assert lost["name"] == "J120355.27+581945.3"
    assert lost["blocks_earlier"] and lost["blocks_mjd"] < lost["plain_mjd"] - 90
    assert lost["blocks_any"] and lost["plain_any"]
    with (ROOT / "evidence" / "astropy.csv").open() as f:
        records = list(csv.DictReader(f))
    assert any(
        x["parent"] == lost["source"] and float(x["mjd"]) == lost["plain_mjd"] and x["alert"] == "1"
        for x in records
    )


def test_exact_tick_totals_and_unchanged_alert(study_data):
    *_, science, rows = study_data
    assert science["primary"]["different"] == [1, 8]
    one = 90 * a.windows.TICKS
    (lost,) = [
        r for r in rows["visits"] if r["ticks_90"] and r["plain_flux50"] and not r["blocks_flux50"]
    ]
    assert lost["name"] == "J182419.03+430949.5"
    assert lost["blocks"] == 1 and lost["plain"] == 0
    assert any(
        r["name"] == lost["name"]
        and r["blocks_flux50"]
        and not r["plain_flux50"]
        and r["ticks_90"] > 0
        for r in rows["visits"]
    )
    p = science["primary"]
    assert p["total"]["lost"] == one
    assert p["total"]["gained"] == 8 * one
    assert p["all"]["change"][0] == 7 * one / p["ticks"] * 100
    assert p["observed"]["change"][0] == 7 * one / p["total"]["eligible"] * 100
    for r in rows["settings"]:
        assert r["ticks"] == 582 * a.windows.span(r["days"])
        assert r["ticks"] == sum(r[x + "_ticks"] for x in ("short", "no_visit", *a.CATEGORIES))
        assert r["plain_ticks"] == r["retained_ticks"] + r["lost_ticks"]
        assert r["blocks_ticks"] == r["retained_ticks"] + r["gained_ticks"]


def test_exact_draw_with_replacement():
    w = a.replicates()
    assert w.shape == (10000, 582) and np.all(w.sum(axis=1) == 582)
    positions = np.random.default_rng(8132026).integers(0, 582, size=(10000, 582))
    raw = np.arange(582, dtype=np.int64)
    np.testing.assert_array_equal(w @ raw, raw[positions].sum(axis=1))


def test_timing_completeness(study_data):
    timing = study_data[2]
    assert Counter(item["round"] for item in timing["visits"]) == {i: 6 for i in range(13)}
    assert len({row["pid"] for row in timing["visits"]}) == 78
    full = timing["comparisons"]
    for arm, ratio in (("direct", 14.32), ("scope", 13.99)):
        total = full[arm]["total"]["cpu"]
        assert total["decision"] == "Faster" and round(total["ratio"][0], 2) == ratio
        assert not total["hundred"]
        for check in total["checks"].values():
            assert 0.95 <= check[1] <= check[2] <= 1.05
        assert full[arm]["review"]["cpu"]["decision"] == "Inconclusive"
        assert full[arm]["write"]["cpu"]["decision"] == "Withheld"


def test_public_tables_and_charts(study_data):
    *_, timing, science, rows = study_data
    for leaf, data in charts.artifacts(science, timing, rows).items():
        assert (ROOT / leaf).read_bytes() == data
        if leaf.endswith(".svg"):
            root = ET.fromstring(data)
            assert root.get("role") == "img"
            text = "".join(root.itertext())
            if leaf.startswith("timing"):
                assert "14.32×" in text and "69.93×" in text
            else:
                assert "1,180" in text and "258" in text
    page = (ROOT / "compare.html").read_text()
    data = json.loads(page.split('id="records">')[1].split("</script>")[0])
    assert len(data["pulses"]) == 49
    assert canonical(data["costs"]) == canonical(timing["comparisons"])
    assert [x["level"] for x in data["pulses"]] == list(a.search.LEVELS) * 7


@pytest.mark.parametrize("key", ["run", "revision", "name", "job", "artifact", "archive", "files"])
def test_origin_fields(key):
    item = json.loads((ROOT / "record.json").read_bytes())
    item[key] = {"job": True, "artifact": 0, "files": {}}.get(key, "bad")
    with pytest.raises(ValueError):
        verify.origin(item)


@pytest.mark.parametrize(
    "key",
    [
        "run",
        "version",
        "overlap",
        "cut",
        "reverse",
        "order",
        "clock",
        "pid",
        "set",
        "stage",
        "warning",
        "calls",
        "plain",
        "archive",
        "unstable",
        "miss",
        "rss",
        "stamp",
        "extra",
    ],
)
def test_updated_seal_is_not_enough(key):
    log = [json.loads(x) for x in (ROOT / "evidence/journal.jsonl").read_bytes().splitlines()]
    row = log[22]["record"]
    if key == "run":
        log[0]["run"] = "1"
    elif key == "version":
        log[0]["host"]["revision"] = "a" * 40
    elif key == "overlap":
        log[5]["started"] = log[1]["started"]
    elif key == "cut":
        log.pop(-2)
    elif key == "reverse":
        log[5], log[7] = log[7], log[5]
    elif key == "order":
        log[0]["plan"][5][1] = "plain"
    elif key == "clock":
        row["timings"]["wall"] += 10**14
        row["timings"]["fit_wall"] += 10**14
    elif key == "pid":
        row["pid"] = log[2]["record"]["pid"]
    elif key == "set":
        row["round"] = True
    elif key == "stage":
        row["timings"]["fit_cpu"] += 2
    elif key == "warning":
        row["warnings"] = ["new"]
    elif key == "calls":
        log[4]["record"]["prefixes"] = "0" * 64
    elif key == "plain":
        log[8]["record"]["result"]["boundaries"] += 1
    elif key == "archive":
        log[4]["record"]["archive"] = log[2]["record"]["archive"]
    elif key == "unstable":
        row["result"]["events"] = "0" * 64
    elif key == "miss":
        log[4]["record"]["dispatch"][0][-1] -= 1
    elif key == "rss":
        row["kib"] = False
    elif key == "stamp":
        log[-1]["finished"] = log[0]["started"]
    elif key == "extra":
        row["shared"] = True
    raw = b"".join(canonical(x) + b"\n" for x in log[:-1])
    log[-1]["prefix"] = digest(raw)
    with pytest.raises(ValueError):
        verify.journal(raw + canonical(log[-1]) + b"\n")
