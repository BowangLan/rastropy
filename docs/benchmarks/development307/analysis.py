"""Recompute the four-arm paired timing estimates without loading the source catalogues."""

import argparse
import json
from pathlib import Path

from run import ARMS, BLOCKS, HERE, batches

from docs.benchmarks.development284.analysis import analyze, ci

CASES = ("match", "pairs", "field")


def read(tier):
    return json.loads((HERE / f"{tier}.json").read_bytes())[tier]


def estimate(doc, case):
    row = analyze(doc, case)
    tier = doc["tier"]
    row.update(tier=tier, case=case)
    label = {"match": "match and measure", "pairs": "matched offsets", "field": "field offsets"}[
        case
    ]
    row["title"] = f"{tier.capitalize()} · {label}"
    return row


def series():
    return summarize({t: read(t) for t in BLOCKS})


def summarize(docs):
    return [
        estimate(doc, case) for case in CASES for tier, doc in docs.items() if case in batches(tier)
    ]


def report(local=None):
    label = "Measurements at [4158895](https://github.com/BowangLan/rastropy/commit/4158895e2af4661f8f6993e2ea8e0de62c25ded5)"
    if local is None:
        docs = {t: read(t) for t in BLOCKS}
        heading = f"""{label} · Previous build from `5a9c1a7`

[Method](METHOD.md) · [Interactive results](results.html) · [Parity limits](PROOF.md)"""
        runner = "Each size uses a separate public runner."
    else:
        docs = local
        trial = next(iter(docs.values()))
        revision = trial["host"]["revision"]
        heading = f"Local measurements at {revision} against {trial['previous']}."
        runner = "Each size runs independent workers. Compare times within each row."
    print(f"""# ZTF catalogue matching and astrometric offsets

{heading}

Times are medians of per-batch means in milliseconds per call. Each
ratio is the median of paired ratios over complete rounds with a 95%
percentile bootstrap interval. Both stock processes run without Rastropy.
Both Rastropy builds enable the geometry scope. Comparisons are
within a row. These cases have no additional project weight.
""")
    rows = summarize(docs)
    for case, title in zip(
        CASES, ("Match and measure", "Prepared matched pairs", "Field offsets"), strict=True
    ):
        if not any(row["case"] == case for row in rows):
            continue
        print(f"## {title}\n")
        print(
            "| Case | Rounds | Stock | Control | Previous | Current | Stock/current "
            "| Previous/current | Stock/control | vs stock | vs previous |"
        )
        print("|---|---:|---:|---:|---:|---:|---|---|---|---|---|")
        for row in rows:
            if row["case"] != case:
                continue
            times = " | ".join(f"{1000 * row['seconds'][arm]:,.3f}" for arm in ARMS)
            ratios = " | ".join(map(ci, row["pairs"]))
            verdicts = " | ".join(
                p["decision"] if row["stable"] else "Unstable control" for p in row["pairs"][:2]
            )
            print(f"| {row['title']} | {row['rounds']} | {times} | {ratios} | {verdicts} |")
        print()
    print(f"""## Peak memory

Cumulative worker high-water marks in MiB, including warmup, setup and
correctness checks. Later measurements may include earlier allocations.
{runner}

| Raw data | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|""")
    for tier, doc in docs.items():
        visits = [doc["warmup"], *(r["arms"] for r in doc["samples"])]
        peaks = [
            max(v["rss_kib"] for visit in visits for batch in visit[arm].values() for v in batch)
            for arm in ARMS
        ]
        rss = " | ".join(f"{peak / 1024:,.1f}" for peak in peaks)
        print(f"| [{tier}]({tier}.json) | {doc['host']['model']} | {rss} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=Path, help="directory of unwrapped run.py files")
    folder = parser.parse_args().records
    report(
        None
        if folder is None
        else {
            t: json.loads((folder / f"{t}.json").read_bytes())
            for t in BLOCKS
            if (folder / f"{t}.json").exists()
        }
    )
