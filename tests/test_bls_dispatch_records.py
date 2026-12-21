"""Exercise both sides of the actual CPU gate and reject re-labelled or incomplete evidence."""

import json
from copy import deepcopy
from unittest.mock import patch

import pytest

from docs.benchmarks.bls_dispatch import replay as r
from docs.benchmarks.eclipse_grid.study import canonical, digest


@pytest.fixture(scope="module", params=list(r.RUNS))
def data(request):
    name = request.param
    series = r.RUNS[name]
    entries = r.inventory(name, series)
    actual = r.study.reference()
    with patch.object(r.study, "reference", return_value=actual):
        doc = r.read(name)
        yield series, entries, r.study.HERE / "evidence" / name, doc


def test_all_implementations_and_hardware(data):
    series, entries, folder, doc = data
    cases = r.study.reference()
    assert sum(len(grid) for grid in cases.values()) == 264
    assert all(len(grid) == 66 for grid in cases.values())
    assert doc["coverage"]
    assert {row["eligible"] for row in doc["rows"]} == {False, True}
    assert len(doc["rows"]) == len(entries)
    for entry, actual in zip(entries, doc["rows"], strict=True):
        path = folder / entry["name"]
        reports = [json.loads((path / (m + ".json")).read_bytes()) for m in r.study.MODES]
        assert reports[0]["native"] is None and all(x["wide"] is None for x in reports[:2])
        assert actual["answers"] == digest(canonical(cases))
        assert len(set(actual["libraries"])) == 2 and actual["tests"] >= 27
        assert reports[1]["controls"] == reports[2]["controls"]
        for setting, counts in reports[2]["wide"].items():
            assert len(counts) == 66
            expected = 539182 if actual["eligible"] and setting.startswith("weighted_") else 0
            assert sum(counts) == expected
        assert actual["wide"] == (1_078_364 if actual["eligible"] else 0)
        assert json.loads((path / "result.json").read_bytes())["source"] == series.sources


def test_both_kinds_of_cpus_are_needed(data):
    rows = deepcopy(data[-1]["rows"])
    for selection in (True, False):
        for row in rows:
            row.update(eligible=selection, wide=1078364 if selection else 0)
        assert not r.suffices(rows)
    with pytest.raises(ValueError, match="allocations"):
        r.suffices(rows[:2])
    rows[0]["wide"] = 1
    with pytest.raises(ValueError, match="routing"):
        r.suffices(rows)
    rows[0]["answers"] = "wrong"
    with pytest.raises(ValueError, match="answers"):
        r.suffices(rows)


@pytest.mark.parametrize("key", ["revision", "name", "job", "artifact", "archive", "run", "files"])
def test_wrong_job_or_payload(data, key):
    series, entries, *_ = data
    for i, raw in enumerate(entries):
        item = deepcopy(raw)
        item[key] = {"files": {}, "revision": "0" * 40, "name": "wrong", "archive": "invalid"}.get(
            key, 0
        )
        with pytest.raises(ValueError):
            r.check_origin(item, i if i < 3 else None, series)


@pytest.mark.parametrize(
    "mutation",
    [
        "route",
        "ref",
        "no_fit",
        "lib",
        "tests",
        "hardware",
        "build",
        "source",
        "affinity",
        "clock",
        "planned",
        "missing",
        "extra",
    ],
)
def test_plausible_new_digests_cannot_cover_missing_measurements(tmp_path, data, mutation):
    series, entries, folder, doc = data
    i = next(i for i, row in enumerate(doc["rows"]) if row["eligible"])
    entry = deepcopy(entries[i])
    path = folder / entry["name"]
    for name in r.FILES:
        (tmp_path / name).write_bytes((path / name).read_bytes())
    result = json.loads((path / "result.json").read_bytes())
    counted = json.loads((path / "counted.json").read_bytes())
    if mutation == "route":
        counted["wide"]["likelihood"][0] = 1
        counted["wide"]["weighted_snr"][0] -= 1
    elif mutation == "ref":
        counted["answers"] = "c" * 64
    elif mutation == "no_fit":
        counted["controls"]["weighted"]["sha256"] = "d" * 64
    elif mutation == "lib":
        counted["native"] = doc["rows"][i]["libraries"][0]
    elif mutation == "tests":
        result["native_tests"] -= 1
    elif mutation == "hardware":
        result["status"]["hardware"]["eligible"] = False
    elif mutation == "build":
        counted["build"]["fast_math"] = True
    elif mutation == "source":
        result["source"]["sha256"] = "b" * 64
    elif mutation == "affinity":
        result["host"]["cpus"] = [0, 1]
    elif mutation == "clock":
        result["host"]["schedule"] = "7" * 64
    elif mutation == "planned":
        result["wide"] = 0
    elif mutation == "extra":
        (tmp_path / "spare").touch()
    elif mutation == "missing":
        (tmp_path / "standard.json").unlink()
    (tmp_path / "counted.json").write_bytes(canonical(counted) + b"\n")
    result["files"]["counted.json"] = r.sha(tmp_path / "counted.json")
    (tmp_path / "result.json").write_bytes(canonical(result) + b"\n")
    for key in ("counted.json", "result.json"):
        entry["files"][key] = r.sha(tmp_path / key)
    with pytest.raises(ValueError):
        r.verify(tmp_path, entry, series, i if i < 3 else None)
