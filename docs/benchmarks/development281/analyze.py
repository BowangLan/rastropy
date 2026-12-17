"""Validate complete jobs and reproduce the predeclared paired intervals."""

import argparse
import json
import re
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

import numpy as np
import report as earlier
from protocol import CASES, HERE, check, prior, require, sha, sources

from docs.benchmarks.development275.schedule import ENV

SCIENCE = "2ceb30c9ac86f3e922efde11aa01d8a9a399767bea41371a4e9eb4db4c1ed629"
KERNEL = "ee1add970a9dd3636aaf215bde46758ab04fa7bd6284ba14fc91fe0ec902e90a"
WRAPPERS = {
    "_flat_models.py": earlier.WRAPPER,
    "_hubble_scales.py": "49a44cb7d12190d9b80ddeca6dac9fcf09a0fec9fa3ad9f5bcaee1faed4e284e",
    "_flat_distance.py": "9e61336f57897932d9e05244ef6e4a32ef6283feabc4028f7a2967bfe8a151df",
    "_lensing_distances.py": "ed7f7fae8da621a3200e29a22bec3624e1d57be08f865ce49364e407503f63d9",
}
TASKS = ("lens", "desi", "sdss", "all")


def validate_plan(task, plan):
    h = plan["host"]
    b = plan["build"]
    expected = sources()
    if h["revision"] == "a502f2a22b5bfbda3292949a73b84b3f7cad1b6a":
        expected["Cargo.lock"] = sha(HERE.parent / "builds/5efe330/Cargo.lock.txt")
    require(plan["task"] == task and plan["sources"] == expected, "task or sources")
    require(
        h["environment"] == ENV
        and h["schedule"] == sha(prior.PREVIOUS / "schedule.py")
        and len(h["cpus"]) == 1
        and type(h["cpus"][0]) is int
        and h["cpus"][0] >= 0
        and re.fullmatch("[a-f0-9]{40}", h["revision"])
        and h["python"] == "3.12.16"
        and h["platform"].startswith("Linux")
        and h["model"],
        "runtime configuration",
    )
    require(
        b["wrappers"] == WRAPPERS
        and b["kernel"] == KERNEL
        and earlier.digest(b["native"])
        and earlier.digest(b["wheel"]),
        "build",
    )


def check_catalog(task, name, row):
    archive = HERE / "science.json"
    require(sha(archive) == SCIENCE, "external recomputation")
    expected = json.loads(archive.read_bytes())[task][name]
    result = row["result"]
    require(
        result["inputs"] == expected["inputs"]
        and result["last"].startswith("FlatLambdaCDM(")
        and len(result["columns"]) == len(expected["columns"])
        and "hubble_distance" in result["keys"],
        "catalog input and final state",
    )
    if task != "sdss":
        require(
            result["keys"][-3:] == ["h", "hubble_distance", "hubble_time"], "lazy property order"
        )
    for array, digest in zip(result["columns"], expected["columns"], strict=True):
        earlier.array(array, [CASES[task][name]])
        require(
            array["writable"] is True and array["strides"] == [8] and array["sha256_c"] == digest,
            "column contents or layout",
        )


def validate(task, job):
    plan = job["plan"]
    validate_plan(task, plan)
    rounds = job["rounds"]
    orders = prior.schedule(task)
    require(len(rounds) == len(orders), "incomplete job")
    first = rounds[0]["entries"]["stock"]
    require(first["versions"] == earlier.VERSIONS, "dependencies")
    for i, (group, order) in enumerate(zip(rounds, orders, strict=True)):
        entries = group["entries"]
        require(
            group["order"] == order and set(entries) == set(order) and group["index"] == i,
            "schedule",
        )
        for arm, entry in entries.items():
            check(entry, plan, arm, i == 0, entries["stock"], first)
    for name, row in first["rows"].items():
        if task == "lens":
            earlier.check_notebook(row)
        else:
            check_catalog(task, name, row)
    if task != "all":
        require(
            all(Counter(p) == Counter(dict.fromkeys(prior.ARMS, 2)) for p in zip(*orders[1:]))
            and Counter(p for row in orders[1:] for p in pairwise(row))
            == Counter(dict.fromkeys(permutations(prior.ARMS, 2), 2)),
            "timing balance",
        )


def read_all(folder=HERE):
    return {task: earlier.read(folder / f"{task}.json") for task in TASKS}


def analyze(jobs):
    require(set(jobs) == set(TASKS), "job inventory")
    for task, job in jobs.items():
        validate(task, job)
    require(len({d["plan"]["host"]["revision"] for d in jobs.values()}) == 1, "different revisions")
    boot = np.random.default_rng(2802026).integers(0, 8, size=(10000, 8))
    rows = []
    for task in TASKS[:-1]:
        for key, n in CASES[task].items():
            row = earlier.summarize(key, jobs[task]["rounds"][1:], boot)
            row.update(task=task, n=n)
            if task == "sdss":
                row["title"] = f"SDSS · {n:,} quasars"
            rows.append(row)
    return rows


def render(jobs, rows):
    revision = jobs["lens"]["plan"]["host"]["revision"]
    lines = [
        "# Cosmological distance measurements",
        "",
        f"Measured [{revision[:7]}](https://github.com/BowangLan/rastropy/commit/{revision}).",
        "Every job used a single logical CPU. All recorded outputs matched",
        "the corresponding Astropy or lenstronomy reference on that host.",
        "The [protocol](METHOD.md) defines the tasks and decision thresholds.",
        "",
        "| Task | CPU | Records |",
        "|---|---|---|",
    ]
    for task in TASKS:
        job = jobs[task]
        total = sum(len(g["entries"]) for g in job["rounds"])
        lines.append(
            f"| {task} | {job['plan']['host']['model']} | [{total} processes]({task}.json) |"
        )
    lines.extend(
        [
            "",
            "## Paired results",
            "",
            "Stock and control are independent reference runs. Previous uses only the",
            "prior accelerators. Current adds the new distance scopes. The 95% intervals",
            "resample complete rounds. Ratios above one favor the denominator.",
            "",
            "| Case | Comparison | Median | 95% interval | Decision |",
            "|---|---|---:|---:|---|",
        ]
    )
    for row in rows:
        for (a, b), pair in zip(earlier.PAIRS, row["pairs"], strict=True):
            lines.append(
                f"| {row['title']} | {a} / {b} | {pair['ratio']:.3f}× | "
                f"{pair['low']:.3f}–{pair['high']:.3f} | {pair['decision']} |"
            )
    lines.extend(
        [
            "",
            "## Process costs",
            "",
            "Wall and CPU times are medians in seconds. RSS is the largest process",
            "high water mark in MiB. It includes earlier work in that process.",
            "",
            "| Case | Arm | Wall | CPU | RSS |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for row in rows:
        for arm in prior.ARMS:
            lines.append(
                f"| {row['title']} | {arm} | {row['seconds'][arm]:.6f} | "
                f"{row['cpu'][arm]:.6f} | {row['rss'][arm]:.1f} |"
            )
    lines.extend(
        [
            "",
            "## Notebook phases",
            "",
            "Times are medians in seconds. Individual phase medians need not sum to the total.",
            "",
            "| Arm | Scopes and mocks | Sampling | Rendering and exit |",
            "|---|---:|---:|---:|",
        ]
    )
    for arm, (a, b, c) in rows[0]["phases"].items():
        lines.append(f"| {arm} | {a:.4f} | {b:.4f} | {c:.4f} |")
    lines.extend(
        [
            "",
            "## Alternative vector calls",
            "",
            "Each number is the median of 32 measurements following the corresponding",
            "scalar cases. DESI computes only the three columns. SDSS reuses an",
            "already constructed grid. These measurements have no timing decision.",
            "",
            "| Case | Vector time (ms) |",
            "|---|---:|",
        ]
    )
    for row in rows[1:]:
        lines.append(f"| {row['title']} | {row['numpy_ms']:.4f} |")
    lines.extend(
        [
            "",
            "[Separate calculations](science.json) agreed on every catalog column,",
            "including the full untimed comparison of all 215,280 DESI samples.",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=HERE)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    jobs = read_all(args.folder)
    rows = analyze(jobs)
    print(
        prior.canonical(rows).decode() if args.json else render(jobs, rows),
        end="\n" if args.json else "",
    )
