"""Generate paired wall-time, CPU-time and memory tables."""

import json
from statistics import mean, median

from run import ARMS, BLOCKS, HERE, batches

from docs.benchmarks.development284.analysis import ci, estimates

CASES = {
    "reduction": "Full CCDProc guide",
    "clean": "Cosmic-ray cleaning",
    "filter7": "Internal 7-pixel median",
}
SIZES = {
    "guide": "31 statements",
    "medium": "512 × 544",
    "large": "1,536 × 1,568",
    "super": "4,128 × 2,080",
}


def read(tier):
    return json.loads((HERE / f"{tier}.json").read_bytes())


def estimate(doc, case, clock="wall"):
    times = {
        arm: [mean(x[clock] for x in row["arms"][arm][case]) for row in doc["samples"]]
        for arm in ARMS
    }
    pairs = estimates(times)
    return dict(
        title=SIZES[doc["tier"]],
        tier=doc["tier"],
        case=case,
        rounds=len(doc["samples"]),
        pairs=pairs,
        stable=pairs[-1]["decision"] == "Stable",
        seconds={a: median(v) / 1e9 for a, v in times.items()},
    )


def series(clock="wall"):
    docs = {t: read(t) for t in BLOCKS}
    return [
        estimate(doc, case, clock)
        for case in CASES
        for tier, doc in docs.items()
        if case in batches(tier)
    ]


def report():
    print("""# CCDProc and Palomar measurements

[Method](METHOD.md) · [Charts and example](README.md) · [Parity](PROOF.md) ·
[Source](https://github.com/BowangLan/rastropy/commit/7990da00c3be15cd492e49e4af073ffe4e71ab63) ·
[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/50262279455)

Times are median batch means in milliseconds per invocation. Both stock
processes use the original packages. Off and On use the same Rastropy
build with the new separable median filters disabled and enabled.
Stock/On gives the total speedup. Off/On isolates the filters. Each
ratio is a median of paired ratios with a 95% bootstrap interval.
A stock/repeat interval extending outside 0.95–1.05 withholds both
speedups. Each size has a separate runner. Compare within rows.

Each Palomar detector call includes all four iterations and 17 filters.
The final table for each clock measures one filter in isolation.
Only the complete reduction guide counts toward the project target.
""")
    for clock in ("wall", "cpu"):
        rows = series(clock)
        print(f"## {'Wall' if clock == 'wall' else 'Process'} time\n")
        for case, title in CASES.items():
            print(f"### {title}\n")
            print(
                "| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |"
            )
            print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
            for row in rows:
                if row["case"] != case:
                    continue
                times = " | ".join(f"{1000 * row['seconds'][arm]:,.3f}" for arm in ARMS)
                ratios = " | ".join(
                    ci(p) if row["stable"] or i == 2 else "Noisy repeat"
                    for i, p in enumerate(row["pairs"])
                )
                print(
                    f"| [{row['title']}]({row['tier']}.json) | {row['rounds']} | "
                    f"{times} | {ratios} |"
                )
            print()
    print("""## Peak memory

Highest process RSS in MiB. This includes setup, priming, all operations
and result checks. The detector and internal filter share each process.

| Input | CPU | Stock | Repeat | Off | On |
|---|---|---:|---:|---:|---:|""")
    for tier in BLOCKS:
        doc = read(tier)
        visits = [doc["warmup"], *(r["arms"] for r in doc["samples"])]
        peaks = [
            max(v["rss_kib"] for visit in visits for batch in visit[arm].values() for v in batch)
            for arm in ARMS
        ]
        rss = " | ".join(f"{p / 1024:,.1f}" for p in peaks)
        print(f"| {SIZES[tier]} | {doc['host']['model']} | {rss} |")


if __name__ == "__main__":
    report()
