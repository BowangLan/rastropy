"""Reproduce paired wall-time ratios from the published or freshly generated jobs."""

import argparse
from pathlib import Path

import numpy as np
from study import ARMS, CASES, require
from verify import read, scientific

TITLES = {
    "notebook": "Three-lens notebook",
    "medium": "J1206 · 67,570 samples",
    "large": "RXJ1131 · 500,000 samples",
    "super": "PG 1115 · 3,626,960 samples",
}
PAIRS = (
    ("stock", "serial"),
    ("previous", "serial"),
    ("stock", "parallel"),
    ("serial", "parallel"),
    ("stock", "control"),
)


def estimate(times):
    boot = np.random.default_rng(2972026).integers(0, 10, size=(10000, 10))
    pairs = []
    for a, b in PAIRS:
        values = np.array(times[a]) / times[b]
        ratio = float(np.median(values))
        low, high = map(float, np.percentile(np.median(values[boot], axis=1), [2.5, 97.5]))
        decision = "Inconclusive"
        if b == "control":
            decision = "Stable" if low >= 0.95 and high <= 1.05 else "Unstable"
        elif low >= 100:
            decision = "At least 100×"
        elif ratio > 1.05 and low > 1:
            decision = "Faster"
        elif ratio < 1 / 1.05 and high < 1:
            decision = "Regression"
        pairs.append(dict(ratio=ratio, low=low, high=high, decision=decision))
    if pairs[-1]["decision"] != "Stable":
        for comparison in pairs[:-1]:
            comparison["decision"] = "Unstable control"
    return pairs


def series(jobs):
    rows = []
    for phase in ("complete", "inner"):
        for task, doc in jobs.items():
            timings = {}
            for arm in ARMS:
                visits = [r["entries"][arm] for r in doc["rounds"][1:]]
                timings[arm] = [
                    v["wall"] if phase == "complete" else v["phases"][1] for v in visits
                ]
            pairs = estimate(timings)
            rows.append(
                dict(
                    phase=phase,
                    task=task,
                    title=TITLES[task],
                    pairs=pairs,
                    seconds={k: float(np.median(v)) / 1e9 for k, v in timings.items()},
                    stable=pairs[-1]["decision"] == "Stable",
                )
            )
    return rows


def load(folder=None):
    jobs = {}
    for task in CASES:
        if folder is None:
            jobs[task] = read(task)
        elif (folder / task).exists():
            require((folder / task / "measurements.json").is_file(), f"incomplete job {task}")
            jobs[task] = read(task, folder / task)
    require(
        jobs and len({v["host"]["revision"] for v in jobs.values()}) == 1, "missing or mixed jobs"
    )
    return jobs


def report(jobs):
    first = next(iter(jobs.values()))
    print(f"""# Sampling cosmologies with independent proposals

Measured revision `{first["host"]["revision"]}`. Each result uses ten paired
rounds following an unscored audit. Stock and control both use the original
packages. Previous enables six scopes. Serial and parallel enable just the
ensemble scope. The parallel configuration alone uses multiple CPUs.
See the [fixed protocol](METHOD.md) for clocks, scheduling and thresholds.

All time columns are median elapsed seconds. Ratios are medians of paired
ratios, with percentile 95% intervals from 10,000 round resamples. An
unstable stock/control comparison makes the corresponding conclusions
inconclusive. Clock stability is checked separately for each boundary.""")
    rows = series(jobs)
    for phase, title, note in [
        (
            "complete",
            "Complete operation",
            "Includes scope setup and exit, simulation and rendering or file parsing.",
        ),
        (
            "inner",
            "Sampling or evaluation",
            "Includes just the notebook sampling cell, or sampler creation, "
            "evaluation and scope exit after loading the file.",
        ),
    ]:
        print(f"""
## {title}

{note}

| Task | Stock | Control | Previous | Serial | Parallel |
|---|---:|---:|---:|---:|---:|""")
        for row in rows:
            if row["phase"] == phase:
                wall = " | ".join(f"{row['seconds'][k]:.5f}" for k in ARMS)
                print(f"| {row['title']} | {wall} |")
        print("""
| Task | Numerator / denominator | Paired speedup [95% interval] | Assessment |
|---|---|---:|---|""")
        for row in rows:
            if row["phase"] == phase:
                for (a, b), p in zip(PAIRS, row["pairs"], strict=True):
                    print(
                        f"| {row['title']} | {a} / {b} | {p['ratio']:.3f}× "
                        f"[{p['low']:.3f}, {p['high']:.3f}] | {p['decision']} |"
                    )
    print("""
## CPU and memory use

Process CPU time in seconds sums all threads and covers the complete
operation. Values are medians over the ten timed visits. Numbers in
parentheses are maximum process RSS in MiB including audit and setup.

| Task | Stock | Control | Previous | Serial | Parallel |
|---|---:|---:|---:|---:|---:|""")
    for task, doc in jobs.items():
        fields = []
        for arm in ARMS:
            visits = [r["entries"][arm] for r in doc["rounds"]]
            cpu = np.median([r["cpu"] for r in visits[1:]]) / 1e9
            peak = max(r["rss"] for r in visits) / 1024
            fields.append(f"{cpu:.4f} ({peak:.1f})")
        print(f"| {TITLES[task]} | " + " | ".join(fields) + " |")
    print("""
| Task | Reported CPU | Serial CPU | Parallel CPUs |
|---|---|---:|---|""")
    for task, doc in jobs.items():
        host = doc["host"]
        cpus = ", ".join(map(str, doc["group"]))
        print(f"| {TITLES[task]} | {host['model']} | {host['cpus'][0]} | {cpus} |")
    print("""
## Single-worker budget for a 100× speedup

For each round, take one hundredth of the stock elapsed time and
subtract the serial time outside the inner clock. The remainder
is the time available for sampling or evaluation, holding the
other stages fixed. Negative values imply that accelerating only
the inner stage cannot achieve 100× in that round. Values are medians
in milliseconds.

| Task | Target total | Outside | Remaining | Over budget / 10 |
|---|---:|---:|---:|---:|""")
    for task, doc in jobs.items():
        target, outside = [], []
        for r in doc["rounds"][1:]:
            target.append(r["entries"]["stock"]["wall"] / 1e8)
            serial = r["entries"]["serial"]
            outside.append((serial["wall"] - serial["phases"][1]) / 1e6)
        left = np.subtract(target, outside)
        print(
            f"| {TITLES[task]} | {np.median(target):.3f} | {np.median(outside):.3f} | "
            f"{np.median(left):.3f} | {np.count_nonzero(left < 0)} |"
        )
    if any(task != "notebook" for task in jobs):
        print("""
## Numerical cross-check

Largest absolute error versus a separate [integration and extended
precision density sum](science.py) across 32 Hubble constants per lens.
All five configurations must also agree byte for byte on each host.

| Lens | Hubble constant | Log density |
|---|---:|---:|""")
        for task, doc in jobs.items():
            if task != "notebook":
                dh, dl = scientific(task, doc["rounds"][0]["entries"]["stock"])
                print(f"| {TITLES[task]} | {dh:.5g} | {dl:.5g} |")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fresh", type=Path, help="Parent of the per-task measurement directories")
    report(load(cli.parse_args().fresh))
