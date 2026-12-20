"""Predeclared grids, matched visits and acceptance conditions for the full BLS trials."""

import hashlib
import json
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, orders, require, sha

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "keller-bls"
ARMS = ("stock", "control", "rust", "repeat")
REFERENCE = ("stock", "control")
SCIENCE = (
    "period",
    "power",
    "depth",
    "depth_err",
    "duration",
    "transit_time",
    "depth_snr",
    "log_likelihood",
)
# Observations, periods, durations. Smoke measures no performance.
CASES = {
    "short": (300, 1_095_001, 8),
    "long": (300, 6_570_001, 13),
    "j1637": (837, 6_535_967, 13),
    "smoke": (300, 108_001, 13),
}
SEED = 3802026
FILES = (
    "Cargo.lock",
    "Cargo.toml",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
    ".github/workflows/eclipse-grid.yml",
    "benchmarks/__init__.py",
    "benchmarks/keller_bls.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/keller-bls/j1637.csv",
    *(f"docs/benchmarks/keller-bls/astropy-{case}.json" for case in CASES if case != "smoke"),
    *(
        f"docs/benchmarks/eclipse_grid/{name}"
        for name in ("METHOD.md", "measure.sh", "study.py", "run.py", "worker.py", "sources.txt")
    ),
)


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def canonical(obj):
    return json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def sources():
    names = (HERE / "sources.txt").read_text().splitlines()
    require(names == sorted(set(names)), "file list")
    hashes = {name: sha(ROOT / name) for name in (*FILES, *names)}
    return dict(files=len(hashes), combined=digest(canonical(hashes)))


def plan(case):
    require(case in CASES, "study case")
    if case == "smoke":
        return [list(ARMS)]
    entries = orders(ARMS, 2)
    for offset in (0, 4):
        block = entries[offset : offset + 4]
        require(all(Counter(x) == Counter(ARMS) for x in zip(*block, strict=True)), "positions")
        require(
            Counter(p for row in block for p in pairwise(row)) == Counter(permutations(ARMS, 2)),
            "adjacent visits",
        )
    return [list(ARMS), *entries]


def original(case):
    return json.loads((OLD / f"astropy-{case}.json").read_bytes())


def verify_outcome(case, record):
    observations, n, width = CASES[case]
    require(record["sizes"] == [observations, n, width], "grid size")
    require(record["objective"] == "likelihood" and record["oversample"] == 10, "search method")
    require(set(record["sha256"]) == {*SCIENCE, "mask"}, "output hashes")
    require(record["winner"] == record["ties"][0]["index"], "first maximum")
    require(0 <= record["winner"] < n and all(t["index"] < n for t in record["ties"]), "indices")
    require(record["ties"][0]["mask"] == record["sha256"]["mask"], "first mask")
    require(record["recovered"] is (record["ties"][0]["steps"] <= 1), "recovery convention")
    if case == "smoke":
        return
    first = original(case)
    require(record["input_sha256"] == first["input_sha256"], "time and value identity")
    require(record["winner"] == first["best_index"], "original first maximum")
    require(record["sha256"]["period"] == first["sha256"]["period"], "period grid")
    require(record["sha256"]["mask"] == first["sha256"]["mask"], "winning mask")
    require(record["recovered"] == first["recovered"], "original classification")
    if case == "j1637":
        require([v["index"] for v in record["ties"]] == [974220, 974221], "both observed maxima")
        require(record["ties"][1]["steps"] <= 1 and not record["recovered"], "order matters")
        require(
            len({t["mask"] for t in record["ties"]}) == 1 and record["inside"] == 15,
            "tied membership",
        )
    else:
        require(record["true"] == record["inside"] == first["injected_points"], "injected points")


def verify_visit(record, arm, outcome, i):
    require(
        set(record) == {"pid", "wall", "cpu", "peak_kib", "route", "outcome", "arm", "index"},
        "sample schema",
    )
    require(record["arm"] == arm and record["index"] == i, "visit order")
    for k in ("pid", "wall", "cpu", "peak_kib"):
        require(type(record[k]) is int and record[k] > 0, k)
    require(record["route"] == ([0, 0, 0] if arm in REFERENCE else [1, 0, 1]), "dispatch")
    require(record["outcome"] == digest(canonical(outcome)), "changed result, state or warning")


def verify(doc):
    case = doc["case"]
    schedule = plan(case)
    verify_outcome(case, doc["science"])
    require(len(doc["rounds"]) == len(schedule), "truncated rounds")
    pids = set()
    for i, (entry, order) in enumerate(zip(doc["rounds"], schedule, strict=True)):
        require(entry["warmup"] is (i == 0), "warmup")
        for arm, row in zip(order, entry["visits"], strict=True):
            verify_visit(row, arm, doc["science"], i)
            pids.add(row["pid"])
    require(len(pids) == len(schedule) * len(ARMS), "process reuse")
    require(doc["stack"]["versions"] == ["3.12.16", "7.2.4", "2.5.5"], "software")
    require(doc["build"]["profile"] == "release" and not doc["build"]["fast_math"], "build")
    require(doc["complete"] is True, "completion")
