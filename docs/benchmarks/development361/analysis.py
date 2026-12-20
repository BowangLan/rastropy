"""Summarize the predeclared ZTF matched visits, including the array alternative."""

import json
from statistics import median

import numpy as np

from docs.benchmarks.development275.schedule import orders, require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development359.analysis import interval, ratios, verdict
from docs.benchmarks.development361.study import (
    ARMS,
    BLOCKS,
    CASES,
    HERE,
    SELECTED,
    SIZES,
    TASKS,
    expected,
)

REVISION = "b8a66248cfc1ac1c95631922fe92eacd76fb31d9"
RUN = 50576513310
PROJECT = "https://github.com/BowangLan/rastropy"
LABELS = dict(
    positions="SkyCoord(ra, dec, unit='deg')",
    catalog="Parquet → 2° search → FITS",
    table="QTable with angle measurements",
)


def read(task):
    require(task in TASKS, "task")
    return json.loads((HERE / f"{task}.json").read_bytes())


def rows(task, case):
    return SELECTED[task] if case == "table" else SIZES[task]


def results(doc):
    task = doc["task"]
    schedule = orders(ARMS, BLOCKS[task])
    require([s["order"] for s in doc["samples"]] == schedule, "schedule")
    visits = [doc["warmup"], *(s["arms"] for s in doc["samples"])]
    n = len(schedule)
    indexes = np.random.default_rng(3612026).integers(n, size=(10000, n))
    scores = {}
    for case in CASES:
        wanted = digest(canonical(doc["gate"][case]))
        times = {}
        for arm in ARMS:
            wall = []
            for i, visit in enumerate(visits):
                m = visit[arm][case]
                require(m["output"] == wanted, "output")
                require(m["calls"] == ({} if i else expected(case, arm)), "dispatch")
                require(m["count"] == 1 and type(m["wall"]) is int and m["wall"] > 0, "time")
                if i:
                    wall.append(m["wall"])
            times[arm] = np.array(wall)
        control = ratios(times["stock"] / times["control"], indexes)
        stable = control[1] >= 0.95 and control[2] <= 1.05
        stock = ratios(times["stock"] / times["current"], indexes)
        alternative = ratios(times["stock"] / times["array"], indexes)
        scores[case] = dict(
            times={key: float(median(t)) / 1e6 for key, t in times.items()},
            stock=stock,
            alternative=alternative,
            control=control,
            stable=stable,
            decision=verdict(stock, stable),
            other_decision=verdict(alternative, stable),
        )
    return scores


def for_chart(m):
    score, low, high = m["stock"]
    return dict(
        stock=m["times"]["stock"],
        scoped=m["times"]["current"],
        ratio=score if m["stable"] else None,
        low=low,
        high=high,
        stable=m["stable"],
        note={
            "Faster": "",
            "Inconclusive": "No clear gain",
            "Slower": "Slower",
            "Unstable": "Noisy repeat",
        }[m["decision"]],
    )


def comparison(m, key):
    return interval(m[key]) if m["stable"] else "Withheld"


def report():
    print("# ZTF DR24 from lists and arrays\n")
    print(
        f"[Measurement protocol](METHOD.md) · [Parity](PROOF.md) · [Charts](README.md) · "
        f"[Source]({PROJECT}/tree/{REVISION}) · [Run {RUN}]({PROJECT}/actions/runs/{RUN})\n"
    )
    print("""The first two clocks measure the same job. The SkyCoord clock is inside
the catalog clock. The third measures a separate QTable operation using the
objects that passed the cut. Each row compares the same input and output
on one host. Sizes are nested prefixes of one partition.

Times are marginal medians in milliseconds. Ratios use the median of
paired wall times with a 95% bootstrap interval. A ratio above 1× means
less time. Small differences between a ratio and the quotient of the two
displayed times are expected. A stock repeat interval extending outside
0.95–1.05 withholds both comparisons. No rounds were dropped.
""")
    studies = {k: read(k) for k in TASKS}
    estimates = {k: results(v) for k, v in studies.items()}
    for case in CASES:
        print(f"## {LABELS[case]}\n")
        print("| Rows | Rounds | Astropy | Rastropy | Paired speedup | Decision | Stock / repeat |")
        print("|---:|---:|---:|---:|---|---|---|")
        for task in TASKS:
            m = estimates[task][case]
            t = m["times"]
            print(
                f"| {rows(task, case):,} | {len(studies[task]['samples'])} | "
                f"{t['stock']:,.3f} | {t['current']:,.3f} | {comparison(m, 'stock')} | "
                f"{m['decision']} | {interval(m['control'])} |"
            )
        print()
    print("## If the input can stay in arrays\n")
    print("""Both sides here use unmodified Astropy. The array calls keep the same
float64 precision as the lists. These ratios measure a source change and
give no acceleration credit to Rastropy.\n""")
    print("| Operation | Rows | Astropy lists | Astropy arrays | Lists / arrays | Decision |")
    print("|---|---:|---:|---:|---|---|")
    for case in CASES:
        for task in TASKS:
            m = estimates[task][case]
            t = m["times"]
            print(
                f"| {LABELS[case]} | {rows(task, case):,} | {t['stock']:,.3f} | "
                f"{t['array']:,.3f} | {comparison(m, 'alternative')} | {m['other_decision']} |"
            )
    print("\n## Output and resource checks\n")
    print("""Every process compared its input positions, selected objects, radius
bytes, FITS file and QTable columns against the stock warm-up. A second
reader and a separate spherical calculation checked membership and
positions by ID and bounded the angular error below 10⁻¹¹ degrees.
The margin is the nearest distance to the 2° cutoff in that calculation.
The FITS hash covers the complete file, including its header.
""")
    print("| Record | Input | Matches | Margin in degrees | FITS bytes | SHA-256 |")
    print("|---|---:|---:|---:|---:|---|")
    for task, d in studies.items():
        c = d["gate"]["catalog"]
        print(
            f"| [{task}]({task}.json) | {SIZES[task]:,} | {c['rows']:,} | "
            f"{d['processes']['stock']['margin']:.4g} | {c['bytes']:,} | `{c['file']}` |"
        )
    print("\nProcess high-water marks in MiB include imports, checks and all clocks.\n")
    print("| Size | CPU | Astropy | Repeat | Arrays | Rastropy |")
    print("|---|---|---:|---:|---:|---:|")
    for task, d in studies.items():
        peaks = [max(v["arms"][a]["table"]["rss"] for v in d["samples"]) / 1024 for a in ARMS]
        print(f"| {task} | {d['host']['model']} | " + " | ".join(f"{x:,.1f}" for x in peaks) + " |")
    visits = sum(len(d["samples"]) * len(ARMS) for d in studies.values())
    gains = sum(m["decision"] == "Faster" for s in estimates.values() for m in s.values())
    held = sum(not m["stable"] for s in estimates.values() for m in s.values())
    print(
        f"\n{visits:,} complete catalog jobs, each with one constructor, and "
        f"{visits:,} separate QTable calls. The three sizes give {gains} gains "
        f"and {held} withheld comparisons among nine rows. None adds a project "
        "to the [workflow sample](../../workflow-timings.md)."
    )


if __name__ == "__main__":
    report()
