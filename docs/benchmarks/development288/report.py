"""Summarize the archived Fermi runs or a fresh set of local records."""

import argparse
from pathlib import Path

import numpy as np
from run import ARMS, BLOCKS, HERE

from benchmarks.fermi_flags import SELECTED, SIZES

CASES = {
    "table": "Table.read",
    "product": "FITS selection and export",
    "select": "Selection only",
    "write": "Write only",
}
PAIRS = (("stock", "current"), ("previous", "current"), ("stock", "control"))


def estimate(times):
    rng = np.random.default_rng(2842026)
    n = len(times["stock"])
    idx = rng.integers(0, n, (10_000, n))
    pairs = []
    for a, b in PAIRS:
        values = np.array(times[a]) / times[b]
        ratio = float(np.median(values))
        low, high = map(float, np.percentile(np.median(values[idx], axis=1), (2.5, 97.5)))
        decision = "Inconclusive"
        if b == "control":
            decision = "Stable" if low >= 0.95 and high <= 1.05 else "Unstable"
        elif ratio > 1.05 and low > 1:
            decision = "Faster"
        elif ratio < 0.95 and high < 1:
            decision = "Regression"
        pairs.append(dict(ratio=ratio, low=low, high=high, decision=decision))
    return pairs


def elapsed(arm, case):
    if case in ("table", "product"):
        return arm[case]["wall"]
    product = arm["product"]
    return product["select"] if case == "select" else product["wall"] - product["select"]


def series(docs):
    rows = []
    for case, label in CASES.items():
        for tier, doc in docs.items():
            times = {arm: [elapsed(r["arms"][arm], case) for r in doc["samples"]] for arm in ARMS}
            seconds = {k: float(np.median(v)) / 1e9 for k, v in times.items()}
            pairs = estimate(times)
            rows.append(
                dict(
                    case=case,
                    tier=tier,
                    rounds=len(doc["samples"]),
                    title=f"{tier.capitalize()} · {label}",
                    pairs=pairs,
                    seconds=seconds,
                    stable=pairs[-1]["decision"] == "Stable",
                )
            )
    return rows


def load(folder):
    from verify import validate

    docs = {}
    for tier in BLOCKS:
        file = HERE / f"{tier}.json" if folder is None else folder / tier / "record.json"
        if not file.exists() and folder is not None:
            continue
        docs[tier] = validate(file, tier, archive=folder is None)
    if not docs or len({d["host"]["revision"] for d in docs.values()}) != 1:
        raise ValueError("missing or mixed measurements")
    return docs


def report(docs):
    trial = next(iter(docs.values()))
    print(f"""# Fermi LAT binary tables

Revision `{trial["host"]["revision"]}` and previous `{trial["previous"]}`.
These are in-process medians in milliseconds, including local file I/O.
Ratios are medians of paired wall times with 95% bootstrap intervals.
Compare within a row. Each tier uses one logical CPU. The two stock
processes run without Rastropy. A control interval outside the required
range invalidates both speed verdicts.
""")
    rows = series(docs)
    for case, label in CASES.items():
        if case == "select":
            print("""The next two sets of rows split the export operation at the call
to the writer. They share the same trials. Ratios need not add, and
each stage must pass its own stock control.
""")
        print(f"## {label}\n")
        print(
            "| Size | Rounds | Stock | Control | Previous | Current | Stock/current "
            "| Previous/current | Stock/control | vs stock | vs previous |"
        )
        print("|---|---:|---:|---:|---:|---:|---|---|---|---|---|")
        for r in rows:
            if r["case"] != case:
                continue
            wall = " | ".join(f"{r['seconds'][a] * 1000:,.3f}" for a in ARMS)
            ratios = " | ".join(
                f"{p['ratio']:.3f}× [{p['low']:.3f}, {p['high']:.3f}]" for p in r["pairs"]
            )
            decisions = " | ".join(
                p["decision"] if r["stable"] else "Unstable control" for p in r["pairs"][:2]
            )
            print(f"| {r['tier']} | {r['rounds']} | {wall} | {ratios} | {decisions} |")
        print()
    print("""## Cumulative worker peak memory

MiB including setup and validation. Sizes are overlapping prefixes.
Full reads include all 23 columns. The input and selected row counts
refer to the export operation.

| Size | Input | Selected | CPU | Stock | Control | Previous | Current |
|---|---:|---:|---|---:|---:|---:|---:|""")
    for name, d in docs.items():
        visits = [d["warmup"], *(r["arms"] for r in d["samples"])]
        peaks = " | ".join(
            f"{max(v[a][case]['rss'] for v in visits for case in ('table', 'product')) / 1024:,.1f}"
            for a in ARMS
        )
        print(f"| {name} | {SIZES[name]:,} | {SELECTED[name]:,} | {d['host']['model']} | {peaks} |")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fresh", type=Path, help="Output directory from measure.sh")
    report(load(cli.parse_args().fresh))
