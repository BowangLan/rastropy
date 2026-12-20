"""Summarize paired Table.read times and the full jobs containing the same reads."""

from itertools import combinations
from statistics import median

import numpy as np

from docs.benchmarks.development363.analysis import PROJECT
from docs.benchmarks.development375.analysis import interval, summarize
from docs.benchmarks.development377.oracle import truth
from docs.benchmarks.development377.study import ARMS, CLOCKS, MODES, SEED, TASKS, expected
from docs.benchmarks.development377.tasks import CATALOGS
from docs.benchmarks.development377.verify import REVISION, RUN, check_samples, read

PAIRS = tuple(combinations(MODES, 2))
LABELS = {"stock": "Astropy", "prior": "Rastropy · default", "current": "Rastropy · masks"}
TITLES = {"read": "Table.read", "map": "Read, bin and write FITS"}


def results(doc):
    check_samples(doc)
    tier = doc["tier"]
    case = CATALOGS[tier]
    n = len(doc["samples"])
    idx = np.random.default_rng(SEED).integers(n, size=(10000, n))
    clocks = {}
    for c in CLOCKS:
        raw = {
            u: {a: np.array([s["arms"][a][u][c] for s in doc["samples"]]) for a in ARMS}
            for u in ("wall", "cpu")
        }
        times = {
            u: {a: float(median(vals)) / 1e6 for a, vals in series.items()}
            for u, series in raw.items()
        }
        checks, scores = summarize(raw["wall"], idx, MODES)
        clocks[c] = dict(times=times["wall"], cpu=times["cpu"], checks=checks, scores=scores)
    fields = truth(tier)["columns"]
    return dict(
        title=case.label,
        rows=case.rows,
        fields=case.fields,
        bytes=case.size,
        selector=case.hdu,
        masked=sum("mask" in s for s in fields),
        invalid=sum(s.get("invalid", 0) for s in fields),
        numeric=sum(s["code"] in "ED" for s in fields),
        nan_fields=sum(s["code"] in "ED" and "mask" in s for s in fields),
        nan=sum(s.get("invalid", 0) for s in fields if s["code"] in "ED"),
        warnings=expected(tier)["warnings"],
        rounds=n,
        rss={a: doc["samples"][-1]["arms"][a]["rss"] / 1024 for a in ARMS},
        clocks=clocks,
    )


def data():
    return {t: results(read(t)) for t in TASKS}


def speed(s):
    return interval(s["paired"]) if s["stable"] else "Withheld"


def report():
    host = read(TASKS[0])["host"]
    groups = data()
    print(f"""# FITS table imports and sky maps

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md) ·
[Hosted run]({PROJECT}/actions/runs/{RUN}) ·
[Measured sources]({PROJECT}/tree/{REVISION})

Compare **Astropy** to **Rastropy · masks** for the effect of
`accelerate_fits_tables(masks=True)`. The default option checks for
complete tables. Rust ran for both DR12 inputs, with a measured gain
only on the larger table. The new option
supplied NaN tests for every case except the small DESI fiber table.
Each sky-map time includes the corresponding read.

{host["model"]} · one logical CPU · Linux x86-64 · Python
{host["python"]} · Astropy 7.2.4 · NumPy 2.5.5 · release build.

Times are medians in ms. Multipliers are medians of within-round
ratios with paired 95% bootstrap intervals. Withhold the multiplier
when either first-to-repeat interval leaves 0.95–1.05. A gain
requires a median above 1.05 and lower endpoint above one. A slowdown
requires a median below 0.95 and upper endpoint below one. A 100×
result needs a lower endpoint of at least 100.

## How much faster was the new option?

| Catalog | Rows | Read | Read and write the map |
|---|---:|---:|---:|""")
    for g in groups.values():
        ratios = [speed(g["clocks"][c]["scores"]["stock-current"]) for c in CLOCKS]
        print(f"| {g['title']} | {g['rows']:,} | {ratios[0]} | {ratios[1]} |")
    for tier, g in groups.items():
        print(f"""
## {g["title"]}

[Raw visits]({tier}.json) · {g["rounds"]} rounds · {g["rows"]:,} rows ·
{g["fields"]} columns · {g["masked"]} masked · {g["warnings"]} warnings

The {g["numeric"]} floating-point fields contain {g["nan"]:,} NaNs
in {g["nan_fields"]} fields. There are {g["invalid"]:,} masked elements
including blanks. The map counts {expected(tier)["count"]:,} rows.

| Clock | Method | Median ms | Repeat ms | First / repeat |
|---|---|---:|---:|---:|""")
        for c, q in g["clocks"].items():
            for a, name in LABELS.items():
                print(
                    f"| {TITLES[c]} | {name} | {q['times'][a]:,.3f} | "
                    f"{q['times'][a + '2']:,.3f} | {interval(q['checks'][a])} |"
                )
        print("\n| Clock | Baseline | Compared with | Speedup and 95% interval | Outcome | ≥100× |")
        print("|---|---|---|---:|---|---|")
        for c, q in g["clocks"].items():
            for a, b in PAIRS:
                pair = q["scores"][a + "-" + b]
                flag = ("Yes" if pair["hundred"] else "No") if pair["stable"] else "—"
                print(
                    f"| {TITLES[c]} | {LABELS[a]} | {LABELS[b]} | {speed(pair)} | "
                    f"{pair['decision']} | {flag} |"
                )
        print(
            "\n| Method | Read CPU ms | Repeat CPU ms | Map job CPU ms | "
            "Repeat CPU ms | Peak MiB | Repeat MiB |"
        )
        print("|---|---:|---:|---:|---:|---:|---:|")
        for a, name in LABELS.items():
            series = [g["clocks"][k]["cpu"] for k in CLOCKS] + [g["rss"]]
            values = " | ".join(f"{r[arm]:,.3f}" for r in series for arm in (a, a + "2"))
            print(f"| {name} | {values} |")
    print(
        """
Peak worker memory includes setup and checks. The input file is local
and warm. The small DR12 sample is part of the superset. The DR16
files overlap. The two DESI tables share a file. Each clock and row
describes a particular operation. This study adds no votes to the
[project comparison](../../workflow-timings.md).

[Record and binary identifiers](pins.json) · [Verification](verify.py) ·
[Expected values](reference.jsonl) · [Table and file state](observed.jsonl)
""".rstrip()
    )


if __name__ == "__main__":
    report()
