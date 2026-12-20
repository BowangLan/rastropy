"""Summarize every paired visit and distinguish the explicit Astropy grouping control."""

from statistics import median

import numpy as np

from docs.benchmarks.development359.analysis import interval, ratios, verdict
from docs.benchmarks.development363.analysis import PROJECT, estimate, for_chart
from docs.benchmarks.development366.study import ARMS, CLOCKS, METHODS, SEED, TASKS, TRIALS, truth
from docs.benchmarks.development366.verify import REVISION, RUN, check_samples, read

__all__ = ["for_chart", "results", "report"]

TITLES = {
    "standard": "DR12 prefix",
    "visual": "DR12 visual",
    "pipeline": "DR12 pipeline",
    "large": "DR16 main",
    "super": "DR16 superset",
}
LABELS = dict(job="FITS → FITS", calculate="Three calculations", **{k: k for k in METHODS})


def results(doc):
    check_samples(doc)
    obs = doc["samples"]
    n = len(obs)
    indexes = np.random.default_rng(SEED).integers(n, size=(10000, n))
    scores = {}
    for key in CLOCKS:
        raw = {
            unit: {arm: np.array([r["arms"][arm]["times"][key][unit] for r in obs]) for arm in ARMS}
            for unit in ("cpu", "wall")
        }
        ms = {
            unit: {k: float(median(a)) / 1e6 for k, a in rows.items()} for unit, rows in raw.items()
        }
        wall = raw["wall"]
        control = ratios(wall["stock"] / wall["repeat"], indexes)
        stable = control[1] >= 0.95 and control[2] <= 1.05
        pair = ratios(wall["stock"] / wall["current"], indexes)
        score = dict(
            times=ms["wall"],
            cpu=ms["cpu"],
            rounds=n,
            control=control,
            stable=stable,
            paired=pair,
            decision=verdict(pair, stable),
            cpu_ratio=ratios(raw["cpu"]["stock"] / raw["cpu"]["current"], indexes),
        )
        if key in ("job", "calculate"):
            for label, a, b in (("grouping", "stock", "unique"), ("after", "unique", "current")):
                ratio = ratios(wall[a] / wall[b], indexes)
                score[label] = ratio
                score[label + "_decision"] = verdict(ratio, stable)
        scores[key] = score
    return scores


def show(row, key):
    return f"{estimate(row, key)} · {row[key + '_decision']}"


def report():
    info = read("standard")["host"]
    print(f"""# SDSS redshifts with Astropy and Rastropy

[Charts](README.md) · [Design and inputs](METHOD.md) · [Numerical checks](PROOF.md)
· [Measured revision]({PROJECT}/tree/{REVISION}) · [Run]({PROJECT}/actions/runs/{RUN})

**Read the file job first.** It includes reading FITS, filtering,
model construction, all three calculations, writing and scope setup.
The three method rows measure calls during the calculation. They are
already included. All 304 timed visits and 20 warm-ups matched the
[reference outputs](reference.jsonl).

Times are medians in milliseconds. A speedup is the median of ratios
within the same round. The brackets give the 95% paired bootstrap
interval. A noisy stock repeat outside 0.95–1.05 withholds a verdict.
A gain needs a median above 1.05 and lower bound above 1. For 100×
the lower bound must reach 100. Different medians may give a slightly
different ratio. The original process is always the baseline.

The grouped control uses original Astropy on sorted distinct redshifts.
It includes sorting and restoring order in both combined clocks. In
the CPU diagnostic table its three method calls operate on fewer
elements. Compare the grouped and direct strategies only on the two
combined clocks. The extra column **Grouped / Rust** shows the speedup
that remains when starting from explicit grouping.

One logical CPU ({info["cpus"][0]}) on {info["model"]}, Linux x86-64,
Python {info["python"]}, Astropy 7.2.4, NumPy 2.5.5 and SciPy 1.18.1.
The input pages have been accessed before timing. Process peak RSS
includes prior checks, imports and mapped files. Timings and intervals
describe the observed runs on this host.
""")
    for tier in TASKS:
        data = read(tier)
        scores = results(data)
        ref = truth(tier)
        case = TRIALS[tier]
        n = ref["distinct"]
        print(f"## {TITLES[tier]} · {case.rows:,} rows\n")
        print(
            f"`{case.field}` · {n:,} distinct ({100 * n / case.rows:.2f}%) · "
            f"[{len(data['samples'])} rounds]({tier}.json)\n"
        )
        print("| Elapsed ms | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |")
        print("|---|---:|---:|---:|---:|---:|---|")
        for k, s in scores.items():
            times = s["times"]
            print(
                f"| {LABELS[k]} | {times['stock']:,.3f} | {times['repeat']:,.3f} | "
                f"{times['current']:,.3f} | {estimate(s)} | "
                f"{interval(s['control'])} | {s['decision']} |"
            )
        print("\n| Elapsed ms | Astropy | Grouped | Rastropy | Stock / grouped | Grouped / Rust |")
        print("|---|---:|---:|---:|---|---|")
        for k in ("job", "calculate"):
            s = scores[k]
            times = s["times"]
            print(
                f"| {LABELS[k]} | {times['stock']:,.3f} | {times['unique']:,.3f} | "
                f"{times['current']:,.3f} | {show(s, 'grouping')} | {show(s, 'after')} |"
            )
        print("\n| CPU ms | Astropy | Repeat | Grouped | Rastropy | Stock / Rust |")
        print("|---|---:|---:|---:|---:|---|")
        for k, s in scores.items():
            line = " | ".join(f"{s['cpu'][arm]:,.3f}" for arm in ARMS)
            print(f"| {LABELS[k]} | {line} | {estimate(s, 'cpu_ratio')} |")
        print()
    print("""## Resources and saved files

| Sample | Astropy MiB | Repeat MiB | Grouped MiB | Rastropy MiB | FITS bytes |
|---|---:|---:|---:|---:|---:|""")
    for tier in TASKS:
        final = read(tier)["samples"][-1]["arms"]
        line = " | ".join(f"{final[arm]['rss'] / 1024:,.1f}" for arm in ARMS)
        print(f"| {TITLES[tier]} | {line} | {truth(tier)['fits']['bytes']:,} |")
    print("""
[Run and binary identifiers](pins.json) · [Record verifier](verify.py)
· [Project tally](../../workflow-timings.md)

The two full DR12 runs cover identical spectra with different measured
redshifts. Changes in the physical values and the number of repeated
values both affect the timing. There is no population extrapolation.""")


if __name__ == "__main__":
    report()
