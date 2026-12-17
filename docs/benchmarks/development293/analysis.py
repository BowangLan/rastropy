"""Recompute the paired Kepler analysis from raw trial records."""

import argparse
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TIERS = ("medium", "large", "super")
SCOPES = {"whole": "FITS to ECSV", "fit": "Segmentation"}
CLOCKS = ["wall", "cpu"]


def interval(x):
    sample = np.random.default_rng(2932026).integers(0, x.size, (10_000, x.size))
    lo, hi = np.percentile(np.median(x[sample], axis=1), [2.5, 97.5])
    return [float(np.median(x)), float(lo), float(hi)]


def paired(rows, scope, clock):
    samples = np.array([[r[scope][clock] for r in rows if r["role"] == role] for role in "ABC"])
    if samples.shape != (3, 12) or not np.all(samples > 0):
        raise ValueError("expected 12 positive timed triplets")
    stock, control, current = samples
    speed = interval(stock / current)
    check = interval(stock / control)
    stable = check[1] >= 0.95 and check[2] <= 1.05
    label = "Inconclusive"
    if not stable:
        label = "Unstable control"
    elif speed[1] >= 100:
        label = "Clears 100×"
    elif speed[0] > 1.05 and speed[1] > 1:
        label = "Faster"
    elif speed[0] < 0.95 and speed[2] < 1:
        label = "Slower"
    return dict(
        ms=(np.median(samples, axis=1) / 1e6).tolist(),
        speed=speed,
        control=check,
        stable=stable,
        status=label,
    )


def summary(folder):
    results = []
    for tier in TIERS:
        data = json.loads((folder / f"{tier}.json").read_bytes())
        rows = data["rows"]
        if data["tier"] != tier or len(rows) != 39 or any(r["warmup"] for r in rows[3:]):
            raise ValueError("invalid timing record")
        first = rows[0]["result"]
        if any(r["result"] != first for r in rows):
            raise ValueError("output changed")
        n = first["series"][0][1]
        results.append(
            dict(
                tier=tier,
                quarters=len(data["info"]["inputs"]),
                n=n,
                candidates=n * (n + 1) // 2,
                edges=first["edges"][1],
                peak=max(r["peak_kib"] for r in rows),
                timings={
                    scope: {key: paired(rows[3:], scope, i) for i, key in enumerate(CLOCKS)}
                    for scope in SCOPES
                },
            )
        )
    return results


def estimate(values):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*values)


def report(results):
    print("# Kepler-69 paired timings\n")
    print("Each tier uses the same star. Setup and timing rules are in the [protocol](METHOD.md).")
    print("The peak is the process high-water mark across the three arms.\n")
    print("| Tier | Quarters | Points | Stock candidates | Edges | Peak MiB |")
    print("|---|---:|---:|---:|---:|---:|")
    for r in results:
        print(
            f"| [{r['tier']}]({r['tier']}.json) | {r['quarters']} | {r['n']:,} | "
            f"{r['candidates']:,} | {r['edges']} | {r['peak'] / 1024:.1f} |"
        )
    print("\nTimes are medians in milliseconds. Ratios are medians of the paired ratios")
    print("with 95% bootstrap intervals. Stock B is the repeat of stock A.")
    for scope, label in SCOPES.items():
        for key in CLOCKS:
            print(f"\n## {label}, {'wall time' if key == 'wall' else 'process CPU time'}\n")
            print("| Tier | Stock A | Stock B | Rastropy | A / Rastropy | A / B | Verdict |")
            print("|---|---:|---:|---:|---:|---:|---|")
            for r in results:
                m = r["timings"][scope][key]
                times = " | ".join(f"{t:,.3f}" for t in m["ms"])
                print(
                    f"| {r['tier']} | {times} | {estimate(m['speed'])} | "
                    f"{estimate(m['control'])} | {m['status']} |"
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = summary(args.folder)
    if args.json:
        print(json.dumps(data, allow_nan=False, separators=(",", ":")))
    else:
        report(data)
