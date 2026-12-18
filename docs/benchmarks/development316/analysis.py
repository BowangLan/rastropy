"""Matched comparisons, using one resampled set of rows for all arms."""

import json
from statistics import median

import numpy as np
from run import ARMS, HERE, SIZES

REVISION = "2889830d66810e89ed38492af312e6c61146c807"
JOB = 50222376772
WEB = "https://github.com/BowangLan/rastropy"
LABEL = dict(guide="SDSS guide", fit="Fit and residual", basis="Basis matrix", values="Evaluation")


def read(tier):
    return json.loads((HERE / f"{tier}.json").read_bytes())


def summary(doc, key, *, solar_rounds=12):
    rows = doc["rounds"][1:]
    if not doc["complete"] or len(rows) != (32 if doc["tier"] == "guide" else solar_rounds):
        raise ValueError("missing observations")

    def clock(arm, field="wall"):
        return np.array([r["samples"][arm][key][field] / r["samples"][arm][key]["n"] for r in rows])

    idx = np.random.default_rng(3162026).integers(len(rows), size=(10000, len(rows)))

    def ratio(arm, target="current"):
        paired = clock(arm) / clock(target)
        lo, hi = np.percentile(np.median(paired[idx], axis=1), [2.5, 97.5])
        return tuple(map(float, (np.median(paired), lo, hi)))

    control = ratio("stock", "control")
    stable = 0.95 <= control[1] <= control[2] <= 1.05

    def decide(t):
        if not stable:
            return "Unstable control"
        if t[0] > 1.05 and t[1] > 1.0:
            return "Faster"
        if t[0] < 0.95 and t[2] < 1.0:
            return "Slower"
        return "Inconclusive"

    stock = ratio("stock")
    previous = ratio("previous")
    return dict(
        ms={arm: median(clock(arm)) / 1e6 for arm in ARMS},
        cpu={arm: median(clock(arm, "cpu")) / 1e6 for arm in ARMS},
        stock=stock,
        previous=previous,
        control=control,
        stable=stable,
        decision=decide(stock),
        incremental=decide(previous),
        host=doc["host"]["model"],
    )


def results():
    for tier in SIZES:
        doc = read(tier)
        for key in ("guide",) if tier == "guide" else ("fit", "values", "basis"):
            yield tier, key, summary(doc, key)


def fmt(ratio):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*ratio)


def times(values):
    return " | ".join(f"{values[a]:.4f}" for a in ARMS)


def main():
    rows = list(results())
    print(f"""# Spectroscopy measurements

[Protocol](METHOD.md) · [Timed revision]({WEB}/tree/{REVISION}) ·
[Four hosted jobs]({WEB}/actions/runs/{JOB}) · [Parity limits](PROOF.md)

## Elapsed milliseconds

Each row gives medians per invocation. Stock and repeat use unmodified
Astropy. Previous enables the nonlinear Jacobian. Current adds polynomial
values and direct basis matrices on the same wheel. The SDSS guide
includes two PNGs. Solar fits include subtraction. The last two
operations for each size are separate measurements of a prepared model.

| Size | Task | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|""")
    for tier, key, m in rows:
        print(f"| [{tier}]({tier}.json) | {LABEL[key]} | {times(m['ms'])} |")
    print("""
## Paired ratios and 95% bootstrap intervals

Each size ran on one logical CPU. The guide has 32 paired rounds and
each solar cut has 12. A ratio above one favors the current scope.
Each decision requires a stable stock repeat. For an unstable control
the raw estimate is descriptive only.

| Size | Task | Stock / current | Previous / current | Stock / repeat | vs stock | vs previous |
|---|---|---|---|---|---|---|""")
    for tier, key, m in rows:
        a, b, c = (fmt(m[name]) for name in ("stock", "previous", "control"))
        print(f"| {tier} | {LABEL[key]} | {a} | {b} | {c} | {m['decision']} | {m['incremental']} |")
    print("""
## CPU milliseconds

| Size | Task | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|""")
    for tier, key, m in rows:
        print(f"| {tier} | {LABEL[key]} | {times(m['cpu'])} |")
    print("""
## Peak process memory in MiB

Each peak covers all tasks in that process, including warmup and validation.

| Size | CPU | Stock | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|""")
    for tier in SIZES:
        doc = read(tier)
        peaks = [
            max(v["peak"] for r in doc["rounds"] for v in r["samples"][arm].values()) / 1024
            for arm in ARMS
        ]
        print(
            f"| {tier} | {doc['host']['model']} | " + " | ".join(f"{p:.1f}" for p in peaks) + " |"
        )


if __name__ == "__main__":
    main()
