"""Verify the measured archive against its public logs, tables and chart."""

import json
import re
from copy import deepcopy

from design import HERE, PREVIOUS, canonical, require, sha
from report import analyze, collect, decision, render, validate

REVISION = "1829c0e35a4ef49107c7edc07e9f2740311b202b"
PUBLIC = {
    "lens": "e0c00f18ec17058b7f07910255f3bcbcc2a0a47b3d44327155701a698db49534",
    "desi": "0ee447c51579fb546fe3ac872d98a19802488c044509a234c5031760974de566",
    "all": "8624d91ce9c03356684e9c9608fe329fcc997e086f236aa78e25095256266fe2",
}


def mutations():
    first = ("rounds", 0, "entries")
    last = ("rounds", 8, "entries")
    notebook = ("rows", "notebook")
    result = (*notebook, "result")
    yield "lens", ("plan", "host", "environment", "OMP_NUM_THREADS"), "4"
    yield "desi", ("plan", "build", "kernel"), "0" * 64
    yield "lens", ("plan", "host", "cpus"), [0, 1]
    yield "desi", ("rounds", 5, "index"), 6
    yield "lens", ("rounds", 3, "order", 0), "other"
    yield "lens", (*first, "stock", "versions", "lenstronomy"), "1.14.1"
    yield "desi", (*first, "control", "input"), "0" * 64
    yield "all", (*first, "current", "native"), None
    yield "desi", (*last, "previous", "wrapper"), None
    yield "lens", (*first, "current", *notebook, "trace", "count"), 1
    yield "lens", (*first, "control", *notebook, "trace", "digest"), "0" * 64
    yield "lens", (*last, "stock", *result, "chain", "shape"), [100, 100]
    yield "lens", (*last, "current", *result, "logp", "sha256_c"), "0" * 64
    yield "lens", (*last, "previous", *result, "pixels", "shape"), [2]
    yield "lens", (*last, "previous", *result, "rng", 1, "sha256_c"), "0" * 64
    yield "lens", (*last, "previous", *notebook, "prior", "restored"), False
    yield "lens", (*last, "current", *notebook, "grid", "fallbacks"), 1
    yield "lens", (*last, "current", *notebook, "phases", 0), 0
    yield "lens", (*last, "current", *notebook, "calls"), {"rust:flat model": 17939}
    yield "desi", (*last, "control", "rows", "medium", "cpu_ns"), -1
    yield "desi", (*last, "stock", "rows", "super", "wall_ns"), False
    yield "desi", (*last, "current", "rows", "large", "numpy_ns"), 0
    yield "desi", (*last, "previous", "rows", "super", "rss_kib"), 1
    yield "desi", (*last, "stock", "rows", "medium", "result", "warnings"), [["unexpected"]]
    yield "desi", (*first, "current", "rows", "super", "calls"), {}
    yield "all", (*first, "current", "rows", "complete", "result", "quantiles", 1), "0x0p+0"


def reject(task, record):
    try:
        validate(task, record)
    except ValueError:
        return
    raise AssertionError("invalid data accepted")


def negatives(jobs):
    for task, job in jobs.items():
        reject(task, dict(job, rounds=job["rounds"][:-1]))
    for count, (task, path, replacement) in enumerate(mutations(), 1):
        record = deepcopy(jobs[task])
        obj = record
        for key in path[:-1]:
            obj = obj[key]
        require(obj[path[-1]] != replacement, "ineffective mutation")
        obj[path[-1]] = replacement
        reject(task, record)
    # Changing both copies evades within-job equality but must fail the
    # independent scalar calculation.
    record = deepcopy(jobs["all"])
    for entry in record["rounds"][0]["entries"].values():
        entry["rows"]["complete"]["result"]["matter"]["sha256_c"] = "0" * 64
    reject("all", record)
    return count + len(jobs) + 1


def boundaries():
    for median, low, high, expected in (
        (1.05, 1.02, 1.1, "Inconclusive"),
        (1.06, 1, 1.1, "Inconclusive"),
        (1.06, 1.01, 1.1, "Gain"),
        (1 / 1.05, 0.9, 0.99, "Inconclusive"),
        (0.92, 0.9, 1, "Inconclusive"),
        (0.92, 0.9, 0.99, "Regression"),
        (102, 99.9999, 105, "Gain"),
        (102, 100, 105, "At least 100×"),
    ):
        pair = dict(ratio=median, low=low, high=high)
        require(decision(pair, True) == expected, "decision boundary")
        require(decision(pair, False) == "Inconclusive", "unstable control")


def main():
    jobs = collect(HERE)
    for task, expected in PUBLIC.items():
        require(sha(HERE / f"{task}.json") == expected, "job log SHA-256")
        require(jobs[task]["plan"]["host"]["revision"] == REVISION, "measured release")
    rows = analyze(jobs)
    # Host independence is an observation about these two jobs. It is
    # not a general requirement for a fresh replay on another machine.
    archive = PREVIOUS / "plan.json"
    require(
        sha(archive) == "396cfc37e79a1dee6fb98514fde78f0ab7481d2962b42566e31d7c0c301be45d",
        "earlier lensing plan",
    )
    old = json.loads(archive.read_bytes())["stock"]
    stock = jobs["lens"]["rounds"][0]["entries"]["stock"]
    notebook = stock["rows"]["notebook"]
    require(
        old["notebook"] == stock["input"]
        and old["observed"] == notebook["result"]
        and old["grids"] == notebook["trace"],
        "recorded observations across hosts",
    )
    chart = (HERE / "results.html").read_text()
    (data,) = re.findall(r'<script id="records" type="application/json">(.+?)</script>', chart)
    require(data.encode() == canonical(rows), "chart values")
    require(render(jobs, rows) == (HERE / "REPORT.md").read_text(), "report values")
    boundaries()
    count = negatives(jobs)
    print(f"Verified 74 processes, 16 comparisons and {count} rejected archives")


if __name__ == "__main__":
    main()
