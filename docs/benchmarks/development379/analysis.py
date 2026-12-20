"""Report all prespecified Quantity comparisons and both calibrations per method."""

from statistics import median

import numpy as np

from docs.benchmarks.development375.analysis import interval, summarize
from docs.benchmarks.development379.study import ARMS, MODES, SEED
from docs.benchmarks.development379.tasks import CASES, TASKS
from docs.benchmarks.development379.verify import JOB, REVISION, RUN, check_samples, read
from scripts.method_comparison import PROJECT


def analyze(doc):
    check_samples(doc)
    n = len(doc["samples"])
    idx = np.random.default_rng(SEED).integers(n, size=(10000, n))
    values = {
        k: {arm: np.array([r["arms"][arm][k] for r in doc["samples"]]) for arm in ARMS}
        for k in ("wall", "cpu")
    }
    med = {k: {a: float(median(s)) / 1e6 for a, s in raw.items()} for k, raw in values.items()}
    checks, scores = summarize(values["wall"], idx, MODES)
    return dict(
        times=med["wall"],
        cpu=med["cpu"],
        checks=checks,
        scores=scores,
        rss={a: doc["samples"][-1]["arms"][a]["rss"] / 1024 for a in ARMS},
        rounds=n,
    )


def data():
    return {name: analyze(read(name)) for name in TASKS}


def result(record):
    return (
        interval(record["paired"]) + " " + record["decision"].lower()
        if record["stable"]
        else "Withheld"
    )


def report():
    groups = data()
    print(f"""# All Quantity timings

[Guide](README.md) · [Protocol](METHOD.md) · [Source]({PROJECT}/tree/{REVISION}) ·
[Hosted job]({PROJECT}/actions/runs/{RUN}/job/{JOB}) · [File hashes](pins.json)

One logical CPU on {read("scalar")["host"]["model"]}, Linux x86-64,
Python 3.12.16, Astropy 7.2.4, NumPy 2.5.5, Rastropy 0.13.0 release.
The first hosted attempt stopped before timing because its input
directory was missing. [The fix]({PROJECT}/commit/{REVISION})
creates the directory. Only the completed run is used.

A is unmodified Astropy, B enables the default collection scope,
and C opts into individual scalar acceleration as well. All times
are **milliseconds per batch**. Each method has a second worker
used solely to check repeatability. The first row is the planned
primary comparison. Collection and column cases return different objects
from the first. See [the example functions](../../../examples/quantity_scalars.py).
Click a workload for its full raw visits.

| Workload | Entries | Rounds | A ms | B ms | C ms | A/C speedup [95% interval] |
|---|---:|---:|---:|---:|---:|---:|""")
    for k, g in groups.items():
        c = CASES[k]
        elapsed = " | ".join(f"{g['times'][a]:.4f}" for a in MODES)
        print(
            f"| [{c.title}]({k}.json) | {c.size:,} | {g['rounds']} | {elapsed} | "
            f"{result(g['scores']['stock-current'])} |"
        )
    print("""
## Other comparisons

Larger than one favors the denominator. The effect size is the
median of paired ratios. It can differ from the ratio of medians.
Intervals resample whole rounds. Withhold a comparison if either
method fails its repeat check.

| Workload | A/B | B/C |
|---|---:|---:|""")
    for k, g in groups.items():
        print(
            f"| {CASES[k].title} | {result(g['scores']['stock-prior'])} | "
            f"{result(g['scores']['prior-current'])} |"
        )
    print("""
## Calibration and resource use

In each cell the order is A, B, C. A repeat passes if its entire
interval lies between 0.95 and 1.05. CPU clocks and peak resident
memory include only the first worker of each pair here. RSS includes
preparation and result checks. See the raw records for repeat workers.

| Workload | Three method / repeat intervals | Median CPU ms | Peak RSS MiB |
|---|---|---:|---:|""")
    for k, g in groups.items():
        checks = " · ".join(interval(g["checks"][a]) for a in MODES)
        cpu = " · ".join(f"{g['cpu'][a]:.4f}" for a in MODES)
        rss = " · ".join(f"{g['rss'][a]:.1f}" for a in MODES)
        print(f"| {CASES[k].title} | {checks} | {cpu} | {rss} |")


if __name__ == "__main__":
    report()
