"""Summarize all scored rounds with matched resamples across arms."""

import json

import numpy as np

from docs.benchmarks.development357.run import ARMS, BATCH, CLOCKS, HERE, INPUTS

NAMES = {"medium": "DR12Q superset", "large": "DR16Q main", "super": "DR16Q superset"}
LABELS = {"strip": "Header.strip()", "primary": "PrimaryHDU", "maps": "20 FITS maps"}
LABEL_ARMS = ("stock", "repeat", "previous", "current")


def records():
    return {tier: json.loads((HERE / f"{tier}.json").read_bytes()) for tier in INPUTS}


def summarize(doc):
    rounds = doc["rounds"][1:]
    assert len(rounds) == 20
    samples = np.random.default_rng(3572026).integers(0, 20, (10000, 20))

    def interval(x):
        estimates = np.median(x[samples], axis=1)
        lo, hi = np.quantile(estimates, [0.025, 0.975])
        return list(map(float, (np.median(x), lo, hi)))

    def analyze(clock):
        count = 1 if clock == "maps" else BATCH
        raw = (
            np.array(
                [
                    [
                        next(row["clocks"][clock] for row in block if row["arm"] == a)
                        for block in rounds
                    ]
                    for a in ARMS
                ],
                dtype=float,
            )
            / 1e9
            / count
        )
        stock, repeat, prior, both = raw[:, :, 0]
        control = interval(stock / repeat)

        def decision(x):
            center, lo, hi = x
            if control[1] < 0.95 or control[2] > 1.05:
                return "Unstable"
            if center > 1.05 and lo > 1:
                return "Faster"
            if center < 1 / 1.05 and hi < 1:
                return "Slower"
            return "Inconclusive"

        base = interval(stock / both)
        extra = interval(prior / both)

        def values(k):
            return dict(zip(LABEL_ARMS, map(float, np.median(raw[:, :, k], axis=1)), strict=True))

        return dict(
            times=values(0),
            cpu=values(1),
            control=control,
            stock=base,
            extra=extra,
            decision=decision(base),
            incremental=decision(extra),
        )

    return {key: analyze(key) for key in CLOCKS}


def results():
    return {t: summarize(doc) for t, doc in records().items()}


def report():
    docs = records()
    data = results()
    print("""# SDSS catalog headers and redshift maps

Times are medians in milliseconds per call or per job. The image constructor
includes stripping. The file job includes 20 image constructors. Do not add
the three timings. The Copy column enables only accelerated header copying. The Both
column adds structural header edits to that same wheel. See the [timing plan](METHOD.md)
and [scope and limitations](PROOF.md).

| Input | Clock | Stock | Stock repeat | Copy | Both |
|---|---|---:|---:|---:|---:|""")

    def entries():
        for tier, rows in data.items():
            for key, row in rows.items():
                yield f"| {NAMES[tier]} | {LABELS[key]} |", row

    for label, r in entries():
        print(label, *[f"{x * 1000:,.4f} |" for x in r["times"].values()])
    print("""
## Within-round speedups

Median ratio with 95% paired bootstrap interval. Ratios above one favor
the denominator. The control compares stock with its unmodified repeat.
Withhold both speedups if that interval exceeds the 5% tolerance.

| Input | Clock | Stock / repeat | Stock / both | Decision | Copy / both | Decision |
|---|---|---:|---:|---|---:|---|""")

    def fmt(x):
        v, lo, hi = x
        return f"{v:.3f} [{lo:.3f}, {hi:.3f}]"

    for label, r in entries():
        print(label, fmt(r["control"]), "|", end=" ")
        for key, flag in (("stock", "decision"), ("extra", "incremental")):
            estimate = fmt(r[key]) if r[flag] != "Unstable" else "—"
            print(estimate, "|", r[flag], "|", end=" " if key == "stock" else "\n")
    print("""
## Process CPU milliseconds

| Input | Clock | Stock | Stock repeat | Copy | Both |
|---|---|---:|---:|---:|---:|""")
    for label, r in entries():
        print(label, *[f"{x * 1000:,.4f} |" for x in r["cpu"].values()])
    print("""
## Input checks and resources

Every visit matched the reference output and the independent histogram.
Each peak is the maximum sampled worker high-water mark in MiB, including
warmup and prior checks. The controller computed the reference histogram
before launching the workers, so its high-water mark can also carry over.
All four readings agree on each host. These numbers cannot distinguish
memory use between arms. File sizes and column counts are in the plan.

| Raw observations | Rows binned | CPU | Stock | Stock repeat | Copy | Both |
|---|---:|---|---:|---:|---:|---:|""")
    for tier, doc in docs.items():
        rss = [
            max(row["peak_kib"] for block in doc["rounds"] for row in block if row["arm"] == a)
            / 1024
            for a in ARMS
        ]
        print(
            f"| [{NAMES[tier]}]({tier}.json) | {doc['oracle']['accepted']:,} | "
            f"{doc['host']['model']} |",
            *[f"{v:,.1f} |" for v in rss],
        )
    print()
    for tier, doc in docs.items():
        rev = doc["host"]["revision"]
        print(
            f"* {NAMES[tier]} at [`{rev[:9]}`](https://github.com/BowangLan/rastropy/commit/{rev})"
        )


if __name__ == "__main__":
    report()
