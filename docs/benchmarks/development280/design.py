"""Frozen inputs, schedule and validation shared by runners and archive checks."""

import json
from pathlib import Path

from docs.benchmarks.development264.lensing.replay import NOTEBOOK
from docs.benchmarks.development275.schedule import ROOT, orders, require, sha

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "development275"
DESI = "a0ec1857d1c69fb0b8011862dcf6ed3a6a0b587de54e86d71d92e9c8e42b7142"
DRAWS = "a3ac83fcc1bf3161c6993e3a6dfaa56bd933fd78f26fd60ba22ee47052d12c35"
N = 215280
CASES = {
    "lens": {"notebook": 17940},
    "desi": {"medium": 256, "large": 2048, "super": 16384},
    "all": {"complete": N},
}
ARMS = ("stock", "control", "previous", "current")
ROUTED = ARMS[2:]


def schedule(task):
    if task == "all":
        return [["stock", "current"]]
    return [list(ARMS), *orders(ARMS, 2)]


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sources():
    paths = (
        HERE / "design.py",
        HERE / "run.py",
        HERE / "worker.py",
        HERE / "measure.sh",
        PREVIOUS / "schedule.py",
        PREVIOUS / "consumer/pyproject.toml",
        PREVIOUS / "consumer/uv.lock",
        PREVIOUS / "consumer/chain.py",
        HERE.parent / "development264/lensing/replay.py",
        ROOT / "Cargo.lock",
    )
    return {str(p.relative_to(ROOT)): sha(p) for p in paths}


def check(entry, plan, arm, gate, stock, first):
    task = plan["task"]
    require(
        entry["arm"] == arm
        and entry["gate"] is gate
        and entry["task"] == task
        and entry["cpus"] == plan["host"]["cpus"]
        and entry["native"] == (plan["build"]["native"] if arm in ROUTED else None)
        and entry["wrapper"] == (plan["build"]["wrapper"] if arm in ROUTED else None)
        and entry["input"] == (NOTEBOOK if task == "lens" else DRAWS)
        and entry["versions"] == first["versions"]
        and set(entry["rows"]) == set(CASES[task]),
        "process identity or inputs",
    )
    for name, n in CASES[task].items():
        row = entry["rows"][name]
        for field in ("wall_ns", "cpu_ns", "rss_kib"):
            require(type(row[field]) is int and row[field] > 0, field)
        require(
            row["result"] == stock["rows"][name]["result"] == first["rows"][name]["result"],
            f"{arm} {name} changed observations",
        )
        expected = {}
        if gate and arm == "current":
            expected = {"astropy:first model": 1, "rust:flat model": n - 1}
        require(row["calls"] == expected, f"{arm} {name} model dispatch")
        prior = row["prior"]
        if arm == "previous":
            require(
                prior == dict(searches=1, hits=n - 1, fallbacks=0, restored=True, active=False),
                "previous model count",
            )
        else:
            require(prior is None, "unexpected unit reuse scope")
        if task == "lens":
            require(sum(row["phases"]) == row["wall_ns"] and min(row["phases"]) > 0, "phases")
            grids = row["grid"]
            expected = dict(hits=n - 1, fallbacks=0, restored=True) if arm in ROUTED else None
            require(grids == expected, "interpolation routing")
            if gate:
                require(
                    row["trace"] == first["rows"][name]["trace"] and row["trace"]["count"] == n - 1,
                    "model and grid trace",
                )
            else:
                require(row["trace"] == {}, "unexpected grid tracing")
        else:
            require(row["result"]["draws"] == n and row["numpy_ns"] > 0, "survey calculation")
