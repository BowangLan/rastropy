"""Publish all matched estimates, stock repeats, CPU diagnostics and memory peaks."""

from statistics import median

import numpy as np

from docs.benchmarks.development359.analysis import interval, ratios, verdict
from docs.benchmarks.development363.stage import SIZES
from docs.benchmarks.development363.study import ARMS, BATCH, SEED, TASKS, clocks
from docs.benchmarks.development363.verify import REVISION, RUN, check_samples, read

PROJECT = "https://github.com/BowangLan/rastropy"
LABELS = {
    "sites": "Observatories",
    "standard": "LAT week 510",
    "medium": "LAT week 500",
    "large": "LAT weeks 500–503",
    "super": "LAT weeks 500–507",
}


def title(tier, key):
    if tier == "sites":
        return dict(
            job="JSON → ECSV",
            registry="SiteRegistry.from_json",
            call="113 scalar calls",
            vector="One vector call",
        )[key]
    return "FITS → FITS" if key == "job" else "from_geodetic"


def results(doc):
    """Keep each trial paired across clocks, arms and the stock-only comparison."""
    check_samples(doc)
    tier = doc["tier"]
    n = len(doc["samples"])
    indexes = np.random.default_rng(SEED).integers(n, size=(10000, n))
    scores, originals = {}, {}
    for key in clocks(tier):
        repeat = BATCH if key == "vector" else 1
        series = {
            unit: {
                arm: np.array([s["arms"][arm]["times"][key][unit] for s in doc["samples"]]) / repeat
                for arm in ARMS
            }
            for unit in ("wall", "cpu")
        }
        ms = {k: {a: float(median(x)) / 1e6 for a, x in v.items()} for k, v in series.items()}
        times = series["wall"]
        originals[key] = times["stock"]
        control = ratios(times["stock"] / times["repeat"], indexes)
        stable = control[1] >= 0.95 and control[2] <= 1.05
        paired = ratios(times["stock"] / times["current"], indexes)
        scores[key] = dict(
            times=ms["wall"],
            cpu=ms["cpu"],
            cpu_ratio=ratios(series["cpu"]["stock"] / series["cpu"]["current"], indexes),
            paired=paired,
            control=control,
            stable=stable,
            decision=verdict(paired, stable),
        )
    batch = None
    if tier == "sites":
        stable = all(scores[key]["stable"] for key in ("call", "vector"))
        ratio = ratios(originals["call"] / originals["vector"], indexes)
        batch = dict(paired=ratio, stable=stable, decision=verdict(ratio, stable))
    return scores, batch


def for_chart(row):
    ratio, lo, hi = row["paired"]
    return dict(
        stock=row["times"]["stock"],
        scoped=row["times"]["current"],
        ratio=ratio if row["stable"] else None,
        low=lo,
        high=hi,
        stable=row["stable"],
        note={
            "Faster": "",
            "Inconclusive": "No clear gain",
            "Slower": "Slower",
            "Unstable": "Noisy repeat",
        }[row["decision"]],
    )


def estimate(row, key="paired"):
    return interval(row[key]) if row["stable"] else "Withheld"


def report():
    print(f"""# Earth-fixed coordinates · Astropy and Rastropy

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Source]({PROJECT}/tree/{REVISION}) · [Run]({PROJECT}/actions/runs/{RUN})

Times are medians in milliseconds. Each speedup is the median of
paired Astropy / Rastropy ratios with a 95% bootstrap interval.
Stock and repeat both run unmodified Astropy. If their interval reaches
outside 0.95–1.05 we withhold the ratio. The file job is the primary
outcome. The registry or track conversion clock is already part of
the job time. The two isolated observatory clocks use prepared inputs.

All 540 measured file jobs and 15 warm-ups reproduced the
[expected bytes](expected.json) and [independent row digests](reference.jsonl).
For each tier the three workers share a single logical CPU. Peak RSS
includes setup and earlier checks. Process CPU time is a diagnostic.

The first [one-week]({PROJECT}/actions/runs/{RUN}/job/156092969941)
and [four-week]({PROJECT}/actions/runs/{RUN}/job/156092969891)
one-second downloads failed to connect to HEASARC before measurement.
Only those two tasks restarted on the same revision. All first completed
measurements are included. At 2,042,312 rows the full job's unrounded
median ratio was 1.05037, just above the 1.05 decision threshold.
Different tiers used separate machines.
""")
    for tier in TASKS:
        doc = read(tier)
        scores, batch = results(doc)
        print(f"## {LABELS[tier]} · {SIZES[tier]:,} positions\n")
        print(f"[{len(doc['samples'])} rounds]({tier}.json) · {doc['host']['model']}\n")
        print("| Wall clock | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |")
        print("|---|---:|---:|---:|---:|---:|---|")
        for key, m in scores.items():
            times = " | ".join(f"{m['times'][a]:,.4f}" for a in ARMS)
            print(
                f"| {title(tier, key)} | {times} | {estimate(m)} | "
                f"{interval(m['control'])} | {m['decision']} |"
            )
        if batch:
            print(
                f"\n**Changing the call in Astropy alone** gave {estimate(batch)} "
                f"({batch['decision'].lower()}) for 113 individual positions versus one vector. "
                f"Each vector visit averages {BATCH} batches. The result has the same position "
                "values. Registry construction, names and aliases are outside this comparison."
            )
        print("\n| CPU clock | Astropy | Repeat | Rastropy | Paired ratio |")
        print("|---|---:|---:|---:|---:|")
        for key, m in scores.items():
            times = " | ".join(f"{m['cpu'][a]:,.4f}" for a in ARMS)
            print(f"| {title(tier, key)} | {times} | {estimate(m, 'cpu_ratio')} |")
        peaks = {a: max(s["arms"][a]["rss"] for s in doc["samples"]) / 1024 for a in ARMS}
        print(
            f"\nPeak RSS was {peaks['stock']:.1f} MiB for Astropy, "
            f"{peaks['repeat']:.1f} MiB for its repeat and {peaks['current']:.1f} MiB "
            "for Rastropy.\n"
        )
        gate = doc["gate"]
        if tier == "sites":
            state = gate["state"]
            print(
                f"The registry matched {state['names']} names and {state['keys']} keys. "
                f"The ECSV file was {gate['output']['size']:,} bytes.\n"
            )
        else:
            print(
                f"The FITS file was {gate['output']['size']:,} bytes. "
                f"Both paths preserved all {gate['state']['gaps']:,} gaps.\n"
            )
    print("See the [run IDs and checksums for the recorded files and wheels](pins.json).")


if __name__ == "__main__":
    report()
