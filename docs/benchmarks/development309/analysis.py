"""Recompute wall ratios without reading the survey file."""

import argparse
import json
from pathlib import Path
from statistics import median

import numpy as np
from run import ARMS, BLOCKS, CASES, HERE

PAIRS = (("stock", "current"), ("stream", "current"), ("stock", "control"))
NAMES = dict(survey="FITS through ECSV", mean="Mean", median="Median", std="Standard deviation")


def read(tier):
    return json.loads((HERE / f"{tier}.json").read_bytes())[tier]


def estimates(times):
    n = len(times["stock"])
    draw = np.random.default_rng(2842026).integers(n, size=(10000, n))
    result = []
    for a, b in PAIRS:
        observations = np.asarray(times[a]) / times[b]
        ratio = float(np.median(observations))
        draws = np.median(observations[draw], axis=1)
        low, high = map(float, np.percentile(draws, [2.5, 97.5]))
        if b == "control":
            decision = "Stable" if low >= 0.95 and high <= 1.05 else "Unstable"
        elif ratio > 1.05 and low > 1:
            decision = "Faster"
        elif ratio < 0.95 and high < 1:
            decision = "Regression"
        else:
            decision = "Inconclusive"
        result.append(dict(ratio=ratio, low=low, high=high, decision=decision))
    return result


def ci(p):
    return f"{p['ratio']:.3f}× [{p['low']:.3f}, {p['high']:.3f}]"


def summarize(docs):
    results = []
    for case in CASES:
        for tier, doc in docs.items():

            def per_call(row, arm):
                info = row["arms"][arm][case]
                return info["wall"] / info["count"]

            times = {arm: [per_call(row, arm) for row in doc["samples"]] for arm in ARMS}
            pairs = estimates(times)
            results.append(
                dict(
                    tier=tier,
                    case=case,
                    rounds=len(doc["samples"]),
                    pairs=pairs,
                    stable=pairs[-1]["decision"] == "Stable",
                    seconds={a: median(t) / 1e9 for a, t in times.items()},
                )
            )
    return results


def peaks(doc):
    visits = [doc["warmup"], *(r["arms"] for r in doc["samples"])]
    return {
        arm: max(v["rss_kib"] for visit in visits for v in visit[arm].values()) / 1024
        for arm in ARMS
    }


def report(docs, local=False):
    revision = next(iter(docs.values()))["host"]["revision"]
    prefix = "../" if local else ""
    campaign = " · local validation" if local else ""
    print(f"""# Jackknife estimates on SDSS DR12Q{campaign}

[Measured source](https://github.com/BowangLan/rastropy/commit/{revision}) ·
[Protocol]({prefix}METHOD.md) ·
[Main comparison]({prefix}results.html) · [Parity limits]({prefix}PROOF.md)

Times are medians in milliseconds per call. Ratios summarize paired
rounds and show 95% bootstrap intervals. Each size uses a separate
runner. Stream uses `np.delete` for each observation. The current
build includes entering and leaving the acceleration scope.
The first comparison includes opening the full FITS file and writing
a new ECSV table. Each remaining comparison uses a prepared sample.
""")
    rows = summarize(docs)
    for name, label in NAMES.items():
        print(f"## {label}\n")
        print(
            "| Sample | Rounds | Stock | Control | Stream | Current | Stock/current | "
            "Stream/current | Stock/control | vs stock | vs stream |"
        )
        print("|---|---:|---:|---:|---:|---:|---|---|---|---|---|")
        for row in rows:
            if row["case"] != name:
                continue
            times = " | ".join(f"{1000 * row['seconds'][arm]:,.3f}" for arm in ARMS)
            ratios = " | ".join(map(ci, row["pairs"]))
            verdicts = " | ".join(
                p["decision"] if row["stable"] else "Unstable control" for p in row["pairs"][:2]
            )
            print(f"| {row['tier']} | {row['rounds']} | {times} | {ratios} | {verdicts} |")
        print()
    print("""## Peak memory

Maximum recorded worker RSS in MiB includes warmup, setup, previous
visits and checks. Values measure complete processes.

| Raw data | CPU | Stock | Control | Stream | Current |
|---|---|---:|---:|---:|---:|""")
    for tier, doc in docs.items():
        values = peaks(doc)
        rss = " | ".join(f"{values[a]:,.1f}" for a in ARMS)
        print(f"| [{tier}]({tier}.json) | {doc['host']['model']} | {rss} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=Path)
    parser.add_argument("--local", action="store_true")
    args = parser.parse_args()
    folder = HERE / "validation" if args.local else args.records
    report(
        {tier: read(tier) for tier in BLOCKS}
        if folder is None
        else {
            t: json.loads((folder / f"{t}.json").read_bytes())
            for t in BLOCKS
            if (folder / f"{t}.json").exists()
        },
        local=args.local,
    )
