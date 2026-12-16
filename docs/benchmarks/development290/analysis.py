"""Report paired wall times, CPU consumption and memory across all three cuts."""

import argparse
import json
from pathlib import Path
from statistics import median

from run import ARMS, HERE, m

from docs.benchmarks.development285.analysis import estimates, interval

TIERS = ("medium", "large", "super")
PAIRS = (("stock", "parallel"), ("serial", "parallel"), ("stock", "control"))
TITLES = {
    "mosaic": "Mosaic workflow",
    "changing": "Changing detectors",
    "cold": "First mapping",
    "pair": "Both mapping calls",
    "hot": "Repeat mapping",
}


def read(tier, fresh=None):
    path = HERE / f"{tier}.json" if fresh is None else fresh / tier / "measurements.json"
    return json.loads(path.read_bytes())


def duration(record, mode, clock):
    if mode == "mosaic":
        return record["mosaic"][clock]
    if mode == "changing":
        return sum(c[clock] for c in record["changing"]["calls"])
    if mode == "pair":
        return sum(record["mapping"][c][clock] for c in ("cold", "hot"))
    return record["mapping"][mode][clock]


def analyze(doc, mode):
    tier = doc["tier"]
    label = "Full guide" if tier == "super" and mode == "mosaic" else f"{m.TIERS[tier]} tiles"
    visits = [r["entries"] for r in doc["rounds"][1:]]
    values = {a: [duration(v[a], mode, "wall") for v in visits] for a in ARMS}
    pairs = estimates(values, PAIRS)
    return dict(
        mode=mode,
        tier=tier,
        title=f"{label} · {TITLES[mode].lower()}",
        pairs=pairs,
        seconds={a: median(seq) / 1e9 for a, seq in values.items()},
        cpu={a: median(duration(v[a], mode, "cpu") for v in visits) / 1e9 for a in ARMS},
        stable=pairs[-1]["decision"] == "Stable",
    )


def series():
    return [analyze(read(t), mode) for mode in TITLES for t in TIERS]


def report(docs, fresh):
    print("# M17 on a shared CPU allocation\n")
    if not fresh:
        print("[Method](METHOD.md) · [Interactive comparison](results.html) · [Parity](PROOF.md)\n")
    print("""Each row shows median elapsed seconds and paired ratios with 95%
percentile bootstrap intervals over eight rounds. Higher ratios favor
the denominator. The control is a second stock run. Serial and parallel
use the same optimized wheel. Only the complete super mosaic counts
toward the project target. The changing detector test disables caching.
""")
    records = [analyze(docs[t], mode) for mode in TITLES for t in TIERS]
    for mode, title in TITLES.items():
        print(f"## {title}\n")
        print(
            "| Cut | Stock | Control | Serial | Parallel | Stock/parallel | Serial/parallel "
            "| Stock/control | vs stock | vs serial |"
        )
        print("|---|---:|---:|---:|---:|---|---|---|---|---|")
        for row in (r for r in records if r["mode"] == mode):
            t = row["tier"]
            label = t if fresh else f"[{t}]({t}.json)"
            times = " | ".join(f"{row['seconds'][a]:.5f}" for a in ARMS)
            ratios = " | ".join(map(interval, row["pairs"]))
            status = " | ".join(
                p["decision"] if row["stable"] else "Unstable control" for p in row["pairs"][:2]
            )
            print(f"| {label} | {times} | {ratios} | {status} |")
        print()
    print("""## Process CPU time

Median CPU seconds summed across process threads. An increase relative
to elapsed time can reflect additional CPU usage by parallel workers.

| Cut | Operation | Stock | Control | Serial | Parallel |
|---|---|---:|---:|---:|---:|""")
    for row in records:
        values = " | ".join(f"{row['cpu'][a]:.5f}" for a in ARMS)
        print(f"| {row['tier']} | {TITLES[row['mode']]} | {values} |")
    print("""
## Memory and work

Maximum cumulative RSS in MiB over all visits including warmup, measured
after the mosaic and after the final detector. The second peak includes
earlier allocations. Retained cache payload is reported separately.

| Cut | Through | Stock | Control | Serial | Parallel |
|---|---|---:|---:|---:|---:|""")
    for t, doc in docs.items():
        for phase in ("mosaic", "changing"):
            peaks = [
                max(v["entries"][a][phase]["rss_kib"] for v in doc["rounds"]) / 1024 for a in ARMS
            ]
            line = " | ".join(f"{x:.1f}" for x in peaks)
            print(f"| {t} | {phase} | {line} |")
    print("""
Parallel mosaic dispatch per visit. Partitions are the maximum assigned
to a single map. CPU allocation is the number of eligible logical CPUs.

| Cut | CPU model | CPUs | Maps | Parallel maps | Partitions | Hits | Cache MiB |
|---|---|---:|---:|---:|---:|---:|---:|""")
    for t, doc in docs.items():
        r = doc["rounds"][0]["entries"]["parallel"]["mosaic"]["route"]
        host = doc["host"]
        print(
            f"| {t} | {host['model']} | {len(host['cpus'])} | {r['projected']} | {r['parallel']} "
            f"| {r['max_partitions']} | {r['hits']} | {r['peak_bytes'] / 2**20:.1f} |"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh", type=Path, help="parent containing all three output directories")
    args = parser.parse_args()
    docs = {t: read(t, args.fresh) for t in TIERS}
    if args.fresh:
        from verify import validate

        for name, doc in docs.items():
            validate(name, doc)
    report(docs, args.fresh is not None)
