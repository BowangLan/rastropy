"""Paired batch-normalized estimates and stock controls for the SDSS trial."""

import json
from statistics import median

import numpy as np

from docs.benchmarks.development275.schedule import orders, require
from docs.benchmarks.development309.run import CASES, SIZES, batch, canonical, digest, expected
from docs.benchmarks.development359.run import ARMS, BLOCKS, HERE, PRIOR
from docs.benchmarks.development359.verify import REVISION

LABELS = {
    "survey": "FITS through ECSV",
    "mean": "Mean",
    "median": "Median",
    "std": "Standard deviation",
}
RUN = "https://github.com/BowangLan/rastropy/actions/runs/50566420647"
GIT = "https://github.com/BowangLan/rastropy/commit/"


def read(tier):
    return json.loads((HERE / (tier + ".json")).read_bytes())


def ratios(paired, indexes):
    lo, hi = np.percentile(np.median(paired[indexes], axis=1), [2.5, 97.5])
    return tuple(map(float, (median(paired), lo, hi)))


def verdict(interval, stable):
    ratio, low, high = interval
    if not stable:
        return "Unstable"
    if ratio > 1.05 and low > 1:
        return "Faster"
    if ratio < 0.95 and high < 1:
        return "Slower"
    return "Inconclusive"


def results(doc):
    tier = doc["tier"]
    visits = [doc["warmup"], *(r["arms"] for r in doc["samples"])]
    schedule = orders(ARMS, BLOCKS)
    require([r["order"] for r in doc["samples"]] == schedule, "round order")
    n = len(schedule)
    indexes = np.random.default_rng(2842026).integers(n, size=(10000, n))
    result = {}
    for case in CASES:
        wanted = digest(canonical(doc["gate"][case]))
        times = {}
        for a in ARMS:
            mode = "current" if a == "prior" else a
            values = []
            for i, visit in enumerate(visits):
                sample = visit[a][case]
                require(sample["output"] == wanted, "observation")
                require(sample["calls"] == ({} if i else expected(mode, tier, case)), "dispatch")
                require(sample["count"] == (batch(mode, tier, case) if i else 1), "batch")
                require(sample["wall"] > 0, "nonpositive duration")
                if i:
                    values.append(sample["wall"] / sample["count"])
            times[a] = np.array(values)
        stock = ratios(times["stock"] / times["current"], indexes)
        prior = ratios(times["prior"] / times["current"], indexes)
        control = ratios(times["stock"] / times["control"], indexes)
        stable = control[1] >= 0.95 and control[2] <= 1.05
        result[case] = dict(
            times={k: float(median(t)) / 1e6 for k, t in times.items()},
            stock=stock,
            prior=prior,
            control=control,
            stable=bool(stable),
            decision=verdict(stock, stable),
            incremental=verdict(prior, stable),
        )
    return result


def for_chart(m, *, base="stock"):
    score, low, high = m[base]
    times = m["times"]
    status = m["decision" if base == "stock" else "incremental"]
    note = {
        "Faster": "",
        "Inconclusive": "No clear gain",
        "Slower": "Slower",
        "Unstable": "Noisy repeat",
    }
    return dict(
        stock=times[base],
        previous=times["prior"],
        scoped=times["current"],
        ratio=score if m["stable"] else None,
        low=low,
        high=high,
        stable=m["stable"],
        note=note[status],
    )


def interval(values):
    mid, lo, hi = values
    return f"{mid:.3f}× [{lo:.3f}, {hi:.3f}]"


def comparison(m, key):
    return interval(m[key]) if m["stable"] else "Withheld"


def report():
    print(f"""# Jackknife estimates on SDSS DR12Q

[Astropy vs. Rust](README.md) · [Design](METHOD.md) · [Numerical contract](PROOF.md)
· [Prior build]({GIT}{PRIOR}) · [New build]({GIT}{REVISION}) · [Run]({RUN})

Each table gives median wall times in milliseconds and paired ratios
with 95% bootstrap intervals. Each row uses two stock processes and
two Rust wheels on one logical CPU. Both wheels enter and exit the
same scope and call the same Astropy public method. The previous
wheel processes one variance row at a time. The new one can process
several at once. The mean and median kernels are unchanged.

Inputs are observed redshift differences. A complete job reads the
catalog, applies cuts, computes all three estimates per bin and writes
ECSV. Prepared calls use only the subset indicated. Imports and Python
startup are outside the clock. Each size has a separate runner.""")
    docs = {tier: read(tier) for tier in SIZES}
    series = {tier: results(d) for tier, d in docs.items()}
    for case in CASES:
        print(f"""
## {LABELS[case]}

| Sample | Rows | Astropy | Prior | New | Astropy / new | Prior / new | Stock / repeat |
|---|---:|---:|---:|---:|---:|---:|---:|""")
        for tier, estimates in series.items():
            r = estimates[case]
            n = SIZES[tier][0 if case == "survey" else 2]
            t = r["times"]
            print(
                f"| [{tier}]({tier}.json) | {n:,} | {t['stock']:,.5f} | {t['prior']:,.5f} | "
                f"{t['current']:,.5f} | {comparison(r, 'stock')} | {comparison(r, 'prior')} | "
                f"{interval(r['control'])} |"
            )
    print("""
## Whole-process peak memory in MiB

These are cumulative process peaks, including setup and checks. Each
process runs the file job and the three prepared cases. Absolute memory
figures depend on the installed environment.

| Sample | CPU | Lanes available | Astropy | Repeat | Prior | New |
|---|---|---:|---:|---:|---:|---:|""")
    for tier, doc in docs.items():
        visits = [doc["warmup"], *(d["arms"] for d in doc["samples"])]
        rss = [max(row["rss_kib"] for v in visits for row in v[a].values()) / 1024 for a in ARMS]
        machine = doc["host"]["model"]
        lanes = doc["builds"]["current"]["jackknife_variance_lanes"]
        print(f"| {tier} | {machine} | {lanes} | " + " | ".join(f"{v:.1f}" for v in rss) + " |")
    print("""
Each comparison retains 12 paired rounds and one unscored warmup.
Stock / repeat must have its full interval within 0.95 to 1.05.
A gain requires a ratio above 1.05 and an interval above one. A loss
requires a ratio below 0.95 and an interval below one. Intervals use
10,000 whole-round bootstrap samples. Dividing table medians may give
a different ratio. Near-equal times for unchanged code can vary
between builds.

All timed results matched their own stock warmup. All exported files,
column values and prepared estimates also matched the earlier
[local reference](../development309/local.json). Each new wheel checked
every leave-one-out variance independently against NumPy before timing.
The [four-lane checks](independent.json) give the same row fingerprints.
These studies contribute no votes to the ten-project comparison.""")


if __name__ == "__main__":
    report()
