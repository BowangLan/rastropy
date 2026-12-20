"""Summarize every FT2 arm without discarding a round or dividing marginal medians."""

from statistics import median

import numpy as np

from docs.benchmarks.development359.analysis import interval, ratios, verdict
from docs.benchmarks.development363.analysis import LABELS, PROJECT
from docs.benchmarks.development363.stage import FILES, SIZES
from docs.benchmarks.development364.study import ARMS, SCOPED, SEED, TASKS
from docs.benchmarks.development364.verify import REVISION, RUN, check_samples, read

HEADINGS = dict(job="FITS → FITS", close="HDUList.close", call="from_geodetic")
LABEL = dict(stock="Astropy", repeat="Repeat", geodetic="Geodetic", close="Close", both="Both")
NOTES = dict(Faster="", Slower="Slower", Inconclusive="No clear gain", Unstable="Noisy repeat")


def results(doc):
    check_samples(doc)
    n = len(doc["samples"])
    indexes = np.random.default_rng(SEED).integers(n, size=(10000, n))
    out = {}
    for key in HEADINGS:
        clocks = {
            unit: {
                arm: np.array([s["arms"][arm]["times"][key][unit] for s in doc["samples"]])
                for arm in ARMS
            }
            for unit in ("wall", "cpu")
        }
        ms = {
            unit: {a: float(median(vals)) / 1e6 for a, vals in times.items()}
            for unit, times in clocks.items()
        }
        wall = clocks["wall"]
        control = ratios(wall["stock"] / wall["repeat"], indexes)
        stable = control[1] >= 0.95 and control[2] <= 1.05
        comparisons = {}
        choices = [(a, "stock", a) for a in SCOPED]
        if key == "job":
            choices.append(("added", "geodetic", "both"))
        for name, first, second in choices:
            paired = ratios(wall[first] / wall[second], indexes)
            cpu = ratios(clocks["cpu"][first] / clocks["cpu"][second], indexes)
            comparisons[name] = dict(
                paired=paired,
                cpu=cpu,
                decision=verdict(paired, stable),
                first=first,
                second=second,
            )
        out[key] = dict(
            clock=key,
            times=ms["wall"],
            cpu=ms["cpu"],
            control=control,
            stable=stable,
            scores=comparisons,
            rounds=n,
            tier=doc["tier"],
        )
    return out


def for_chart(row, choice):
    score = row["scores"][choice]
    ratio, lo, hi = score["paired"]
    return dict(
        stock=row["times"][score["first"]],
        scoped=row["times"][score["second"]],
        ratio=ratio if row["stable"] else None,
        low=lo,
        high=hi,
        stable=row["stable"],
        note=NOTES[score["decision"]],
    )


def report():
    print(f"""# Fermi LAT · closing FITS tables and converting positions

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Revision]({PROJECT}/tree/{REVISION}) · [Run]({PROJECT}/actions/runs/{RUN})

The primary outcome is FITS input to FITS output. Geodetic enables
`accelerate_geodetic()`. Close enables `accelerate_fits_close()`.
Both runs them together. Astropy and Repeat use the original package
in two separate processes. All five arms use one CPU in turn.
The conversion is nested inside the job. The close clock repeats file
handling separately, so it cannot be added to or subtracted from the job.

All **550** measured exports and 20 warm-ups reproduced the
[expected complete FITS files](../development363/expected.json).
The independent close passes checked all 31 retained arrays on 1,550
timed file closes and 70 warm-up closes against
[raw field digests](fields.json).

Times are medians in milliseconds. Ratios are paired medians with
95% bootstrap intervals. The faster arm is in the denominator for
a speedup above 1. If the stock/repeat interval extends outside
[0.95, 1.05], we withhold comparisons for that clock. Process CPU is
diagnostic. Peak RSS includes warm-up, imports and output validation.

At 509,780 rows the separate close replay was 1.127× as fast in the
Geodetic process as in the Stock process. Neither runs a Rust copy in
that replay, and neither calls a coordinate conversion inside this
clock. The cause is unresolved. The method charts show each optimization
on its own. The combined result is measured directly on the complete job.
""")
    for tier in TASKS:
        doc = read(tier)
        clocks = results(doc)
        print(f"## {LABELS[tier]} · {SIZES[tier]:,} positions\n")
        print(f"[{len(doc['samples'])} paired rounds]({tier}.json) · {doc['host']['model']}\n")
        print("| Wall clock | Astropy | Repeat | Geodetic | Close | Both | Stock / repeat |")
        print("|---|---:|---:|---:|---:|---:|---|")
        for key, row in clocks.items():
            times = " | ".join(f"{row['times'][a]:,.4f}" for a in ARMS)
            print(f"| {HEADINGS[key]} | {times} | {interval(row['control'])} |")
        print("\n| Clock | Comparison | Wall ratio | Result | CPU ratio |")
        print("|---|---|---:|---|---:|")
        for key, row in clocks.items():
            for score in row["scores"].values():
                name = f"{LABEL[score['first']]} / {LABEL[score['second']]}"
                ratio = interval(score["paired"]) if row["stable"] else "Withheld"
                cpu = interval(score["cpu"]) if row["stable"] else "Withheld"
                print(f"| {HEADINGS[key]} | {name} | {ratio} | {score['decision']} | {cpu} |")
        print("\n| CPU / memory | Astropy | Repeat | Geodetic | Close | Both |")
        print("|---|---:|---:|---:|---:|---:|")
        for key, row in clocks.items():
            times = " | ".join(f"{row['cpu'][a]:,.4f}" for a in ARMS)
            print(f"| {HEADINGS[key]} | {times} |")
        final = doc["samples"][-1]["arms"]
        rss = " | ".join(f"{final[a]['rss'] / 1024:,.1f}" for a in ARMS)
        print(f"| Peak MiB | {rss} |\n")
        gate = doc["gate"]
        print(
            f"{len(FILES[tier])} input file{'s' if len(FILES[tier]) > 1 else ''}, "
            f"{gate['state']['gaps']:,} preserved gaps "
            f"and {gate['output']['size']:,} output bytes.\n"
        )
    print("See [the source run and file checksums](pins.json).")


if __name__ == "__main__":
    report()
