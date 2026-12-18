"""Paired M17 timings, anchored to the full eight-image example."""

import json
from fractions import Fraction
from math import comb
from statistics import median

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development352.run import ARMS, HERE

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


def exact_interval(values):
    """Count all ordered draws by the fourth and fifth ranks of eight."""
    values = sorted(values)
    require(len(values) == 8, "sample size")
    mass = []
    for i, left in enumerate(values):
        # Both middle ranks equal i iff at most three ranks lie on either side.
        diagonal = sum(
            comb(8, m) * comb(8 - m, n) * i**m * (7 - i) ** n for m in range(4) for n in range(4)
        )
        mass.append((left, diagonal))
        for j in range(i + 1, 8):
            # Pick four positions for the lower half, whose maximum must be i.
            # The other four have minimum j. Count ranks even when times tie.
            lower = (i + 1) ** 4 - i**4
            upper = (8 - j) ** 4 - (7 - j) ** 4
            mass.append(((left + values[j]) / 2, comb(8, 4) * lower * upper))
    require(sum(n for _, n in mass) == 8**8, "resampling mass")

    def quantile(numerator):
        cumulative = 0
        for value, weight in sorted(mass):
            cumulative += weight
            if 40 * cumulative >= numerator * 8**8:
                return float(value)
        raise ValueError("missing quantile")

    return float(median(values)), quantile(1), quantile(39)


def analyze(record):
    groups = [r["entries"] for r in record["rounds"][1:]]
    n = len(groups)
    draw = np.random.default_rng(3112026).integers(0, n, size=(10000, n))

    def data(arm, field):
        clocks = [r[arm]["clocks"] for r in groups]
        if field in ("first", "final"):
            return np.array([c["stages"][0 if field == "first" else -1] for c in clocks])
        return np.array([c[field] for c in clocks])

    result = {}
    for field in ("wall", "first", "final"):
        arrays = {a: data(a, field) for a in ARMS}
        times = {a: float(median(t)) / 1e9 for a, t in arrays.items()}
        ratios = []
        exact = []
        for top, bottom in PAIRS:
            exact.append(
                exact_interval(
                    Fraction(int(n), int(d))
                    for n, d in zip(arrays[top], arrays[bottom], strict=True)
                )
            )
            values = arrays[top] / arrays[bottom]
            estimates = np.median(values[draw], axis=1)
            lo, hi = np.percentile(estimates, [2.5, 97.5])
            ratios.append([float(x) for x in (np.median(values), lo, hi)])
        result[field] = dict(
            seconds=times,
            ratios=ratios,
            exact=exact,
            exact_decisions=[decide(exact[0], r) for r in exact[1:]],
            decisions=[decide(ratios[0], r) for r in ratios[1:]],
        )
    result["cpu"] = {a: float(median(data(a, "cpu"))) / 1e9 for a in ARMS}
    result["rss"] = {a: float(max(data(a, "rss_kib"))) / 1024 for a in ARMS}
    result["bounded"] = groups[0]["current"]["status"]["bounded"]
    return result


def results():
    return {tier: analyze(json.loads((HERE / (tier + ".json")).read_bytes())) for tier in TIERS}


def record_ratio(x):
    return f"{x[0]:.3f}× [{x[1]:.3f}, {x[2]:.3f}]"


def main():
    data = results()
    pins = json.loads((HERE / "pins.json").read_bytes())
    print(f"""# M17 mosaics with a bounded geometric return test

[Source](https://github.com/BowangLan/rastropy/tree/{pins["revision"]}) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/{pins["run"]}) ·
[Protocol](METHOD.md) · [Assumptions and checks](PROOF.md)

Each row compares four processes per round on the same logical CPU.
Times are median seconds over eight rounds. Ratios are medians of within-round
wall-time ratios with 95% bootstrap intervals. The previous settings include
WCS header preparation, projection, mapping reuse and Rust interpolation.
Both accelerated arms use the same wheel and one worker. Current adds
`bounded_roundtrip=True`. Only the complete eight-tile guide counts as a
selected workflow. Both pass clocks are nested inside the total. A failed
stock repeat check withholds both speed claims even though the raw ratios
remain visible.
""")
    for field, title in (
        ("wall", "Full elapsed time"),
        ("first", "First pass with new coordinates"),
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

    print("\n## Positions checked by the bounded path per job\n")
    print("|Input|Positions on first pass|Grid reuses|\n|---|---:|---:|")
    for t, label, hits in zip(TIERS, LABELS, (2, 4, 16), strict=True):
        print(f"| {label} | {data[t]['bounded']:,} | {hits} |")

    print("""
## Sensitivity to the number of resamples

The protocol above uses 10,000 random draws. For comparison the following
intervals count all 16,777,216 ordered resamples of the same eight rounds,
using rational ratios before rounding. Endpoints are the first values at
which the cumulative probability reaches 2.5% or 97.5%. This additional
check leaves the original estimates and decision rule in place.

|Tiles|Clock|Stock / repeat|Stock / current|Previous / current|Same decisions|
|---:|---|---|---|---|---|""")
    for t, n in zip(TIERS, (2, 4, 8), strict=True):
        for field in ("wall", "first", "final"):
            row = data[t][field]
            values = " | ".join(record_ratio(v) for v in row["exact"])
            same = "Yes" if row["decisions"] == row["exact_decisions"] else "No"
            print(f"| {n} | {field} | {values} | {same} |")


if __name__ == "__main__":
    main()
