"""Check the published jobs, upstream reference observations and reported values."""

import re
from copy import deepcopy

from analyze import TASKS, analyze, earlier, read_all, render, validate
from protocol import HERE, prior, require, sha

REVISION = "a502f2a22b5bfbda3292949a73b84b3f7cad1b6a"
PUBLIC = {
    "lens": "e47b9b4622c28d3b4b0704713c0d2d66823d728f835ca5ddc52c770b526886bf",
    "desi": "2f28d27840f4084a47bea16257f37550994b540c660455afa6e6d157791bb9dc",
    "sdss": "d6abc6cddb45312a2eadf6d8a625ff87c977bc93ae8d5072253a415b04ddd2fd",
    "all": "cb80b30b58214be9b0777def9020f20ff5a1aba95c8bfd29d69a521657214da0",
}


def mutations():
    first = ("rounds", 0, "entries")
    last = ("rounds", 8, "entries")
    notebook = ("rows", "notebook")
    outputs = (*notebook, "result")
    big = ("rows", "super")
    yield "sdss", ("plan", "host", "environment", "MKL_NUM_THREADS"), "8"
    yield "sdss", ("plan", "host", "cpus"), [0, 2]
    yield "lens", ("plan", "build", "kernel"), "1" * 64
    yield "desi", ("plan", "build", "wrappers", "_hubble_scales.py"), "2" * 64
    yield "sdss", ("plan", "build", "wrappers", "_lensing_distances.py"), "3" * 64
    yield "all", ("plan", "host", "python"), "3.11"
    yield "lens", ("rounds", 5, "index"), 1
    yield "desi", ("rounds", 1, "order", 0), "invalid"
    yield "sdss", (*first, "current", "native"), None
    yield "all", (*first, "stock", "input"), "4" * 64
    yield "lens", (*first, "current", "versions", "scipy"), "1.13.0"
    yield "sdss", (*last, "stock", *big, "calls"), {"bad": 1}
    yield "lens", (*first, "current", *notebook, "trace", "digest"), "5" * 64
    yield (
        "lens",
        (
            *first,
            "current",
            *notebook,
            "calls",
            "lenstronomy.CosmoInterp.angular_diameter_distance:rust:",
        ),
        1,
    )
    yield "lens", (*last, "current", *notebook, "grid", "fallbacks"), 1
    yield "lens", (*last, "previous", *notebook, "phases", 0), 0
    yield "lens", (*last, "current", *outputs, "pixels", "sha256_c"), "6" * 64
    yield "lens", (*last, "current", *outputs, "chain", "shape"), [10000, 1]
    yield "lens", (*last, "stock", *outputs, "logp", "sha256_c"), "7" * 64
    yield "lens", (*last, "previous", *outputs, "rng", 1, "sha256_c"), "8" * 64
    yield "lens", (*last, "control", *outputs, "warnings"), [["new warning"]]
    yield "sdss", (*first, "current", *big, "calls"), {}
    yield "sdss", (*first, "previous", *big, "grid", "hits"), 0
    yield "sdss", (*last, "stock", *big, "result", "columns", 1, "sha256_c"), "9" * 64
    yield "sdss", (*last, "previous", *big, "wall_ns"), True
    yield "sdss", (*last, "stock", *big, "numpy_ns"), 0
    yield "desi", (*last, "control", *big, "cpu_ns"), -1
    yield "desi", (*last, "control", *big, "rss_kib"), 1
    yield "desi", (*last, "current", *big, "restored"), False
    yield "desi", (*first, "current", *big, "calls", "cosmology.FLRW.h:rust:"), 0
    yield "desi", (*first, "stock", *big, "result", "keys", -1), "other"
    yield "all", (*first, "current", "rows", "complete", "result", "columns", 2, "writable"), False


def reject(task, job):
    try:
        validate(task, job)
    except ValueError:
        return
    raise AssertionError("invalid job passed")


def negatives(jobs):
    for task in TASKS:
        reject(task, dict(jobs[task], rounds=jobs[task]["rounds"][:-1]))
    for n, (task, path, value) in enumerate(mutations(), 1):
        job = deepcopy(jobs[task])
        entry = job
        for k in path[:-1]:
            entry = entry[k]
        require(entry[path[-1]] != value, "ineffective test")
        entry[path[-1]] = value
        reject(task, job)
    # Force within-round agreement on the wrong result.
    for task, key in (("all", "complete"), ("sdss", "super")):
        job = deepcopy(jobs[task])
        for group in job["rounds"]:
            for entry in group["entries"].values():
                entry["rows"][key]["result"]["columns"][0]["sha256_c"] = "0" * 64
        reject(task, job)
    return n + len(TASKS) + 2


def verify():
    jobs = read_all()
    for task, job in jobs.items():
        require(sha(HERE / f"{task}.json") == PUBLIC[task], "public measurement checksum")
        require(job["plan"]["host"]["revision"] == REVISION, "measured commit")
    rows = analyze(jobs)
    for task in ("sdss", "desi"):
        require(len(jobs[task]["rounds"]) == 9, "rounds")
    original = earlier.read(prior.HERE / "lens.json")
    before = original["rounds"][0]["entries"]["stock"]["rows"]["notebook"]
    after = jobs["lens"]["rounds"][0]["entries"]["stock"]["rows"]["notebook"]
    require(before["trace"] == after["trace"], "earlier grid trace")
    # The two stock hosts have different log-probability bytes. Only that
    # digest differs. Each host still requires exact within-host equality.
    left, right = (deepcopy(row["result"]) for row in (before, after))
    require(left["logp"].pop("sha256_c") != right["logp"].pop("sha256_c"), "stock difference")
    require(left == right, "unexpected additional cross-host difference")
    require(render(jobs, rows) == (HERE / "REPORT.md").read_text(), "report")
    chart = (HERE / "results.html").read_text()
    (data,) = re.findall(r'<script id="records" type="application/json">(.+?)</script>', chart)
    require(prior.canonical(rows) == data.encode(), "plot inputs")
    n = negatives(jobs)
    print(f"Verified 110 processes, 28 paired comparisons and {n} rejected archives")


if __name__ == "__main__":
    verify()
