"""Recompute the paired estimates and render the public tables."""

import argparse
import json
from statistics import median

import numpy as np
from run import ARMS, HERE

PAIRS = (("stock", "current"), ("previous", "current"), ("stock", "control"))


def read(name, prefix=""):
    return json.loads((HERE / f"{prefix}{name}.json").read_bytes())[name]


def estimates(values, pairs=PAIRS):
    n = len(values["stock"])
    indices = np.random.default_rng(2852026).integers(0, n, (10000, n))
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


TIERS = ("medium", "large", "super")
MODES = ("mosaic", "cold", "hot", "pair")
TITLES = {
    "mosaic": "Mosaic workflow",
    "cold": "First mapping",
    "hot": "Repeat mapping",
    "pair": "Both mapping calls",
}


def duration(obs, mode):
    if mode == "mosaic":
        return obs["mosaic"]["wall"]
    grid = obs["mapping"]
    if mode == "pair":
        return grid["cold"]["wall"] + grid["hot"]["wall"]
    return grid[mode]["wall"]


def analyze(doc, mode):
    tier = doc["tier"]
    n = {"medium": 2, "large": 4, "super": 8}[tier]
    values = {a: [duration(row["arms"][a], mode) for row in doc["samples"]] for a in ARMS}
    pairs = estimates(values)
    label = "Full guide" if n == 8 and mode == "mosaic" else f"{n} tiles"
    title = f"{label} · {TITLES[mode].lower()}"
    return dict(
        mode=mode,
        tier=tier,
        title=title,
        pairs=pairs,
        seconds={k: median(v) / 1e9 for k, v in values.items()},
        stable=pairs[-1]["decision"] == "Stable",
    )


def series(prefix=""):
    docs = [read(tier, prefix) for tier in TIERS]
    return [analyze(d, mode) for mode in MODES for d in docs]


def interval(p):
    return f"{p['ratio']:.3f}× [{p['low']:.3f}, {p['high']:.3f}]"


def report(prefix=""):
    records = series(prefix)
    if prefix:
        print("# M17 results after the representation guard\n")
        print("[Confirmation design](REPLAY.md) · [Initial timings](REPORT.md)\n")
        print("## M17 mosaic and coordinate mapping results")
    else:
        print("# M17 mosaic and coordinate mapping results")
    print("""
[Design](METHOD.md) · [Interactive comparison](results.html) · [Correctness](PROOF.md)

Median wall times in seconds. Ratios use the median of eight within-round
ratios, with 95% bootstrap intervals. A/A compares the two independent stock
processes. An unstable A/A interval overrides the speed verdicts.
Only the eight-tile mosaic runs the full selected Reproject guide. The
mapping diagnostic uses the entire corresponding output grid and the
first detector. A fresh scope separates it from the mosaics.
""")
    for mode in MODES:
        print(f"## {TITLES[mode]}\n")
        print(
            "| Input | Stock | Control | Previous | Current | Stock/current | Previous/current "
            "| A/A | vs stock | vs previous |"
        )
        print("|---|---:|---:|---:|---:|---|---|---|---|---|")
        for row in (r for r in records if r["mode"] == mode):
            times = " | ".join(f"{row['seconds'][a]:.5f}" for a in ARMS)
            ratios = " | ".join(map(interval, row["pairs"]))
            status = " | ".join(
                p["decision"] if row["stable"] else "Unstable control" for p in row["pairs"][:2]
            )
            t = row["tier"]
            print(f"| [{t}]({prefix}{t}.json) | {times} | {ratios} | {status} |")
        print()
    print("""## Memory during mosaic processing

The first four numbers are maximum process RSS in MiB through the mosaic
observer. Cache peak counts only retained payloads in MiB. Process startup
and verification also contribute to RSS. The tier labels refer to overlapping
subsets of the same M17 field.

| Input | Processor | Stock | Control | Previous | Current | Old cache | New cache |
|---|---|---:|---:|---:|---:|---:|---:|""")
    for tier in TIERS:
        doc = read(tier, prefix)
        visits = [doc["warmup"], *(r["arms"] for r in doc["samples"])]
        rss = [max(v[a]["mosaic"]["rss_kib"] for v in visits) / 1024 for a in ARMS]
        cache = [
            max(v[a]["mosaic"]["route"]["peak_bytes"] for v in visits) / 2**20 for a in ARMS[2:]
        ]
        numbers = " | ".join(f"{v:.1f}" for v in rss + cache)
        print(f"| {tier} | {doc['host']['model']} | {numbers} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--guard", action="store_true")
    report("guard-" if parser.parse_args().guard else "")
