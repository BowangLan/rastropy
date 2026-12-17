"""Bootstrap intact rounds. Recreate the report from the archived measurements."""

import argparse
import json
import math
import re
from pathlib import Path
from statistics import median

import numpy as np
from audit import REVISION, audit, load
from preflight import check
from study import GUIDES, HERE, METHODS, SEED, SHAPES, TASKS, arms, read, require, sha

PAIRS = (("stock", "current"), ("previous", "current"), ("stock", "control"))
LABELS = {"tutorial": "H I through the velocity plot", "hhli": "H I and Herschel comparison"}
STRATEGIES = {
    "auto": "Automatic",
    "slice": "One channel at a time",
    "ray": "One sightline at a time",
}


def ratio(a, b, indices):
    paired = np.array(a, dtype=float) / np.array(b)
    low, high = np.percentile(np.median(paired[indices], axis=1), [2.5, 97.5])
    return dict(ratio=float(np.median(paired)), low=float(low), high=float(high))


def decide(p, stable):
    if not stable:
        return "Unstable control"
    if p["low"] >= 100:
        return "At least 100×"
    if p["ratio"] > 1.05 and p["low"] > 1:
        return "Gain"
    if p["ratio"] < 1 / 1.05 and p["high"] < 1:
        return "Regression"
    return "Inconclusive"


def summarize(data):
    for task in TASKS:
        if task not in data:
            continue
        timed = [g["samples"] for g in data[task]["rounds"][1:]]
        n = len(timed)
        indices = np.random.default_rng(SEED).integers(0, n, size=(10000, n))
        is_guide = task in GUIDES
        for name in ("guide",) if is_guide else METHODS:
            label = LABELS[task] if is_guide else f"{math.prod(SHAPES[task]):,} voxels"
            for clock in ("total", "hi", "render_exit") if is_guide else ("total", "reductions"):
                times = {
                    arm: [v[arm]["rows"][name]["ns"][clock] for v in timed] for arm in arms(task)
                }
                pairs = [
                    ratio(times[a], times[b], indices) if a in times else None for a, b in PAIRS
                ]
                control = pairs[-1]
                stable = control["low"] >= 0.95 and control["high"] <= 1.05
                control["decision"] = "Stable" if stable else "Unstable"
                for p in pairs[:-1]:
                    if p is not None:
                        p["decision"] = decide(p, stable)
                yield dict(
                    task=task,
                    phase=name,
                    clock=clock,
                    title=label,
                    stable=stable,
                    seconds={arm: median(t) / 1e9 for arm, t in times.items()},
                    pairs=pairs,
                )


def show(p):
    return f"{p['ratio']:.3f}× [{p['low']:.3f}, {p['high']:.3f}]"


def resources(records):
    for task in TASKS:
        rec = records[task]
        runs = [r["samples"] for r in rec["rounds"][1:]]
        rss = [median(x[arm]["rss"] for x in runs) / 1024 for arm in ("stock", "current")]
        cpu = []
        for arm in ("stock", "current"):
            if task in GUIDES:
                cpu.append("—")
            else:
                total = median(sum(r[arm]["rows"][m]["ns"]["cpu"] for m in METHODS) for r in runs)
                cpu.append(f"{total / 1e9:.3f}")
        print(
            f"| {task} | {rec['host']['model']} | {rss[0]:.1f} | {rss[1]:.1f} | "
            f"{cpu[0]} | {cpu[1]} |"
        )


def timings(rows, previous=False):
    arm = "previous" if previous else "stock"
    title = "Previous" if previous else "Stock"
    print(f"| Workload | {title} ms | Current ms | {title} / current | Stock / control | Result |")
    print("|---|---:|---:|---:|---:|---|")
    for row in rows:
        t = row["seconds"]
        p = row["pairs"][int(previous)]
        print(
            f"| {row['title']} | {1e3 * t[arm]:.2f} | {1e3 * t['current']:.2f} | "
            f"{show(p)} | {show(row['pairs'][2])} | {p['decision']} |"
        )


def report(records, rows, diff, local):
    print("# HI4PI maps and the FITS cube tutorial\n")
    print("Times are medians in milliseconds. Ratios use matched visits within each")
    print("round. Brackets give 95% paired bootstrap intervals. A larger ratio")
    print("favors the implementation in the denominator. Every result requires a")
    print("stock control interval inside 0.95–1.05× to claim a gain or regression.\n")
    print("## Tutorial with rendering\n")
    print("Eight scored rounds per variant. Current uses the five existing scopes")
    print("and the new moment scope. Previous uses the same binary with just the")
    print("five earlier scopes. Both variants exclude the ESA query and download.")
    print("The second uses a different infrared observation from the original tutorial.")
    print(
        "The hosted [HHLI job](https://github.com/BowangLan/rastropy/actions/runs/"
        "50042982890/job/154269678207) timed out connecting to IRSA before any visit."
    )
    print("Its entire measurement ran locally on a shared host using pinned inputs.")
    print("Short validation jobs ran on another core during the first round. The other four")
    print("jobs ran on GitHub. No ratio combines times from different jobs.\n")
    guide = [r for r in rows if r["phase"] == "guide"]
    for clock, title in (
        ("total", "Analysis and rendering"),
        ("hi", "H I before final drawing"),
        ("render_exit", "Final drawing and scope exit"),
    ):
        print(f"### {title}\n")
        section = [r for r in guide if r["clock"] == clock]
        timings(section)
        if clock == "total":
            print("\n### Incremental effect of the moment scope\n")
            timings(section, True)
        print()
    print("## Three maps per visit\n")
    print("Twelve scored rounds per volume. Only the new scope is active. The")
    print("complete clock includes reading the full file, selection, velocity")
    print("conversion and making all three public projections. The inner clock")
    print("includes moment0, moment1 and linewidth_sigma. Each method has its")
    print("own reference. The three volumes overlap. Automatic selects the cube")
    print("method at all three sizes. The narrower cuts still read the same input.\n")
    for clock, title in (("total", "FITS to three maps"), ("reductions", "Map computation alone")):
        for name in METHODS:
            print(f"### {title} · {STRATEGIES[name]}\n")
            timings([r for r in rows if r["phase"] == name and r["clock"] == clock])
            print()
    print("## Resources\n")
    print("Each job uses one CPU. Peak RSS is the median process high-water mark")
    print("in MiB, including imports and verification. For map jobs this spans all")
    print("three methods. CPU seconds sum their complete timed operations per")
    print("visit before taking the median. The guide observer reports wall time only.\n")
    print("| Job | CPU model | Stock MiB | Current MiB | Stock CPU s | Current CPU s |")
    print("|---|---|---:|---:|---:|---:|")
    resources(records)
    print("\n## Parity and controls\n")
    print("All 189 visits matched the selected stock observations within their")
    print("own job and strategy. The nine map combinations cover 117 worker")
    print("visits. The two tutorial variants cover 72. The first round of each")
    print("job recorded dispatch. It contributes no timed pairs. See the")
    print("[method](METHOD.md) and [limits of the proof](PROOF.md).\n")
    print(
        "| Workload | Study warnings | Preflight warnings | Fields differing between stock runs |"
    )
    print("|---|---:|---:|---|")
    for (task, name), fields in diff.items():
        a = records[task]["baseline"][name]
        b = local[task]["stock"]["rows"][name]["observed"]
        print(
            f"| {task} · {name} | {len(a['warnings'])} | {len(b['warnings'])} | "
            f"{', '.join(fields) if fields else 'None'} |"
        )
    print("\nLocal preflight times are excluded. Each comparison uses the full")
    print("ordered warning list from that job. Cross-host hashes only identify")
    print("which recorded fields differ. Full state and cross-host numerical")
    print("equivalence remain unproved.\n")
    print(
        f"[Measured revision](https://github.com/BowangLan/rastropy/tree/{REVISION}) · "
        "[Checksums](pins.json) · [Raw observations and reruns](README.md)"
    )


def local_pairs():
    path = HERE / "local.json"
    require(
        sha(path) == "217c23acec2beda806ccb86a90966d8b49f5129746167be27556790cc2512c6c",
        "preflight hash",
    )
    return read(path)


def chart(rows, write):
    path = HERE / "results.html"
    text = path.read_text()
    hit = re.search(r'<script id="records" type="application/json">(.*?)</script>', text, re.S)
    require(hit is not None, "chart records")
    if write:
        payload = json.dumps(rows, allow_nan=False, separators=(",", ":"), sort_keys=True)
        path.write_text(text[: hit.start(1)] + payload + text[hit.end(1) :])
    else:
        require(json.loads(hit[1]) == rows, "chart data")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--update-chart", action="store_true")
    mode.add_argument("--repeat", type=Path)
    args = parser.parse_args()
    data = load()
    audit(data)
    if args.repeat:
        fresh = {k: read(args.repeat / k / "run.json") for k in TASKS}
        audit(fresh)
        require(all(fresh[k]["sources"] == data[k]["sources"] for k in TASKS), "sources")
        print(
            json.dumps(dict(pairs=PAIRS, timings=list(summarize(fresh))), indent=2, allow_nan=False)
        )
    else:
        local = local_pairs()
        diff = check(local, data)
        rows = list(summarize(data))
        chart(rows, args.update_chart)
        report(data, rows, diff, local)
