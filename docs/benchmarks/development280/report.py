"""Revalidate all observations before computing paired timing intervals."""

import argparse
import json
import re
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

import numpy as np
from design import ARMS, CASES, HERE, PREVIOUS, canonical, check, require, schedule, sha, sources

from docs.benchmarks.development275.schedule import ENV

KERNEL = "4a8cf1bfc074fabf4693a4644959f956ebb440625582b341f2d8c8bdd164b5bb"
WRAPPER = "45185489b6591f742ac26e7e84c5ab7d72d3b362fe189a91bb11a52e4a110ed7"
SCIENCE = "e38ebfe6a234d178d9c624c3109c6d7f7852f2d78e30e06bb6c8b1ddd1dd18d9"
VERSIONS = {
    "astropy": "7.2.4",
    "corner": "2.2.3",
    "emcee": "3.1.6",
    "hierarc": "1.1.2",
    "lenstronomy": "1.14.0",
    "matplotlib": "3.10.9",
    "numba": "0.68.1",
    "numpy": "2.4.6",
    "pandas": "3.1.2",
    "scipy": "1.17.1",
}
PAIRS = (("stock", "current"), ("stock", "previous"), ("previous", "current"), ("stock", "control"))
TITLES = {
    "notebook": "Three lenses · Full notebook",
    "medium": "DESI · 256 models",
    "large": "DESI · 2,048 models",
    "super": "DESI · 16,384 models",
}


def positive(x):
    return type(x) is int and x > 0


def digest(x):
    return isinstance(x, str) and re.fullmatch("[a-f0-9]{64}", x)


def audit_plan(task, plan):
    host = plan["host"]
    build = plan["build"]
    expected = sources()
    if host["revision"] == "1829c0e35a4ef49107c7edc07e9f2740311b202b":
        expected["Cargo.lock"] = sha(HERE.parent / "builds/5efe330/Cargo.lock.txt")
    require(plan["task"] == task and plan["sources"] == expected, "source or task")
    require(
        host["environment"] == ENV
        and host["schedule"] == sha(PREVIOUS / "schedule.py")
        and len(host["cpus"]) == 1
        and type(host["cpus"][0]) is int
        and host["cpus"][0] >= 0
        and re.fullmatch("[0-9a-f]{40}", host["revision"])
        and host["platform"].startswith("Linux")
        and host["model"]
        and host["python"] == "3.12.16",
        "runtime identity",
    )
    require(
        build["kernel"] == KERNEL
        and build["wrapper"] == WRAPPER
        and digest(build["wheel"])
        and digest(build["native"]),
        "build",
    )


def array(value, shape, dtype="<f8"):
    require(
        value["shape"] == shape and value["dtype"] == dtype and digest(value["sha256_c"]),
        "array identity",
    )


def check_notebook(row):
    result = row["result"]
    require(
        result["failure"] is None
        and result["outputs_present"] == ["log_prob_cosmo", "mcmc_samples"]
        and len(result["mock"]) == 3
        and len(result["labels"]) == 2
        and result["figures"] == [1]
        and digest(row["trace"]["digest"]),
        "notebook result",
    )
    for lens in result["mock"]:
        for key in ("dd_samples", "ddt_samples"):
            array(lens[key], [10000])
    array(result["pixels"], [550, 550, 4], "|u1")
    array(result["chain"], [10000, 2])
    array(result["logp"], [10000])


def check_survey(name, row):
    path = HERE / "chain-science.json"
    require(sha(path) == SCIENCE, "independent check changed")
    controls = json.loads(path.read_bytes())[name]
    result = row["result"]
    for field, expected in controls.items():
        value = result[field]
        if field in ("critical", "matter"):
            array(value, [controls["draws"]])
            require(value["strides"] == [8] and value["writable"] is True, "column layout")
            value = value["sha256_c"]
        require(value == expected, f"independent check {name} {field}")
    require(
        result["last"].startswith("FlatLambdaCDM(")
        and "critical_density0" in result["last_keys"]
        and result["warnings"] == [],
        "survey result",
    )


def validate(task, record):
    plan = record["plan"]
    audit_plan(task, plan)
    rounds = record["rounds"]
    orders = schedule(task)
    require(len(rounds) == len(orders), "incomplete job")
    first = rounds[0]["entries"]["stock"]
    require(first["versions"] == VERSIONS, "runtime versions")
    for i, (group, order) in enumerate(zip(rounds, orders, strict=True)):
        entries = group["entries"]
        require(
            group["order"] == order and set(entries) == set(order) and group["index"] == i,
            "schedule",
        )
        for arm, entry in entries.items():
            check(entry, plan, arm, i == 0, entries["stock"], first)
            rss = []
            for key in CASES[task]:
                row = entry["rows"][key]
                rss.append(row["rss_kib"])
                if task == "lens":
                    require(
                        len(row["phases"]) == 3 and all(map(positive, row["phases"])),
                        "phase clocks",
                    )
                else:
                    require(positive(row["numpy_ns"]), "array time")
            require(sorted(rss) == rss, "process high water marks")
    for name, row in first["rows"].items():
        if task == "lens":
            check_notebook(row)
        else:
            check_survey(name, row)
    if task != "all":
        require(
            all(Counter(p) == Counter(dict.fromkeys(ARMS, 2)) for p in zip(*orders[1:]))
            and Counter(p for row in orders[1:] for p in pairwise(row))
            == Counter(dict.fromkeys(permutations(ARMS, 2), 2)),
            "position or adjacency imbalance",
        )


def ratio(a, b, boot):
    paired = np.asarray(a) / b
    low, high = np.percentile(np.median(paired[boot], axis=1), [2.5, 97.5])
    return dict(ratio=float(np.median(paired)), low=float(low), high=float(high))


def decision(pair, stable):
    if stable:
        if pair["low"] >= 100:
            return "At least 100×"
        if pair["ratio"] > 1.05 and pair["low"] > 1:
            return "Gain"
        if pair["ratio"] < 1 / 1.05 and pair["high"] < 1:
            return "Regression"
    return "Inconclusive"


def summarize(name, groups, boot):
    samples = {a: [g["entries"][a]["rows"][name] for g in groups] for a in ARMS}
    wall = {a: [s["wall_ns"] for s in records] for a, records in samples.items()}
    pairs = [ratio(wall[a], wall[b], boot) for a, b in PAIRS]
    control = pairs[-1]
    stable = control["low"] >= 0.95 and control["high"] <= 1.05
    control["decision"] = "Stable" if stable else "Unstable"
    for p in pairs[:-1]:
        p["decision"] = decision(p, stable)
    row = dict(
        name=name,
        title=TITLES[name],
        pairs=pairs,
        stable=stable,
        seconds={a: float(np.median(wall[a]) / 1e9) for a in ARMS},
        cpu={a: float(np.median([s["cpu_ns"] for s in samples[a]]) / 1e9) for a in ARMS},
        rss={a: max(s["rss_kib"] for s in samples[a]) / 1024 for a in ARMS},
    )
    if name == "notebook":
        row["phases"] = {
            a: (np.median([x["phases"] for x in samples[a]], axis=0) / 1e9).tolist() for a in ARMS
        }
    else:
        row["numpy_ms"] = float(
            np.median([x["numpy_ns"] for group in samples.values() for x in group]) / 1e6
        )
    return row


def read(path):
    raw = path.read_bytes()
    record = json.loads(raw)
    require(raw == canonical(record) + b"\n", "archive encoding")
    return record


def collect(folder):
    return {task: read(folder / f"{task}.json") for task in CASES}


def analyze(jobs):
    require(set(jobs) == set(CASES), "missing jobs")
    for task, data in jobs.items():
        validate(task, data)
    require(len({x["plan"]["host"]["revision"] for x in jobs.values()}) == 1, "multiple revisions")
    boot = np.random.default_rng(2802026).integers(0, 8, size=(10000, 8))
    return [
        summarize(name, jobs[task]["rounds"][1:], boot)
        for task in ("lens", "desi")
        for name in CASES[task]
    ]


def render(jobs, rows):
    rev = jobs["lens"]["plan"]["host"]["revision"]
    lines = [
        "# Cosmological model construction",
        "",
        f"Measured [{rev[:7]}](https://github.com/BowangLan/rastropy/commit/{rev}). "
        "Each job used one logical CPU. The [method](METHOD.md) defines",
        "the tasks, timed regions, controls and decision thresholds.",
        "",
        "| Job | CPU model | Records |",
        "|---|---|---|",
    ]
    for task, data in jobs.items():
        link = f"{task}.json"
        count = sum(len(g["entries"]) for g in data["rounds"])
        lines.append(f"| {task} | {data['plan']['host']['model']} | [{count} processes]({link}) |")
    lines += [
        "",
        "## Paired comparisons",
        "",
        "Eight measured rounds follow the unscored correctness round. Ratios above",
        "one favor the denominator. Each 95% interval resamples complete rounds.",
        "Stock and control both use unmodified Astropy. Previous reuses CGS units.",
        "Current accelerates construction. Both scoped notebook arms also batch",
        "the distance integrals inside lenstronomy.",
        "",
        "| Case | Comparison | Median | 95% interval | Decision |",
        "|---|---|---:|---:|---|",
    ]
    for row in rows:
        for (a, b), p in zip(PAIRS, row["pairs"], strict=True):
            lines.append(
                f"| {row['name']} | {a} / {b} | {p['ratio']:.3f}× | "
                f"{p['low']:.3f}–{p['high']:.3f} | {p['decision']} |"
            )
    lines += [
        "",
        "## Process costs",
        "",
        "Wall and process CPU times are medians in seconds. RSS is the largest",
        "process high water mark during the measured rounds, in MiB. Later DESI",
        "cases include the high water marks from earlier cases. Process peaks",
        "do not isolate the incremental cost of model construction.",
        "",
        "| Case | Arm | Wall | CPU | RSS |",
        "|---|---|---:|---:|---:|",
    ]
    for row in rows:
        for a in ARMS:
            lines.append(
                f"| {row['name']} | {a} | {row['seconds'][a]:.6f} | "
                f"{row['cpu'][a]:.6f} | {row['rss'][a]:.1f} |"
            )
    lines += [
        "",
        "## Lensing phases",
        "",
        "Median phase times in seconds need not sum to the total median.",
        "",
        "| Arm | Mock lenses | Posterior sampling | Figure and scope exit |",
        "|---|---:|---:|---:|",
    ]
    for arm, (x, y, z) in rows[0]["phases"].items():
        lines.append(f"| {arm} | {x:.4f} | {y:.4f} | {z:.4f} |")
    observed = jobs["lens"]["rounds"][0]["entries"]["stock"]["rows"]["notebook"]
    lines += [
        "",
        f"All four correctness runs agreed on {observed['trace']['count']:,} models and grids.",
        "All notebook runs agreed on the recorded observations, including the",
        "10,000 × 2 posterior, log probabilities and image.",
        "",
        "## DESI chain",
        "",
        "All density columns and weighted quantiles matched both Astropy and",
        "the [scalar recomputation](chain-science.json). The NumPy column gives",
        "the median of 32 additional vectorized calculations per timed prefix,",
        "in milliseconds. These skip the cosmology objects and run immediately",
        "after the corresponding task. They serve as algorithmic context only.",
        "The complete chain was checked once per implementation with dispatch",
        "observation and has no timing decision.",
        "",
        "| Case | Rows | Weight | NumPy ms | Median matter density (g/cm³) |",
        "|---|---:|---:|---:|---:|",
    ]
    ms = {r["name"]: f"{r['numpy_ms']:.4f}" for r in rows[1:]}
    for task in ("desi", "all"):
        for name, n in CASES[task].items():
            result = jobs[task]["rounds"][0]["entries"]["stock"]["rows"][name]["result"]
            q = float.fromhex(result["quantiles"][1])
            lines.append(
                f"| {name} | {n:,} | {result['weight']:,} | {ms.get(name, '—')} | {q:.7g} |"
            )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=HERE)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    jobs = collect(args.folder)
    rows = analyze(jobs)
    print(
        canonical(rows).decode() if args.json else render(jobs, rows), end="\n" if args.json else ""
    )
