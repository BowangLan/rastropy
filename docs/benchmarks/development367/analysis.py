"""Summarize every paired visit and show the separate copy and text contributions."""

from statistics import median

import numpy as np

from docs.benchmarks.development359.analysis import ratios, verdict
from docs.benchmarks.development363.analysis import PROJECT, estimate, for_chart
from docs.benchmarks.development367.study import ARMS, CLOCKS, SEED, TASKS, TRIALS
from docs.benchmarks.development367.verify import REVISION, RUN, check_samples, read

__all__ = ["for_chart", "results", "report"]

TITLES = {
    "standard": "DR12 prefix",
    "medium": "DR12 superset",
    "large": "DR16 main",
    "super": "DR16 superset",
}
LABELS = dict(
    catalog="File → Table",
    table="Table(rows)",
    retained="File → FITS columns",
    close="hdus.close()",
)
TABLE_KEYS = ("catalog", "table")


def consistent(control):
    return control[1] >= 0.95 and control[2] <= 1.05


def results(doc):
    check_samples(doc)
    obs = doc["samples"]
    n = len(obs)
    indexes = np.random.default_rng(SEED).integers(n, size=(10000, n))
    scores = {}
    for key in CLOCKS:
        raw = {
            unit: {arm: np.array([r["arms"][arm]["times"][key][unit] for r in obs]) for arm in ARMS}
            for unit in ("cpu", "wall")
        }
        ms = {
            unit: {k: float(median(a)) / 1e6 for k, a in rows.items()} for unit, rows in raw.items()
        }
        wall = raw["wall"]
        control = ratios(wall["stock"] / wall["repeat"], indexes)
        extra = ratios(wall["copies"] / wall["current"], indexes)
        stable = consistent(control) and (key in TABLE_KEYS or consistent(extra))
        pair = ratios(wall["stock"] / wall["current"], indexes)
        score = dict(
            times=ms["wall"],
            cpu=ms["cpu"],
            rounds=n,
            control=control,
            stable=stable,
            paired=pair,
            decision=verdict(pair, stable),
            cpu_ratio=ratios(raw["cpu"]["stock"] / raw["cpu"]["current"], indexes),
        )
        if key in TABLE_KEYS:
            score["copy"] = ratios(wall["stock"] / wall["copies"], indexes)
            score["after"] = extra
            for label in ("copy", "after"):
                score[label + "_decision"] = verdict(score[label], stable)
        else:
            score["native_repeat"] = extra
        scores[key] = score
    return scores


def interval(values):
    # Keep both sides of the ±5% repeat rule visible after formatting.
    center, low, high = values
    return f"{center:.3f}× [{low:.6f}, {high:.6f}]"


def show(row, key):
    return f"{estimate(row, key)} · {row[key + '_decision']}"


def report():
    info = read("standard")["host"]
    print(f"""# Importing SDSS catalogs with Astropy and Rastropy

[Charts](README.md) · [Protocol and input files](METHOD.md) · [Parity checks](PROOF.md)
· [Measured revision]({PROJECT}/tree/{REVISION}) · [Run]({PROJECT}/actions/runs/{RUN})

**Start with the file rows.** Importing a Table includes reading the
extension and copying every field, with ASCII strings decoded. Retaining
FITS columns includes opening the file and closing it while the column
definitions remain in use. Each method clock sits inside the preceding
file clock. They overlap. The two imports produce different objects.

All 336 timed visits and 16 warm-ups matched the independent
[raw field and decoded table digests](reference.jsonl). Four processes
used logical CPU {info["cpus"][0]} on {info["model"]}, Linux x86-64,
Python {info["python"]}, Astropy 7.2.4 and NumPy 2.5.5. Timing starts
after the input files have been read at least once.

Times are medians in milliseconds. Speedup is the median of within-round
ratios with a 95% paired bootstrap interval. Dividing the displayed
medians may give a different number. Withhold a verdict if the Astropy
repeat interval leaves 0.95–1.05. For the two FITS column clocks also
require both native runs to agree to this tolerance. A gain needs a
median above 1.05 and lower endpoint above 1. A 100× claim needs a
lower endpoint of at least 100.

The **Copies** worker accelerates field copies for Table. **Rastropy**
also accelerates string decoding for Table. Both workers use the same
Rust path for retaining FITS columns. The additional comparisons
isolate the effect of adding the text decoder to the copy scope on
this input. They include the cost of scope entry on the file clock.
""")
    for tier in TASKS:
        data = read(tier)
        scores = results(data)
        case = TRIALS[tier]
        print(f"## {TITLES[tier]} · {case.rows:,} rows\n")
        print(
            f"{case.fields} fields · {case.strings} ASCII · {case.stride:,} bytes per row · "
            f"[{len(data['samples'])} rounds]({tier}.json)\n"
        )
        print("| Elapsed ms | Astropy | Repeat | Copies | Rastropy | Speedup | Result |")
        print("|---|---:|---:|---:|---:|---|---|")
        for k, label in LABELS.items():
            s = scores[k]
            line = " | ".join(f"{s['times'][arm]:,.3f}" for arm in ARMS)
            print(f"| {label} | {line} | {estimate(s)} | {s['decision']} |")
        print("\n| Repeat checks | Astropy / repeat | Copies / Rastropy for FITS columns |")
        print("|---|---:|---:|")
        for k, label in LABELS.items():
            s = scores[k]
            extra = interval(s["native_repeat"]) if "native_repeat" in s else "Different paths"
            print(f"| {label} | {interval(s['control'])} | {extra} |")
        print("\n| Table steps | Astropy / Copies | Copies / Rastropy |")
        print("|---|---|---|")
        for k in TABLE_KEYS:
            s = scores[k]
            print(f"| {LABELS[k]} | {show(s, 'copy')} | {show(s, 'after')} |")
        print("\n| CPU ms | Astropy | Repeat | Copies | Rastropy | Astropy / Rastropy |")
        print("|---|---:|---:|---:|---:|---|")
        for k, label in LABELS.items():
            s = scores[k]
            line = " | ".join(f"{s['cpu'][arm]:,.3f}" for arm in ARMS)
            print(f"| {label} | {line} | {estimate(s, 'cpu_ratio')} |")
        print()
    print("""## Peak memory

Process high-water marks include mapped pages, both imports, warm-ups
and validation. They cannot isolate the extra memory for one method.

| Input | Astropy MiB | Repeat MiB | Copies MiB | Rastropy MiB | File bytes |
|---|---:|---:|---:|---:|---:|""")
    for tier in TASKS:
        final = read(tier)["samples"][-1]["arms"]
        line = " | ".join(f"{final[arm]['rss'] / 1024:,.1f}" for arm in ARMS)
        print(f"| {TITLES[tier]} | {line} | {TRIALS[tier].size:,} |")
    print("""
[Run and binary identifiers](pins.json) · [Record verifier](verify.py)
· [Project tally](../../workflow-timings.md)

The files vary in column count, field width, row stride and text content.
Treat each comparison as a measurement on its own layout and host.""")


if __name__ == "__main__":
    report()
