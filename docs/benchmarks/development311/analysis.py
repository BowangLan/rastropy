"""Paired M17 timings, anchored to the full eight-image example."""

import json
from statistics import median

import numpy as np
from run import ARMS, HERE

TIERS = ("medium", "large", "super")
LABELS = ("2 tiles", "4 tiles", "8 tiles · guide")
PAIRS = (("stock", "control"), ("stock", "current"), ("previous", "current"))


def decide(reference, ratio):
    if reference[1] < 0.95 or reference[2] > 1.05:
        return "Unstable repeat"
    middle, low, high = ratio
    if low >= 100:
        return "At least 100×"
    if middle > 1.05 and low > 1:
        return "Faster"
    if middle < 1 / 1.05 and high < 1:
        return "Slower"
    return "Inconclusive"


def analyze(record):
    groups = [r["entries"] for r in record["rounds"][1:]]
    n = len(groups)
    draw = np.random.default_rng(3112026).integers(0, n, size=(10000, n))

    def data(arm, field):
        clocks = [r[arm]["clocks"] for r in groups]
        return np.array([c["stages"][-1] if field == "final" else c[field] for c in clocks])

    result = {}
    for field in ("wall", "final"):
        arrays = {a: data(a, field) for a in ARMS}
        times = {a: float(median(t)) / 1e9 for a, t in arrays.items()}
        ratios = []
        for top, bottom in PAIRS:
            values = arrays[top] / arrays[bottom]
            estimates = np.median(values[draw], axis=1)
            lo, hi = np.percentile(estimates, [2.5, 97.5])
            ratios.append([float(x) for x in (np.median(values), lo, hi)])
        result[field] = dict(
            seconds=times, ratios=ratios, decisions=[decide(ratios[0], r) for r in ratios[1:]]
        )
    result["cpu"] = {a: float(median(data(a, "cpu"))) / 1e9 for a in ARMS}
    result["rss"] = {a: float(max(data(a, "rss_kib"))) / 1024 for a in ARMS}
    return result


def results():
    return {tier: analyze(json.loads((HERE / (tier + ".json")).read_bytes())) for tier in TIERS}


def record_ratio(x):
    return f"{x[0]:.3f}× [{x[1]:.3f}, {x[2]:.3f}]"


def main():
    data = results()
    pins = json.loads((HERE / "pins.json").read_bytes())
    print(f"""# Timing the M17 mosaics

[Source](https://github.com/BowangLan/rastropy/tree/{pins["revision"]}) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/{pins["run"]}) ·
[Protocol](METHOD.md) · [Assumptions and checks](PROOF.md)

Each row compares four processes per round on the same logical CPU.
Times are median seconds over eight rounds. Ratios are medians of within-round
wall-time ratios with 95% bootstrap intervals. The previous build includes
WCS header preparation, projection, mapping reuse and Rust interpolation.
Both accelerated arms use one worker. Only the complete eight-tile guide counts
as a selected workflow. The last pass is already included in the total.
""")
    for field, title in (
        ("wall", "Full elapsed time"),
        ("final", "Last pass with background matching"),
    ):
        print(f"""## {title}

| Input | Astropy | Repeat | Previous | Current | Astropy / current | Previous / current |
|---|---:|---:|---:|---:|---|---|""")
        for t, label in zip(TIERS, LABELS, strict=True):
            row = data[t][field]
            times = " | ".join(f"{row['seconds'][a]:.4f}" for a in ARMS)
            scores = " | ".join(record_ratio(v) for v in row["ratios"][1:])
            print(f"| [{label}]({t}.json) | {times} | {scores} |")
        print("""
| Input | Astropy / repeat | Against stock | Against previous |
|---|---|---|---|""")
        for t, label in zip(TIERS, LABELS, strict=True):
            row = data[t][field]
            print(
                f"| {label} | {record_ratio(row['ratios'][0])} | {' | '.join(row['decisions'])} |"
            )
        print()
    print("""## CPU and memory

Each cell gives median process CPU seconds during the complete measurement
and the highest measured worker RSS in MiB. RSS includes interpreter setup
and observation of results. Each tier used a separate runner.

| Input | CPU model | Astropy | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|""")
    for t, label in zip(TIERS, LABELS, strict=True):
        cpu = json.loads((HERE / (t + ".json")).read_bytes())["plan"]["host"]["model"]
        cells = " | ".join(f"{data[t]['cpu'][a]:.3f} / {data[t]['rss'][a]:.1f}" for a in ARMS)
        print(f"| {label} | {cpu} | {cells} |")


if __name__ == "__main__":
    main()
