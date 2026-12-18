"""Rebuild intervals, timings and runtime breakdown from public clocks."""

from statistics import median

import numpy as np

from docs.benchmarks.development341.run import matched
from docs.benchmarks.development341.verify import DIRECT, JOB, REVISION, SIZES, WCS, read


def compare(values, control, current):
    base = next(iter(values))
    n = len(values[base])
    samples = np.random.default_rng(3172026).integers(n, size=(10000, n))

    def ratio(a, b):
        r = np.asarray(values[a]) / values[b]
        low, high = np.percentile(np.median(r[samples], axis=1), [2.5, 97.5])
        return tuple(map(float, (np.median(r), low, high)))

    repeat = ratio(base, control)
    stable = 0.95 <= repeat[1] <= repeat[2] <= 1.05

    def decision(data):
        if not stable:
            return "Unstable"
        mid, lo, hi = data
        if mid > 1.05 and lo > 1:
            return "Faster"
        if mid < 0.95 and hi < 1:
            return "Slower"
        return "Inconclusive"

    speed = ratio(base, current)
    extra = ratio("previous", current) if "previous" in values else speed
    return dict(
        times=[median(v) / 1e9 for v in values.values()],
        control=repeat,
        stable=stable,
        stock=speed,
        extra=extra,
        decision=decision(speed),
        incremental=decision(extra),
    )


def visits():
    for i in range(8):
        records = read(f"slot{i}.json")["results"]
        yield {row["role"]: row for row in records if row["phase"] == "timed"}


def tutorial(clock=0):
    groups = list(visits())

    def elapsed(row, part):
        if part == "Energy slices":
            return sum(t[clock] for t in row["slices"])
        slots = {"Both estimators": (72, 105)}
        intervals = [row["times"][i] for i in slots[part]] if part in slots else row["times"]
        return sum(t[clock] for t in intervals)

    return {
        part: compare(
            {arm: [elapsed(g[arm], part) for g in groups] for arm in matched.ARMS},
            "control",
            "current",
        )
        for part in ("Full tutorial", "Both estimators", "Energy slices")
    }


def scales(clock=0):
    groups = list(visits())
    for n in SIZES:
        values = {
            arm: [g[arm]["copies"][str(n)]["times"][clock] for g in groups] for arm in matched.ARMS
        }
        yield n, compare(values, "control", "current")


def interval(v):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*v)


def table(title, rows):
    print(f"""### {title} seconds

|Task|Stock|Repeat|Prior|WCS|Stock / WCS|Prior / WCS|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|""")
    for task, row in rows:
        times = " | ".join(f"{v:.4f}" for v in row["times"])
        ratios = " | ".join(interval(row[k]) for k in ("stock", "extra", "control"))
        print(f"| {task} | {times} | {ratios} | {row['decision']} | {row['incremental']} |")


def report():
    print(f"""# WCS copies in the H.E.S.S. Crab spectrum analysis

[Source](https://github.com/BowangLan/rastropy/tree/{REVISION}) ·
[Eight matched hosts](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Protocol](METHOD.md) · [Parity checks](PROOF.md)

Each time is a median across hosts. Speedups use within-host pairs with
95% percentile intervals from 10,000 bootstrap samples. Control compares
two runs of original Astropy. An unstable control withholds the speed
claim even when the raw estimate exceeds one. The two estimators include
the energy slices. Both are part of the full tutorial.
""")
    for clock, kind in enumerate(("Elapsed", "Process CPU")):
        print(f"## {kind}\n")
        print("Prior includes region copies. WCS adds the new scope.\n")
        table("Tutorial", tutorial(clock).items())
        print("\nPrior uses frame copies alone. WCS uses WCS copies alone.\n")
        table("Standalone", [(f"{n:,} copies", row) for n, row in scales(clock)])
        print()
    print("## Timed visits by host\n")
    print("Peak resident memory includes tutorial checks and excludes the standalone loop.\n")
    print("|Slot|Host CPU|WCS initializations|Rust copies|Stock MiB|Repeat MiB|Prior MiB|WCS MiB|")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for i, group in enumerate(visits()):
        model = read(f"slot{i}.json")["info"]["cpu"]
        calls = group["current"]["calls"]
        sizes = " | ".join(f"{group[k]['peak_kib'] / 1024:.1f}" for k in matched.ARMS)
        print(f"| {i} | {model} | {calls[DIRECT]} | {calls[WCS]} | {sizes} |")


if __name__ == "__main__":
    report()
