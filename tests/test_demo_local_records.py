"""Independent verification of real installed demo observations and their plots."""

import csv
import io
import json
import platform
from collections import Counter
from copy import deepcopy

import pytest

from docs.benchmarks.demo_local import catalog, results
from docs.benchmarks.eclipse_grid.study import canonical, digest
from rastropy import _demo as demo


@pytest.fixture(scope="module")
def original():
    return catalog.read(catalog.ORIGINAL)


def test_all_eighteen_builds_and_initial_instability(original):
    counts = Counter()
    for entry, data in original.values():
        assert data["format"] == 1 and len(data["methods"]) == 2
        assert entry["installed"] in (22, 179)
        for name, method in data["methods"].items():
            assert len(method["visits"]) == 32
            assert method["route"]["backend"] == "rust"
            assert demo.summarize(name, method, version=1) == method["summary"]
            for clock, report in method["summary"].items():
                counts[name, clock, report["status"]] += 1
                if report["status"] == "noisy":
                    assert report["ratio"] is None
                    assert any(x[1] < 0.95 or x[2] > 1.05 for x in report["controls"])
    for clock in ("cpu", "wall"):
        assert counts["blocks", clock, "noisy"] == 18
        assert counts["eclipse", clock, "faster"] == 12
        assert counts["eclipse", clock, "noisy"] == 6


def test_fused_centers_match_complete_record_and_preserve_masks(original):
    if platform.machine() != "x86_64":
        pytest.skip("reconstructs the fused centers using a nonfused x86-64 Astropy wheel")
    files = results.artifacts(catalog.ORIGINAL)
    for name, raw in files.items():
        assert (catalog.HERE / name).read_bytes() == raw
    diagnostic = json.loads(files["v1/rounding.json"])
    assert diagnostic["changed"] == 1450 and diagnostic["compared"] == 1450 * 897
    assert diagnostic["changed_cells"] == diagnostic["changed_trials"] == 0
    assert diagnostic["largest"] == 2.0**-57
    rows = list(csv.DictReader(io.StringIO(files["v1/results.csv"].decode())))
    assert len(rows) == 72
    events = [x for x in rows if x["method"] == "blocks" and x["clock"] == "cpu"]
    assert sum(float(x["after_astropy_us"]) > float(x["after_rust_us"]) for x in events) == 17
    for x in events:
        assert int(x["after_astropy_groups"]) + int(x["after_rust_groups"]) in (15, 16)
    assert all((r["speedup"] == "") == (r["status"] == "noisy") for r in rows)
    assert b"%%DESIGN%%" not in files["compare.html"]
    assert b"16.21" in files["compare.html"]
    assert len(original) == 18


@pytest.mark.parametrize(
    "case", ["archive", "installed", "native", "demo", "CPython", "route", "science"]
)
def test_changed_manifest_or_record_detected(original, case):
    stem = "v8-apple312"
    entry = original[stem][0].copy()
    files = {p.stem: p.read_bytes() for p in (catalog.ORIGINAL.folder / stem).glob("*.json")}
    if case == "archive":
        entry["archive"] = "bad"
    elif case == "installed":
        entry["installed"] -= 1
    elif case == "native":
        entry["native"] = "0" * 64
    elif case == "demo":
        files["demo"] += b" "
    elif case == "CPython":
        item = json.loads(files["demo"])
        item["machine"]["python"] = "3.15"
        files["demo"] = canonical(item) + b"\n"
        entry["demo"] = digest(files["demo"])
    elif case == "route":
        item = json.loads(files["routes"])
        item["enabled"]["probes"][0]["restored"] = False
        files["routes"] = canonical(item)
        entry["routes"] = digest(files["routes"])
    elif case == "science":
        item = json.loads(files["science"])
        item["wheel_sha256"] = "1" * 64
        files["science"] = canonical(item)
        entry["science"] = digest(files["science"])
    with pytest.raises(ValueError):
        catalog.verify(catalog.ORIGINAL, entry, files)


@pytest.mark.parametrize(
    "fault", ["route", "timing", "summary", "answer", "schedule", "negative", "version"]
)
def test_archive_replay_cannot_change_clock_dispatch_or_solution(original, fault):
    r = deepcopy(original[results.EXAMPLE][1])
    ref = {k: deepcopy(x["answer"]) for k, x in r["methods"].items()}
    b = r["methods"]["blocks"]
    if fault == "timing":
        for v in b["visits"]:
            v["cpu"] *= 3
    elif fault == "summary":
        b["summary"]["wall"]["ratio"] = [5, 4, 6]
    elif fault == "answer":
        b["answer"]["edges"].pop()
    elif fault == "schedule":
        b["visits"][1]["round"] = 8
    elif fault == "negative":
        b["visits"][0]["cpu"] = -1
    elif fault == "version":
        r["format"] = 2
    elif fault == "route":
        b["route"]["backend"] = "astropy"
    with pytest.raises(ValueError):
        results.check_report(r, 1, ref)
