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
PAIRS = (("stock", "current"), ("previous", "current"), ("stock", "control"))


def estimate(times):
    boot = np.random.default_rng(2802026).integers(0, 8, size=(10000, 8))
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
    print(f"""# Two-distance posterior measurements

Revision `{first["host"]["revision"]}`. Wall times in seconds are medians
of eight rounds on one logical CPU. Ratios are paired medians and
percentile 95% bootstrap intervals. Stock and control use the original
packages. Previous and current use the same release wheel. Current
adds the lens posterior scope. See the [protocol](METHOD.md) for
timing boundaries and workloads.
""")
    rows = series(jobs)
    for phase in ("complete", "inner"):
        if phase == "complete":
            print("## Complete operations\n")
        else:
            print("""## Sampling or grid computation

The notebook row covers its sampling cell. The three observed systems
include the KDE fit, cosmology construction, distances, 32 queries and
scope exit. File parsing is excluded. These times use the same visits.
""")
        print(
            "| Workload | Stock | Control | Previous | Current | Stock/current | "
            "Previous/current | Stock/control | vs stock | vs previous |"
        )
        print("|---|---:|---:|---:|---:|---|---|---|---|---|")
        for r in rows:
            if r["phase"] != phase:
                continue
            wall = " | ".join(f"{r['seconds'][arm]:.5f}" for arm in ARMS)
            ratios = " | ".join(
                f"{p['ratio']:.3f}× [{p['low']:.3f}, {p['high']:.3f}]" for p in r["pairs"]
            )
            decisions = " | ".join(
                p["decision"] if r["stable"] else "Unstable control" for p in r["pairs"][:2]
            )
            print(f"| {r['title']} | {wall} | {ratios} | {decisions} |")
        print()
    print("""## Peak memory

Peak worker RSS in MiB including validation and the unscored audit.
The systems and hosts differ. Compare within each row.

| Workload | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|""")
    for task, doc in jobs.items():
        peaks = " | ".join(
            f"{max(g['entries'][arm]['rss'] for g in doc['rounds']) / 1024:.1f}" for arm in ARMS
        )
        print(f"| {TITLES[task]} | {doc['host']['model']} | {peaks} |")
    if any(t != "notebook" for t in jobs):
        print("""
## Independent numerical check

Largest absolute differences across 32 predictions versus [direct
integration and an extended-precision density sum](science.py). The
accelerated output must separately match the stock observations exactly.

| Lens | H0 | Deflector distance (Mpc) | Time-delay distance (Mpc) | Log density |
|---|---:|---:|---:|---:|""")
        for task, doc in jobs.items():
            if task != "notebook":
                delta = scientific(task, doc["rounds"][0]["entries"]["stock"])
                print("| " + TITLES[task] + " | " + " | ".join(f"{v:.5g}" for v in delta) + " |")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fresh", type=Path, help="Parent directory containing per-task run directories"
    )
    report(load(cli.parse_args().fresh))
