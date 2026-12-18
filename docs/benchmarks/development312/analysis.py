"""Recompute the solar atlas comparison from process records."""

import argparse
import json
from statistics import median

import numpy as np
from run import ARMS, HERE, SEED
from work import CASES, SIZES, TIERS

LABELS = ("Line profile", "Three derivatives", "Broad profile", "Fit all windows")
PAIRS = (("stock", "current"), ("stock", "control"))


def decision(speed, repeat):
    if repeat[1] < 0.95 or repeat[2] > 1.05:
        return "Unstable repeat"
    mid, lo, hi = speed
    if lo >= 100:
        return "At least 100×"
    if lo > 1 and mid > 1.05:
        return "Faster"
    if hi < 1 and mid < 1 / 1.05:
        return "Slower"
    return "Inconclusive"


def analyze(data):
    visits = [g["entries"] for g in data["rounds"][1:]]
    n = len(visits)
    draws = np.random.default_rng(SEED).integers(n, size=(10000, n))

    def interval(x, y):
        v = x / y
        low, high = np.percentile(np.median(v[draws], axis=1), [2.5, 97.5])
        return [float(t) for t in (np.median(v), low, high)]

    result = {}
    for case in CASES:
        wall = {}
        cpu = {}
        count = visits[0]["stock"]["tasks"][case]["count"]
        for arm in ARMS:
            series = [visit[arm]["tasks"][case] for visit in visits]
            wall[arm] = np.array([b["wall"] for b in series])
            cpu[arm] = median(b["cpu"] for b in series) / count / 1e6
        speed, repeat = [interval(wall[a], wall[b]) for a, b in PAIRS]
        result[case] = dict(
            ms={k: float(median(v)) / count / 1e6 for k, v in wall.items()},
            cpu=cpu,
            speed=speed,
            repeat=repeat,
            verdict=decision(speed, repeat),
        )
    result["peak"] = {a: max(v[a]["peak_kib"] for v in visits) / 1024 for a in ARMS}
    result["fit_gate"] = data["rounds"][0]["entries"]["current"]["tasks"]["fit"]
    return result


def results(folder=HERE):
    return {t: analyze(json.loads((folder / (t + ".json")).read_bytes())) for t in TIERS}


def fmt(triple):
    return f"{triple[0]:.3f}× [{triple[1]:.3f}, {triple[2]:.3f}]"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--initial", action="store_true")
    first = parser.parse_args().initial
    folder = HERE / "initial" if first else HERE
    link = "../" if first else ""
    measures = results(folder)
    pins = json.loads((folder / "pins.json").read_bytes())
    print(f"""# Gaussian profiles and nonlinear fits on observed spectra

[Measured code](https://github.com/BowangLan/rastropy/tree/{pins["revision"]}) ·
[Hosted measurements](https://github.com/BowangLan/rastropy/actions/runs/{pins["run"]}) ·
[Protocol]({link}METHOD.md) · [Parity checks]({link}PROOF.md)

Each row uses 12 paired rounds on one logical CPU. Times are medians
in milliseconds per operation. The two ratios use within-round wall
times and 95% bootstrap intervals. A repeat interval extending beyond
0.95–1.05 invalidates both speed and slowdown claims on that row.
The primary outcome is one complete set of window fits. Prepared
operations are separate measurements.
""")
    for idx in (3, 0, 1, 2):
        print(f"""## {LABELS[idx]}

| Samples | Astropy ms | Rastropy ms | Astropy / Rastropy | Astropy / repeat | Verdict |
|---|---:|---:|---|---|---|""")
        for t, r in measures.items():
            b = r[CASES[idx]]
            print(
                f"| [{SIZES[t]:,}]({t}.json) | {b['ms']['stock']:,.3f} | "
                f"{b['ms']['current']:,.3f} | {fmt(b['speed'])} | "
                f"{fmt(b['repeat'])} | {b['verdict']} |"
            )
        print()
    print("""## Solver behavior and resources

Solved counts converged fits out of all windows. All windows remain in
the elapsed times and output checks, including failures to converge.
The native call counts come from unscored validation. Peak RSS in MiB
covers each worker's full lifetime across all four tasks and checks.
The CPU columns give median process CPU milliseconds for the fit survey.

| Rows | Solved | Warnings | Profiles | Derivatives | Stock CPU | New CPU | Stock RSS | New RSS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|""")
    for t, r in measures.items():
        gate = r["fit_gate"]
        s = gate["solver"]
        p = gate["route"]
        cpu = r["fit"]["cpu"]
        peak = r["peak"]
        print(
            f"| {SIZES[t]:,} | {s['successes']}/{s['windows']} | {gate['warnings']} | "
            f"{p['lines']:,} | {p['derivatives']:,} | {cpu['stock']:,.2f} | "
            f"{cpu['current']:,.2f} | {peak['stock']:.1f} | {peak['current']:.1f} |"
        )
    print("\nEach input size ran on its own host.\n")
    for t in TIERS:
        model = json.loads((folder / (t + ".json")).read_bytes())["plan"]["host"]["model"]
        print(f"* {SIZES[t]:,} samples on {model}")


if __name__ == "__main__":
    main()
