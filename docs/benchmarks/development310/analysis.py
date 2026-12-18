"""Compute paired wall-time intervals, CPU work and high-water memory."""

import json
from statistics import median

import numpy as np
from run import ARMS, CASES, HERE

SEED = 3102026
PAIRS = (("stock", "control"), ("stock", "current"), ("previous", "current"))
LABELS = ("SunPy gallery", "1,048,576 positions", "4,194,304 positions", "16,777,216 positions")


def summary(record):
    rounds = record["rounds"][1:]
    n = len(rounds)
    draw = np.random.default_rng(SEED).integers(n, size=(10000, n))
    rows = []
    for case, label in zip(CASES, LABELS, strict=True):

        def series(arm, key):
            return np.asarray([r["entries"][arm]["series"][case][key] for r in rounds])

        def ratio(a, b):
            samples = series(a, "wall_ns") / series(b, "wall_ns")
            lo, hi = np.percentile(np.median(samples[draw], axis=1), [2.5, 97.5])
            return [float(v) for v in (np.median(samples), lo, hi)]

        pairs = [ratio(a, b) for a, b in PAIRS]
        _, low, high = pairs[0]
        stable = low >= 0.95 and high <= 1.05

        def decision(mid, lo, hi):
            if not stable:
                return "Unstable control"
            if lo >= 100:
                return "At least 100×"
            if mid > 1.05 and lo > 1:
                return "Faster"
            if mid < 1 / 1.05 and hi < 1:
                return "Slower"
            return "Inconclusive"

        def elapsed(key):
            return [float(median(series(a, key))) / 1e6 for a in ARMS]

        rows.append(
            dict(
                label=label,
                case=case,
                stable=stable,
                wall=elapsed("wall_ns"),
                cpu=elapsed("cpu_ns"),
                rss=[
                    max(r["entries"][a]["series"][case]["peak_kib"] for r in record["rounds"])
                    / 1024
                    for a in ARMS
                ],
                ratios=pairs,
                decisions=[decision(*p) for p in pairs[1:]],
            )
        )
    return rows


def ci(p):
    return f"{p[0]:.3f}× [{p[1]:.3f}, {p[2]:.3f}]"


def report(path, run):
    report = json.loads(path.read_bytes())
    runner = report["plan"]["host"]
    sha = runner["revision"]
    rows = summary(report)
    print(f"""[Measured source](https://github.com/BowangLan/rastropy/tree/{sha}) ·
[Public run](https://github.com/BowangLan/rastropy/actions/runs/{run}) ·
[Raw timings]({path.name})

{runner["model"]}, one logical CPU. Wall times are medians in milliseconds.
Intervals are 95% bootstrap intervals for the median paired wall-time ratio.

| Work | Stock | Repeat | Previous | Current | Stock / current | Previous / current |
|---|---:|---:|---:|---:|---:|---:|""")
    for row in rows:
        times = " | ".join(f"{t:,.3f}" for t in row["wall"])
        gains = " | ".join(ci(p) for p in row["ratios"][1:])
        print(f"| {row['label']} | {times} | {gains} |")
    print("""
| Work | Stock / repeat | Against stock | Against previous |
|---|---|---|---|""")
    for row in rows:
        decisions = " | ".join(row["decisions"])
        print(f"| {row['label']} | {ci(row['ratios'][0])} | {decisions} |")
    print("""
Each cell below gives median CPU milliseconds and peak worker RSS in MiB.
Peaks include setup, earlier operations and the preflight.

| Work | Stock | Repeat | Previous | Current |
|---|---:|---:|---:|---:|""")
    for row in rows:
        cells = " | ".join(
            f"{c:,.2f} / {r:,.1f}" for c, r in zip(row["cpu"], row["rss"], strict=True)
        )
        print(f"| {row['label']} | {cells} |")


if __name__ == "__main__":
    print("""# One-CPU solar benchmark

[Protocol](METHOD.md) · [Parity and scope](PROOF.md)

Each build uses eight paired rounds following an unscored preflight.
Only the gallery measures the complete SunPy example. The other three
cases time Cartesian addition on prepared grids from that image.
A failed stock repeat check withholds both speed judgments for its row.
Treat the two campaigns independently.

## Expanded length range
""")
    pins = json.loads((HERE / "pins.json").read_bytes())
    report(HERE / "measurements.json", pins["measurements.json"]["run"])
    print("\n## Initial build\n")
    report(HERE / "initial.json", pins["initial.json"]["run"])
