"""Rebuild both reports, including the ineligible machine, and attack the raw evidence."""

import csv
import json
from collections import Counter
from copy import deepcopy
from unittest.mock import patch
from xml.etree import ElementTree

import pytest

from docs.benchmarks.bls_complete import allocations, analysis, charts, reference, study, verify
from docs.benchmarks.eclipse_grid.study import canonical, digest


@pytest.fixture(scope="module")
def recovered():
    return reference.recover()


@pytest.fixture(scope="module")
def batches(recovered):
    with patch.object(reference, "recover", return_value=recovered):
        return allocations.read()


def test_allocation_and_trials(batches):
    first, more, groups, counts = batches
    assert len(first) == 5 and len(more) == 1
    assert not first[4]["hardware"]["eligible"] and "visits" not in first[4]
    assert more[0]["hardware"]["eligible"]
    assert more[0]["head"]["host"]["revision"] == verify.REVISION
    assert more[0]["head"]["host"]["revision"] != allocations.SUPPLEMENT[0][2]
    assert set(counts["trials"].values()) == {428_950_215}
    assert sum(counts["maxima"].values()) == 394
    assert sum(counts["dense"].values()) == 4 * 426_930_321
    for k, n in [("initial", 432), ("six", 96), ("combined", 528)]:
        values = analysis.observations(groups[k])
        assert len(values) == n
        assert set(Counter(r["index"] for r in values).values()) == {16}
        assert len({r["result"] for r in values}) == n // 4
    original = {v["index"] for m in groups["initial"] for v in m["visits"]}
    absent = {v["index"] for m in groups["six"] for v in m["visits"]}
    assert absent == {4, 9, 14, 19, 24, 29}
    assert original.isdisjoint(absent) and original | absent == set(range(33))


def test_every_public_artifact_and_control(batches):
    with patch.object(allocations, "read", return_value=batches):
        payloads = charts.artifacts()
    for name, data in payloads.items():
        assert data == (study.HERE / name).read_bytes(), name
        if name.endswith(".svg"):
            assert ElementTree.fromstring(data).tag.endswith("svg")
    visits = list(csv.DictReader(payloads["visits.csv"].decode().splitlines()))
    assert len(visits) == 528
    results = json.loads(payloads["estimates.json"])
    assert list(sorted(results["jobs"])) == list("01234")
    assert results["groups"]["six"] == results["jobs"]["4"]
    for setting, row in results["groups"]["combined"]["settings"].items():
        for clock in ("cpu", "wall"):
            for arm in study.ARMS:
                selected = [
                    x
                    for x in visits
                    if x["arm"] == arm and (setting == "all" or x["setting"] == setting)
                ]
                assert len(selected) == (132 if setting == "all" else 33)
                assert row["kib"][arm] == max(int(x["kib"]) for x in selected)
                total = sum(int(x[f"{s}_{clock}_ns"]) for s in analysis.STAGES for x in selected)
                assert total == row[clock]["totals"][arm]
            for criterion in ("sum", "median"):
                estimate = row[clock][criterion]
                stable = all(0.95 <= lo <= hi <= 1.05 for _, lo, hi in estimate["controls"])
                assert (estimate["decision"] == "Withheld") is (not stable)
                assert (estimate["ratio"] is not None) is stable


@pytest.fixture(scope="module")
def six():
    files = verify.folder(study.HERE / "evidence/six1")
    run = allocations.SUPPLEMENT[0][0]
    return verify.hardware(files["hardware.json"], run=run), [
        json.loads(line) for line in files["journal.jsonl"].splitlines()
    ]


@pytest.mark.parametrize(
    "mutation, error",
    [
        ("deleted", "complete journal"),
        ("digest", "sealed journal"),
        ("duplicate", "fresh interpreter"),
        ("order", "launch order"),
        ("clock", "positive clocks"),
        ("long", "clock within visit"),
        ("route", "dispatch"),
        ("warnings", "unchanged result"),
        ("wide", "AVX-512 trials"),
        ("model", "Astropy reference"),
        ("period", "Astropy reference"),
        ("mask", "Astropy reference"),
        ("revision", "measured revision"),
    ],
)
def test_reject_changes_even_if_prefix_hash_is_recomputed(recovered, six, mutation, error):
    probe, original = six
    rows = deepcopy(original)
    first, second = rows[2]["visit"], rows[4]["visit"]
    if mutation == "deleted":
        del rows[-3:-1]
    elif mutation == "duplicate":
        second["pid"] = first["pid"]
    elif mutation == "order":
        rows[1], rows[3] = rows[3], rows[1]
    elif mutation == "clock":
        first["timings"]["read"]["cpu"] = True
    elif mutation == "long":
        first["timings"]["long"]["wall"] = 10**18
    elif mutation == "route":
        first["routes"]["short"][0] = 0
    elif mutation == "warnings":
        first["warnings"].append("unrecorded warning")
    elif mutation == "wide":
        first["wide"] = 1
    elif mutation in ("model", "period", "mask"):
        band = rows[2]["science"]["bands"]["long"]
        if mutation == "model":
            band["state"] = {}
        elif mutation == "mask":
            band["ties"][0]["mask"] = "0" * 64
        else:
            band["sha256"]["period"] = "0" * 64
    elif mutation == "revision":
        rows[0]["host"]["revision"] = allocations.SUPPLEMENT[0][2]
    prefix = b"".join(canonical(r) + b"\n" for r in rows[:-1])
    rows[-1]["prefix"] = digest(prefix) if mutation != "digest" else "0" * 64
    raw = prefix + canonical(rows[-1]) + b"\n"
    with pytest.raises(ValueError, match=error):
        verify.journal(raw, probe, 4, recovered[0])


def test_no_timing_can_be_moved_to_unsupported_host(recovered):
    rows = verify.inventory()
    with pytest.raises(ValueError, match="published inventory"):
        verify.allocation("host4", 4, allocations.inventory()[0], recovered[0])
    with pytest.raises(ValueError, match="published bytes"):
        verify.allocation("host0", 0, rows[1], recovered[0])
    with pytest.raises(ValueError, match="measurement job"):
        verify.inspect(verify.folder(study.HERE / "evidence/six1"), 4, recovered[0])
