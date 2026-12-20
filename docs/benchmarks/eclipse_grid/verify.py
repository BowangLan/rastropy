"""Offline replay of the admission, tie, source, output and control checks."""

import json
import re
import sys
from statistics import median

import numpy as np

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import (
    ARMS,
    CASES,
    FILES,
    HERE,
    SCIENCE,
    SEED,
    canonical,
    digest,
    original,
    verify,
)
from docs.benchmarks.eclipse_grid.worker import prepare, snapshot
from docs.benchmarks.record_checks import git_sources, paired

REVISION = "5c9ea38c43950aa35258e0805f3d4e0bc662f3b7"
RUN = 50654135566
JOBS = {"short": 156302087177, "long": 156302087189, "j1637": 156302087042}
PROJECT = "https://github.com/BowangLan/rastropy"
HASHES = {
    "short": "52a30fd2c7364b94f44ef14e58d85ab71fe8c4bec202954b096f6f8bf37c3e8f",
    "long": "99d04defe84578a84dda6ac7ff0439e785b934eb7b1e3979984b3697aac9a360",
    "j1637": "41e5f45ba5c56759d142d36a77b988450816a4376122c12cee22d08f2f3d132d",
}


def verify_git():
    names = (HERE / "sources.txt").read_text().splitlines()
    files = git_sources(REVISION, FILES, names)
    for name in FILES:
        if name.startswith("docs/") and not name.endswith("METHOD.md"):
            require(sha(ROOT / name) == files[name], name)
    return {"files": len(files), "combined": digest(canonical(files))}


def check_result(case, d):
    verify(d)
    require(d["case"] == case and case in JOBS, "case")
    require(d["job"] == str(RUN) and d["attempt"] == "1", "run")
    h = d["host"]
    require(h["revision"] == REVISION and h["environment"] == ENV, "host")
    require(len(h["cpus"]) == 1 and h["python"] == "3.12.16", "pin")
    require(h["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule")
    require(d["build"]["opt_level"] == "3" and d["build"]["kernel_threads"] == 1, "release")
    require(not d["build"]["debug_assertions"], "debug")
    require(set(d["binaries"]) == {"wheel", "native"}, "binaries")
    for key in (*d["binaries"].values(), *d["stack"]["modules"].values()):
        require(re.fullmatch(r"[a-f0-9]{64}", key), "digest")
    item = d["science"]
    ref = original(case)
    n, m, _ = CASES[case]
    layouts = {k: [[m], [8], "<f8", 1287, "NoneType"] for k in SCIENCE}
    layouts["mask"] = [[n], [1], "|b1", 1287, "NoneType"]
    require(item["layouts"] == layouts, "output layout")
    require(
        item["inside"] == ref["in_window"] and item["true"] == ref.get("true_in_window"), "inliers"
    )
    require(item["ties"][0]["days"] == ref["best_days"], "first period")
    require(item["ties"][0]["steps"] == ref["frequency_error_steps"], "first offset")
    require(
        item["widths"] == ref["durations_days"] and item["df"] == ref["spacing_per_day"], "grid"
    )
    require(item["sha256"]["power"] == item["sha256"]["log_likelihood"], "likelihood")
    require(item["peak"] > 0 and np.isfinite(item["peak"]), "power")
    for key in item["sha256"].values():
        require(re.fullmatch(r"[a-f0-9]{64}", key), "output digest")
    # Different machines can differ in their math libraries. Keep any
    # cross-machine discrepancies separate from within-job exactness.
    return [k for k, v in item["sha256"].items() if ref["sha256"][k] != v]


def reconstruct(case, item):
    inputs = prepare(case)
    _, t, flux, periods, durations, df, truth, _ = inputs
    require(item["state"] == digest(canonical(snapshot(*inputs[:5])[0])), "inputs and model")
    require(item["input_sha256"] == digest(np.stack([t, flux])), "light curve")
    require(item["truth"] == truth and item["baseline_days"] == float(np.ptp(t)), "reference")
    require(item["df"] == df and item["widths"] == durations.tolist(), "duration grid")
    require(item["sha256"]["period"] == digest(periods), "period grid")
    ids = [row["index"] for row in item["ties"]]
    require(ids == sorted(set(ids)), "tie order")
    for row in item["ties"]:
        period = float(periods[row["index"]])
        require(
            row["days"] == period and row["steps"] == abs(1 / period - 1 / truth) / df, "offset"
        )


def analyze(doc):
    rows = [{v["arm"]: v for v in row["visits"]} for row in doc["rounds"][1:]]
    peaks = {a: [r[a]["peak_kib"] / 1024 for r in rows] for a in ARMS}
    return dict(
        wall=paired(rows, SEED, ARMS, "wall"),
        cpu=paired(rows, SEED, ARMS, "cpu"),
        peak={a: (median(v), max(v)) for a, v in peaks.items()},
    )


def read(case):
    raw = (HERE / f"{case}.json").read_bytes()
    require(digest(raw) == HASHES[case], "hosted record")
    doc = json.loads(raw)
    require(raw == canonical(doc) + b"\n", "record encoding")
    check_result(case, doc)
    return doc


def check(cases, *, git):
    identity = verify_git() if git else None
    for case in cases:
        doc = read(case)
        if git:
            require(doc["sources"] == identity, "source mismatch")
        reconstruct(case, doc["science"])
        print(
            case,
            "historical differences",
            check_result(case, doc),
            "wall",
            analyze(doc)["wall"]["decision"],
        )


if __name__ == "__main__":
    args = [arg for arg in sys.argv[1:] if arg != "--git"]
    check(args or JOBS, git="--git" in sys.argv)
