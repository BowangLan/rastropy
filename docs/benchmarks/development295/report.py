"""Reproduce paired wall-time ratios from the published or freshly generated jobs."""

import argparse
from pathlib import Path

import numpy as np
from study import ARMS, CASES, require
from verify import diagnostics, pinned, read, scientific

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
    if pairs[-1]["decision"] != "Stable":
        for comparison in pairs[:2]:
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
    print(f"""# Predicting lens distances during sampling

Revision `{first["host"]["revision"]}`. Wall times in seconds are medians
of eight rounds on one logical CPU. Ratios are paired medians and
percentile 95% bootstrap intervals. Stock and control use the original
packages. Previous and current use the same release wheel. Current
adds the lens prediction scope to the previous five. See the [protocol](METHOD.md) for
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
    print("""## CPU time

Median process CPU seconds per complete operation. These measurements
help identify scheduling effects. The decisions above use elapsed time.

| Workload | Stock | Control | Previous | Current |
|---|---:|---:|---:|---:|""")
    for task, doc in jobs.items():
        times = [np.median([r["entries"][k]["cpu"] for r in doc["rounds"][1:]]) / 1e9 for k in ARMS]
        print(f"| {TITLES[task]} | " + " | ".join(f"{t:.5f}" for t in times) + " |")
    print()
    print("""## What would 100× require?

For each round, divide stock wall time by 100 and subtract the current
time outside the inner phase. In the notebook the outside time includes
simulation and plotting. In the scans it includes scope entry and file
parsing. The table gives medians in milliseconds and the number of
rounds that exceed the target even with a zero-cost inner phase.
This calculation holds the outside times fixed. It assumes no changes
in workload or overlap.

| Workload | Target total | Outside | Left for inner phase | Over budget / 8 |
|---|---:|---:|---:|---:|""")
    for task, doc in jobs.items():
        target, outside = [], []
        for group in doc["rounds"][1:]:
            rows = group["entries"]
            target.append(rows["stock"]["wall"] / 1e8)
            current = rows["current"]
            outside.append((current["wall"] - current["phases"][1]) / 1e6)
        left = np.subtract(target, outside)
        print(
            f"| {TITLES[task]} | {np.median(target):.2f} | {np.median(outside):.2f} "
            f"| {np.median(left):.2f} | {np.count_nonzero(left < 0)} |"
        )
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

Largest absolute differences across 32 predictions versus [numerical
integration and an extended-precision density sum](science.py). The
first two columns check the saved job outputs. For the published
measurements, the remaining columns check a separate [replay](distances.py)
that matches the stock prediction trace byte for byte. These checks use
the same 100-interval interpolation scheme. All accelerated observations
also had to agree exactly with stock within each job.

| Lens | H0 | Log density | Delay distance (Mpc) | Deflector distance (Mpc) | Modulus (mag) |
|---|---:|---:|---:|---:|---:|""")
        details = diagnostics()
        for task, doc in jobs.items():
            if task != "notebook":
                row = doc["rounds"][0]["entries"]["stock"]
                fields = [f"{v:.5g}" for v in scientific(task, row)]
                data = details[task]
                same = data["hash"] == row["trace"]["predictions"]["sha256"]
                fields.extend(f"{v:.5g}" if same else "Different profile" for v in data["errors"])
                print("| " + TITLES[task] + " | " + " | ".join(fields) + " |")
        print("""
## Effect of interpolation and CPU profile in the archived scans

Maxima over the same 32 Hubble constants. Distance ratios compare the
local interpolated distances and direct Astropy values. The log-density
difference compares two independent checks using the gridded and
[ungridded](../development289/science.py) models. The last columns
compare logarithms and modulus values on one runner with two NumPy
dispatch settings. See the [parity discussion](PROOF.md).

| Lens | Delay | Deflector | Δ log density | Logs / 64 | Moduli / 32 | Max Δ (mag) |
|---|---:|---:|---:|---:|---:|---:|""")
        for task, data in details.items():
            local = pinned("local")[task]
            direct = np.asarray(local["direct"])
            rel = np.max(abs(np.asarray(local["interpolated"]) / direct - 1), axis=0)
            print(
                f"| {TITLES[task]} | {rel[0]:.5%} | {rel[1]:.5%} | {data['density']:.6g} | "
                f"{data['logs']} | {data['moduli']} | {data['change']:.5g} |"
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fresh", type=Path, help="Parent directory containing per-task run directories"
    )
    report(load(cli.parse_args().fresh))
