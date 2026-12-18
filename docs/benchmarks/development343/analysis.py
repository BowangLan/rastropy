"""Reconstruct all paired ZTF clocks, including the old Rust and array arms."""

import json
from pathlib import Path
from statistics import median

import numpy as np

# Keep the offline charts independent of optional Parquet readers.
HERE = Path(__file__).resolve().parent
MODES = ("stock", "repeat", "prior", "current", "array")
SIZES = {"medium": 16384, "large": 131072, "super": 899259}

TASKS = {"iteration": "Iterating over positions", "total": "Full catalog"}
TITLES = {
    **TASKS,
    "collect": "Collecting positions in radians",
    "ready": "Reading and preparing measurements",
}


def read(name):
    return json.loads((HERE / name).read_bytes())


def summarize(records, task, index):
    arms = MODES[:-1] if task == "iteration" else MODES
    times = {k: [g[k]["clocks"][task][index] for g in records] for k in arms}
    draw = np.random.default_rng(3432026).integers(8, size=(10000, 8))

    def ratio(a, b):
        pairs = np.asarray(times[a]) / times[b]
        lo, hi = np.percentile(np.median(pairs[draw], axis=1), [2.5, 97.5])
        return [float(x) for x in (np.median(pairs), lo, hi)]

    control = ratio("stock", "repeat")
    stock = ratio("stock", "current")
    prior = ratio("prior", "current")
    stable = 0.95 <= control[1] <= control[2] <= 1.05

    def verdict(v):
        if not stable:
            return "Unstable"
        if v[0] > 1.05 and v[1] > 1:
            return "Faster"
        if v[0] < 0.95 and v[2] < 1:
            return "Slower"
        return "Inconclusive"

    return dict(
        times=[median(times[k]) / 1e6 for k in arms],
        control=control,
        stable=stable,
        stock=stock,
        prior=prior,
        decision=verdict(stock),
        incremental=verdict(prior),
    )


def rows(index=0):
    records = [read(f"slot{i}.json")["records"] for i in range(8)]
    for task in TITLES:
        for tier, n in SIZES.items():
            groups = [{r["arm"]: r for r in d[tier + "-timed"]} for d in records]
            yield dict(task=task, tier=tier, n=n, **summarize(groups, task, index))


def interval(triple):
    return "{:.3f}× [{:.3f}, {:.3f}]".format(*triple)


def main():
    from docs.benchmarks.development343.verify import JOB, REV

    print(f"""# ZTF DR24 position iteration and Galactic coordinates

[Commit {REV[:7]}](https://github.com/BowangLan/rastropy/tree/{REV}) ·
[Hosted runs](https://github.com/BowangLan/rastropy/actions/runs/{JOB}) ·
[Protocol](METHOD.md) · [Parity checks](PROOF.md)

The times are medians in milliseconds. Stock and repeat are Astropy.
Prior is Rastropy at 1211660. Current accelerates iteration as well.
The Astropy array control skips iteration (—). The full clock contains
preparation, collection and the Galactic transform. Ratios are medians
of eight within-host ratios with 95% bootstrap intervals. Unstable stock
controls suppress speed claims. The raw ratios remain here for inspection.
""")
    for index, label in enumerate(("Elapsed", "Process CPU")):
        print(f"## {label} time in milliseconds\n")
        data = list(rows(index))
        for task, title in TITLES.items():
            print(f"### {title}\n")
            print(
                "| Positions | Stock | Repeat | Prior | Current | Array |"
                " Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |"
            )
            print("|---:|---:|---:|---:|---:|---:|---|---|---|---|---|")
            for r in data:
                if r["task"] != task:
                    continue
                clocks = " | ".join(f"{x:,.4f}" for x in r["times"])
                if task == "iteration":
                    clocks += " | —"
                rates = " | ".join(interval(r[k]) for k in ("stock", "prior", "control"))
                print(f"| {r['n']:,} | {clocks} | {rates} | {r['decision']} | {r['incremental']} |")
            print()
    print("## Process high-water mark\n")
    print("Peaks include earlier arms, all sizes, warmup and out-of-band validation.\n")
    print("| Host | CPU model | Peak MiB |\n|---:|---|---:|")
    for i in range(8):
        doc = read(f"slot{i}.json")
        rss = max(r["process_peak_kib"] for g in doc["records"].values() for r in g)
        print(f"| [{i}](slot{i}.json) | {doc['host']['model']} | {rss / 1024:.1f} |")


if __name__ == "__main__":
    main()
