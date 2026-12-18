"""Summarize paired ZTF wall/CPU clocks, with independent repeat controls."""

import json
from pathlib import Path
from statistics import median

import numpy as np

from scripts.benchmark_charts import summarize

HERE = Path(__file__).resolve().parent
TIERS = ("medium", "large", "super")
ARMS = ("stock", "control", "current", "packed")
SEED = 3292026
TASKS = {
    "minimum": "Grouped minimum",
    "maximum": "Grouped maximum",
    "total": "Parquet to ECSV",
}


def read(tier):
    return json.loads((HERE / f"{tier}.json").read_bytes())


def summary(doc, task, cpu=False, arm="current"):
    records = doc["records"]
    if len(records) != 13:
        raise ValueError("Incomplete study")

    def times(a):
        return np.array([row["arms"][a]["ns"][task][int(cpu)] for row in records[1:]])

    stock, scoped, control = map(times, ("stock", arm, "control"))
    if any(np.any(x <= 0) for x in (stock, scoped, control)):
        raise ValueError("Invalid timing")
    result = summarize(stock, scoped, control, SEED)
    result["repeat"] = median(control) / 1e6
    result["control"] = median(stock / control)
    return result


def decision(m):
    if not m["stable"]:
        return "Unstable repeat"
    if m["low"] >= 100:
        return "Cleared 100×"
    if m["ratio"] > 1.05 and m["low"] > 1:
        return "Faster"
    return "Inconclusive"


def interval(m):
    return f"{m['ratio']:.3f}× [{m['low']:.3f}, {m['high']:.3f}]"


def clocks(docs, task, cpu=False):
    print(f"\n## {TASKS[task]} · {'CPU' if cpu else 'elapsed'} milliseconds\n")
    print(
        "| Size | Astropy | Repeat | Rastropy | Astropy / repeat | Astropy / Rastropy | Decision |"
    )
    print("|---|---:|---:|---:|---|---|---|")
    for tier, doc in docs.items():
        m = summary(doc, task, cpu)
        low, high = m["repeat_interval"]
        print(
            f"| {tier.title()} | {m['stock']:,.3f} | {m['repeat']:,.3f} | {m['scoped']:,.3f} | "
            f"{m['control']:.3f}× [{low:.3f}, {high:.3f}] | {interval(m)} | {decision(m)} |"
        )


def report():
    docs = {tier: read(tier) for tier in TIERS}
    doc = docs["medium"]
    url = "https://github.com/BowangLan/rastropy"
    print(f"""# ZTF peak-to-peak brightness

[Measured revision]({url}/tree/{doc["host"]["revision"]}) ·
[Hosted jobs]({url}/actions/runs/{doc["run"]}) ·
[Measurement protocol](METHOD.md) · [Parity](PROOF.md)

Each row uses a separate host, one logical CPU and 12 paired rounds after
a dispatch audit. Times are medians. Ratios are medians of paired ratios
with 95% bootstrap intervals. Only stable elapsed comparisons support
speedup claims. An unstable control retains the raw ratio here for audit.
Both calls are part of the complete job. The minimum always runs first.

| Size | Sources | Visits | NaNs | Selected | Host |
|---|---:|---:|---:|---:|---|""")
    for tier, doc in docs.items():
        data = doc["records"][0]["arms"]["stock"]["data"]
        counts = " | ".join(f"{data[k]:,}" for k in ("sources", "visits", "missing", "retained"))
        print(f"| [{tier.title()}]({tier}.json) | {counts} | {doc['host']['model']} |")
    for cpu in (False, True):
        for task in ("total", "minimum", "maximum"):
            clocks(docs, task, cpu)
    print("""
## Where the scoped job spends time

Median elapsed milliseconds per stage. Read includes quality filtering.
Group includes table construction. Export includes subtraction, selection
and scope exit. The total also includes scope entry. Medians need not add.

| Size | Read | Group | Minimum | Maximum | Export | Total |
|---|---:|---:|---:|---:|---:|---:|""")
    for tier, doc in docs.items():
        values = " | ".join(
            f"{summary(doc, key)['scoped']:,.3f}"
            for key in ("read", "group", "minimum", "maximum", "write", "total")
        )
        print(f"| {tier.title()} | {values} |")
    print("""
## Packed input

The optional LightCurves API keeps each object ID once. It has a
different interface and is excluded from the Astropy method charts.
The ratios below compare the complete job with the original table job.
The repeat test is the same as for the complete job above.

| Size | Packed wall ms | Astropy / packed | Decision | Packed CPU ms |
|---|---:|---|---|---:|""")
    for tier, doc in docs.items():
        m = summary(doc, "total", arm="packed")
        cpu = summary(doc, "total", True, "packed")
        print(
            f"| {tier.title()} | {m['scoped']:,.3f} | {interval(m)} | {decision(m)} | "
            f"{cpu['scoped']:,.3f} |"
        )
    print("""
## Peak RSS in MiB

Maximum over the twelve timed processes in each arm, including setup and
post-run validation. The dispatch audit is excluded.

| Size | Astropy | Repeat | Rastropy | Packed |
|---|---:|---:|---:|---:|""")
    for tier, doc in docs.items():
        values = [max(r["arms"][a]["peak_kib"] for r in doc["records"][1:]) / 1024 for a in ARMS]
        print(f"| {tier.title()} | " + " | ".join(f"{x:,.1f}" for x in values) + " |")


if __name__ == "__main__":
    report()
