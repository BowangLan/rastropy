"""Reduce matched Gaia visits and retain both the stock repeat and CPU measurements."""

from statistics import median

import numpy as np

from docs.benchmarks.development359.analysis import interval, ratios, verdict
from docs.benchmarks.development363.analysis import PROJECT, estimate, for_chart
from docs.benchmarks.development365.study import ARMS, CLOCKS, SEED, SIZES, TASKS, truth
from docs.benchmarks.development365.verify import REVISION, RUN, check_samples, read

__all__ = ["for_chart", "report", "results"]

TITLES = {
    "job": "FITS → FITS",
    "helper": "Lightkurve correction",
    "motion": "apply_space_motion",
    "basis": "represent_as",
}


def results(doc):
    check_samples(doc)
    trials = doc["samples"]
    n = len(trials)
    indexes = np.random.default_rng(SEED).integers(n, size=(10000, n))
    data = {}
    for key in CLOCKS:
        series = {
            unit: {
                arm: np.array([s["arms"][arm]["times"][key][unit] for s in trials]) for arm in ARMS
            }
            for unit in ("wall", "cpu")
        }
        ms = {k: {a: float(median(x)) / 1e6 for a, x in v.items()} for k, v in series.items()}
        times = series["wall"]
        control = ratios(times["stock"] / times["repeat"], indexes)
        stable = control[1] >= 0.95 and control[2] <= 1.05
        paired = ratios(times["stock"] / times["current"], indexes)
        data[key] = dict(
            times=ms["wall"],
            cpu=ms["cpu"],
            cpu_ratio=ratios(series["cpu"]["stock"] / series["cpu"]["current"], indexes),
            paired=paired,
            control=control,
            stable=stable,
            decision=verdict(paired, stable),
            rounds=n,
        )
    return data


def report():
    print(f"""# Gaia DR3 motion in Astropy and Lightkurve

[Charts](README.md) · [Method](METHOD.md) · [Parity](PROOF.md)
· [Measured revision]({PROJECT}/tree/{REVISION}) · [Hosted run]({PROJECT}/actions/runs/{RUN})

Each time is a median in milliseconds. Speedup is the median of
Astropy / Rastropy ratios within matched rounds, with a 95% bootstrap
interval. A stock repeat interval extending beyond 0.95–1.05 withholds
the comparison. A faster verdict also needs a median above 1.05 and
an interval above 1. Individual medians need not give the paired ratio.

The FITS job includes Lightkurve's no-distance correction. The last
two rows at each size are separate method measurements on prepared
directions. They overlap. Never add these times together. Converting
the data, accessing a cached frame and propagating positions are
different operations.

| Stars | Rounds | Operation | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Verdict |
|---:|---:|---|---:|---:|---:|---|---|---|""")
    docs = {k: read(k) for k in TASKS}
    scores = {k: results(doc) for k, doc in docs.items()}
    for tier, rows in scores.items():
        for key, row in rows.items():
            times = row["times"]
            print(
                f"| {SIZES[tier]:,} | {row['rounds']} | {TITLES[key]} | {times['stock']:,.3f} "
                f"| {times['repeat']:,.3f} | {times['current']:,.3f} | {estimate(row)} "
                f"| {interval(row['control'])} | {row['decision']} |"
            )
    print("""
## Process CPU diagnostics

The same visits, in CPU milliseconds. Only elapsed time determines the verdict.

| Stars | Operation | Astropy | Repeat | Rastropy | CPU ratio [95%] |
|---:|---|---:|---:|---:|---|""")
    for tier, rows in scores.items():
        for key, row in rows.items():
            cpu = row["cpu"]
            print(
                f"| {SIZES[tier]:,} | {TITLES[key]} | {cpu['stock']:,.3f} | {cpu['repeat']:,.3f} "
                f"| {cpu['current']:,.3f} | {estimate(row, 'cpu_ratio')} |"
            )
    host = docs["super"]["host"]
    print(f"""
## Memory and outputs

All visits used logical CPU {host["cpus"][0]} on {host["model"]},
Python {host["python"]}, Astropy 7.2.4, PyERFA 2.0.1.5, NumPy 2.5.5
and Lightkurve 2.6.0. Peak RSS in MiB includes imports, checks and
allocations retained within a worker across visits. The two status
columns count the direct ERFA results per pass. Status 1 includes
a distance override and 5 is a combined warning. The propagated
positions use no measured distance or radial velocity.

| Raw visits | Blocks | Astropy | Repeat | Rastropy | Status 1 | Status 5 | FITS output bytes |
|---|---:|---:|---:|---:|---:|---:|---:|""")
    for tier, doc in docs.items():
        rss = [max(s["arms"][a]["rss"] for s in doc["samples"]) / 1024 for a in ARMS]
        ref = truth(tier)
        a, b = map(sum, zip(*ref["status"], strict=True))
        print(
            f"| [{tier}]({tier}.json) | {len(ref['lengths'])} | {rss[0]:.1f} | {rss[1]:.1f} "
            f"| {rss[2]:.1f} | {a:,} | {b:,} | {ref['bytes']:,} |"
        )
    print("""
The checks compare every visit with [the reference records](reference.jsonl).
The [source manifest](input.jsonl) and [run identifiers](pins.json)
allow the raw trial files to be verified separately. These are four
prefixes from a particular selection of the sky on one machine.
They add no votes to the ten-project denominator.""")


if __name__ == "__main__":
    report()
