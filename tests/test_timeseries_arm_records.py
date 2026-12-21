"""Keep both original native failures and their like-for-like ARM64 rechecks."""

import hashlib
import json
from pathlib import Path

import pytest

from docs.benchmarks.arm_timeseries.accepted import accepted
from rastropy import _timeseries_checks as checks

HERE = Path(__file__).resolve().parents[1] / "docs/benchmarks/arm_timeseries"
RECORDS = {
    "linux": (
        "bcf655c9de3b754f55ad0385f7d159871f56fedddd296af088f83533d42645e2",
        "afad4dbfcebd919e4d690e7fec51930366703eb47951670f02bd36248017de70",
    ),
    "macos": (
        "849ee5456298532eef3c3fa20be349689b82e83da2701364faceec5c39845026",
        "c991e0b6a86fb25ce24fcb538c26cc131eb444648e5e8dc5092942fdefc92f9f",
    ),
}


def compare(platform):
    records = []
    for name, sha in zip(("baseline", "matched"), RECORDS[platform], strict=True):
        raw = (HERE / f"{name}-{platform}.json").read_bytes()
        assert hashlib.sha256(raw).hexdigest() == sha
        doc = json.loads(raw)
        assert doc["versions"] == ["3.12.16", "7.2.4", "2.5.5"]
        assert doc["probe"] == hashlib.sha256((HERE / "probe.py").read_bytes()).hexdigest()
        assert doc["bls"] == checks._ARM_BLS["darwin" if platform == "macos" else "linux"]
        assert not doc["warnings"]
        records.append(doc)
    original, matched = records
    assert matched["extension"] != original["extension"]
    for key in ("bls", "versions", "platform", "probe", "machine", "build"):
        assert matched[key] == original[key]
    return original, matched


@pytest.mark.parametrize(
    ("system", "affected", "grids", "powers"),
    [("linux", 25, 21, 209), ("macos", 24, 20, 159)],
)
def test_direct_scoped_and_grid_rechecks(system, affected, grids, powers):
    old, current = compare(system)
    with pytest.raises(ValueError):
        accepted(old)
    accepted(current)
    for before, now in zip(old["curves"], current["curves"], strict=True):
        assert before["direct_route"][0][1] == "astropy"
        assert before["scope_route"][0][1] == "inactive"
        assert before["stock"] == before["direct"] == before["scope"]
        assert all(before[k] == now[k] for k in ("n", "mode", "stock"))
    for before, now in zip(old["grids"], current["grids"], strict=True):
        assert before["same_index"] and before["same_mask"]
        assert before["matched"] == (not before["different"])
        assert all(before[k] == now[k] for k in before if k not in {"matched", "different"})
        for diff in before["different"].values():
            assert 0 < diff["n"] <= before["trials"]
            assert float.fromhex(diff["stock"]).hex() != float.fromhex(diff["rust"]).hex()
    diffs = [r["different"] for r in old["grids"] if not r["matched"]]
    assert len(diffs) == affected
    assert sum("power" in d for d in diffs) == grids
    assert sum(d.get("power", {}).get("n", 0) for d in diffs) == powers
    assert sum("transit_time" in d for d in diffs) == 9
    assert sum(r["missing"] for r in current["grids"]) == 4


@pytest.mark.parametrize("fault", ["swallowed", "all_reference", "changed_mask", "warning"])
def test_native_admission_requires_equal_results_and_actual_rust_calls(fault):
    _, data = compare("linux")
    if fault == "swallowed":
        data["grids"][7]["different"] = {"depth": {"n": 1}}
    elif fault == "all_reference":
        for mode in ("direct_route", "scope_route"):
            data["curves"][0][mode][0][1] = "astropy"
    elif fault == "changed_mask":
        data["grids"][6]["same_mask"] = False
    else:
        data["warnings"].append(["unexpected", "warning"])
    with pytest.raises(ValueError):
        accepted(data)
