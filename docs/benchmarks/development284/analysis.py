"""Recompute the paired estimates and render the public tables."""

import json
from statistics import mean, median

import numpy as np
from run import ARMS, BLOCKS, HERE, batches

PAIRS = (("stock", "current"), ("previous", "current"), ("stock", "control"))


def read(name):
    return json.loads((HERE / f"{name}.json").read_bytes())


def estimates(values, pairs=PAIRS):
    n = len(values["stock"])
    indices = np.random.default_rng(2842026).integers(0, n, (10000, n))
    result = []
    for a, b in pairs:
        paired = np.asarray(values[a]) / values[b]
        low, high = np.percentile(np.median(paired[indices], axis=1), (2.5, 97.5))
        ratio = float(np.median(paired))
        label = "Inconclusive"
        if b == "control":
            label = "Stable" if low >= 0.95 and high <= 1.05 else "Unstable"
        elif ratio > 1.05 and low > 1:
            label = "Faster"
        elif ratio < 0.95 and high < 1:
            label = "Regression"
        result.append(dict(ratio=ratio, low=float(low), high=float(high), decision=label))
    return result


def analyze(doc, case):
    tier = doc["tier"]
    title = "CCDProc guide" if tier == "guide" else f"LFC {tier} · {case}"
    times = {
        arm: [mean(x["wall"] for x in row["arms"][arm][case]) for row in doc["samples"]]
        for arm in ARMS
    }
    pairs = estimates(times)
    return dict(
        title=title,
        rounds=len(doc["samples"]),
        pairs=pairs,
        stable=pairs[-1]["decision"] == "Stable",
        seconds={a: median(v) / 1e9 for a, v in times.items()},
    )


def series():
    docs = {t: read(t)[t] for t in BLOCKS}
    return [
        analyze(doc, case)
        for case in ("reduction", "gain")
        for tier, doc in docs.items()
        if case in batches(tier)
    ]


def overhead():
    doc = read("overhead")
    times = {
        arm: [mean(row["arms"][arm]["gain"]) for row in doc["rounds"]] for arm in doc["warmup"]
    }
    pairs = estimates(times, (("stock", "uncertainties"), ("stock", "both"), ("stock", "control")))
    empty = {
        arm: median(mean(row["arms"][arm]["empty"]) for row in doc["rounds"]) / 1e3
        for arm in ("both", "uncertainties")
    }
    return {a: median(v) / 1e6 for a, v in times.items()}, pairs, empty


def ci(p):
    return f"{p['ratio']:.3f}× [{p['low']:.3f}, {p['high']:.3f}]"


def report():
    print("""# Paired CCD reduction measurements

[Method](METHOD.md) · [Correctness](PROOF.md) · [Interactive comparison](results.html)

Times are median batch means in milliseconds. Ratios are medians of paired
wall times with 95% bootstrap intervals. Higher favors the current build.
A/A compares the two stock processes. An unstable control overrides both
speed decisions. The detector sizes share one exposure. Only the guide
is a full project replay.

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current \
| A/A | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|""")
    for row in series():
        times = " | ".join(f"{1000 * row['seconds'][a]:,.3f}" for a in ARMS)
        ratios = " | ".join(map(ci, row["pairs"]))
        verdicts = " | ".join(
            p["decision"] if row["stable"] else "Unstable control" for p in row["pairs"][:2]
        )
        print(f"| {row['title']} | {row['rounds']} | {times} | {ratios} | {verdicts} |")
    print("""
Cumulative peak worker RSS in MiB includes correctness checks, both cases
on that worker, setup and the warmup.

| Samples | Processor | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|""")
    for tier in BLOCKS:
        d = read(tier)[tier]
        rss = []
        for a in ARMS:
            peak = max(
                x["rss_kib"]
                for obs in [d["warmup"], *(r["arms"] for r in d["samples"])]
                for batch in obs[a].values()
                for x in batch
            )
            rss.append(f"{peak / 1024:.1f}")
        print(f"| [{tier}]({tier}.json) | {d['host']['model']} | {' | '.join(rss)} |")
    times, pairs, empty = overhead()
    print("""
## Follow-up on medium gain correction

[Local diagnostic](overhead.json) in one process with all imports warmed.
Each of 32 balanced rounds includes four visits with eight fresh gain calls
each. Empty scope timings measure opening and closing around a no-op
separately. No subtraction is applied to the gain times.

| Mode | Gain, ms | Empty scope, µs | Stock/mode |
|---|---:|---:|---|""")
    print(f"| Stock | {times['stock']:.3f} | — | — |")
    for key, p in zip(("uncertainties", "both", "control"), pairs, strict=True):
        cost = f"{empty[key]:.1f}" if key in empty else "—"
        print(f"| {key.title()} | {times[key]:.3f} | {cost} | {ci(p)} |")
    print(f"\nThe diagnostic control is {pairs[-1]['decision'].lower()}. This is unscored.")


if __name__ == "__main__":
    report()
