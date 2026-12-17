"""Replay 12 paired FITS trials per size with percentile bootstrap intervals."""

import argparse
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SIZES = {"medium": (2, 4), "large": (5, 32), "super": (17, 105)}
MODES = {
    "pipeline": ("kepler", "whole", "Kepler FITS to ECSV"),
    "input": ("kepler", "read", "Kepler reading and normalization"),
    "audit": ("hess", "whole", "H.E.S.S. file audit"),
}
CLOCKS = ("wall", "cpu")
PAIRS = ("AD", "AC", "CD")


def interval(values, indices):
    lo, hi = np.percentile(np.median(values[indices], axis=1), [2.5, 97.5])
    return [float(np.median(values)), float(lo), float(hi)]


def paired(rounds, section, i):
    if len(rounds) != 13 or not rounds[0]["warmup"] or any(r["warmup"] for r in rounds[1:]):
        raise ValueError("rounds")
    values = {arm: [] for arm in "ABCD"}
    initial = rounds[0]["samples"][0]["output"]
    for r in rounds:
        if sorted(row["arm"] for row in r["samples"]) != list("ABCD"):
            raise ValueError("pairing")
        for row in r["samples"]:
            if row["output"] != initial:
                raise ValueError("output mismatch")
            if not r["warmup"]:
                values[row["arm"]].append(row["timing"][section][i])
    samples = {key: np.array(v) for key, v in values.items()}
    if any(a.shape != (12,) or not np.all(a > 0) for a in samples.values()):
        raise ValueError("samples")
    indices = np.random.default_rng(2942026).integers(0, 12, (10000, 12))
    stock = interval(samples["A"] / samples["B"], indices)
    stable = stock[1] >= 0.95 and stock[2] <= 1.05
    ratios = {}
    for key in PAIRS:
        v = interval(samples[key[0]] / samples[key[1]], indices)
        status = "Inconclusive"
        if not stable:
            status = "Unstable control"
        elif v[1] >= 100:
            status = "Clears 100×"
        elif v[0] > 1.05 and v[1] > 1:
            status = "Faster"
        elif v[0] < 0.95 and v[2] < 1:
            status = "Slower"
        ratios[key] = dict(interval=v, status=status)
    return dict(
        ms={k: float(np.median(v) / 1e6) for k, v in samples.items()},
        stock=stock,
        stable=stable,
        ratios=ratios,
    )


def summary(folder):
    results = []
    for tier, (q, h) in SIZES.items():
        record = json.loads((folder / f"{tier}.json").read_bytes())
        if record["info"]["tier"] != tier:
            raise ValueError(tier)
        data = record["results"]
        result = dict(
            tier=tier,
            quarters=q,
            observations=h,
            peak=max(
                row["peak_kib"] for f in data.values() for r in f["rounds"] for row in r["samples"]
            ),
        )
        for key, (family, section, _) in MODES.items():
            rounds = data[family]["rounds"]
            result[key] = {clock: paired(rounds, section, i) for i, clock in enumerate(CLOCKS)}
        results.append(result)
    return results


def fmt(v):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*v)


def report(results):
    print("# Numeric FITS column measurements\n")
    print("Times include the work specified in the [protocol](METHOD.md).")
    print("Each row uses 12 paired rounds. A and B are independent calls to stock")
    print("Astropy in the same process. Medians are in milliseconds. Ratios are")
    print("paired medians with 95% percentile bootstrap intervals.\n")
    print("| Job | Kepler quarters | H.E.S.S. files | Process peak MiB |")
    print("|---|---:|---:|---:|")
    for row in results:
        tier = row["tier"]
        print(
            f"| [{tier}]({tier}.json) | {row['quarters']} | {row['observations']} "
            f"| {row['peak'] / 1024:.1f} |"
        )
    for key, (_, _, label) in MODES.items():
        print(f"\n## {label}\n")
        if key == "audit":
            print("C uses only the column scope. D uses the combined FITS scope.")
        elif key == "pipeline":
            print("C accelerates segmentation. D adds the column scope during input.")
        else:
            print("A, B and C use stock reading. D uses the column scope.")
        for clock in CLOCKS:
            print("\n### " + ("Wall time" if clock == "wall" else "Process CPU time") + "\n")
            print("| Tier | A | B | C | D | A/B control |")
            print("|---|---:|---:|---:|---:|---:|")
            for row in results:
                x = row[key][clock]
                medians = " | ".join(f"{x['ms'][k]:,.3f}" for k in "ABCD")
                print(f"| {row['tier']} | {medians} | {fmt(x['stock'])} |")
            print("\n| Tier | A/D | A/C | C/D |")
            print("|---|---:|---:|---:|")
            for row in results:
                estimates = row[key][clock]["ratios"]
                cells = " | ".join(
                    fmt(estimates[p]["interval"]) + " " + estimates[p]["status"] for p in PAIRS
                )
                print(f"| {row['tier']} | {cells} |")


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
