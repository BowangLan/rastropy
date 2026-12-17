"""Rebuild the image header comparison and chart data from paired measurements."""

import argparse
import json
import re
from statistics import median

import numpy as np
from audit import FIRST, FIRST_RUN, MOSAIC, MOSAIC_RUN, REVISION, RUN, TASKS, load, verify
from study import CASES, HERE, SEED

from docs.benchmarks.development275.schedule import require

LABELS = dict(
    kepler="Kepler · TAN",
    tiles="2MASS · SIN",
    tess="TESS · TAN-SIP",
    raw="TESS · serialized TAN-SIP",
    export="TESS · 10 FITS images to ECSV",
    mosaic="M17 · complete eight-tile mosaic",
)


def verdict(pair, stable):
    if not stable:
        return "Unstable control"
    if pair["low"] >= 100:
        return "At least 100×"
    if pair["low"] > 1 and pair["median"] > 1.05:
        return "Gain"
    if pair["high"] < 1 and pair["median"] < 1 / 1.05:
        return "Regression"
    return "Inconclusive"


def calculate(data):
    rows = []
    for task in TASKS:
        d = data[task]
        samples = [v["samples"] for v in d["rounds"][1:]]
        indices = np.random.default_rng(SEED).integers(0, len(samples), size=(10_000, len(samples)))

        def estimate(a, b):
            ratios = np.array([v[a]["wall"] / v[b]["wall"] for v in samples])
            low, high = np.percentile(np.median(ratios[indices], axis=1), [2.5, 97.5])
            return dict(median=float(np.median(ratios)), low=float(low), high=float(high))

        pair = estimate("stock", "current")
        control = estimate("stock", "control")
        stable = control["low"] >= 0.95 and control["high"] <= 1.05
        previous = estimate("previous", "current") if task == "mosaic" else None
        _, count, repeats = CASES[task]
        divisor = 1 if task in ("export", "mosaic") else count * repeats
        clocks = {
            k: {arm: median(v[arm][k] for v in samples) / 1e6 / divisor for arm in samples[0]}
            for k in ("cpu", "wall")
        }
        rows.append(
            dict(
                task=task,
                label=LABELS[task],
                pair=pair,
                control=control,
                stable=stable,
                previous=previous,
                increment=verdict(previous, stable) if previous else None,
                clocks=clocks,
                verdict=verdict(pair, stable),
                model=d["host"]["model"],
                peak=max(v["rss_kib"] for r in d["rounds"] for v in r["samples"].values()) / 1024,
            )
        )
    return rows


def ratio(r):
    return f"{r['median']:.3f}× [{r['low']:.3f}, {r['high']:.3f}]"


def report(rows, prior, visits, differing):
    print("# WCS construction and image workflows\n")
    print(
        "[Study design](METHOD.md) · [Interactive results](results.html) · "
        "[Parity and limits](PROOF.md)\n"
    )
    print("Times are medians in milliseconds. The ratios use paired elapsed times from")
    print("12 rounds, with 95% bootstrap intervals in brackets. The repeat arm runs")
    print("stock Astropy again. A larger ratio favors the accelerated path.\n")
    for i, row in enumerate(rows):
        if i in (0, 4):
            print("## Time per constructor\n" if i == 0 else "\n## Time per complete operation\n")
            print("| Case | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |")
            print("|---|---:|---:|---:|---:|---|")
        w = row["clocks"]["wall"]
        print(
            f"| [{row['label']}]({row['task']}.json) | {w['stock']:.3f} | {w['current']:.3f} | "
            f"{ratio(row['pair'])} | {ratio(row['control'])} | {row['verdict']} |"
        )
    m = rows[-1]
    print(
        f"\nThe existing mapping and sampling scope took {m['clocks']['wall']['previous']:.3f} ms. "
        f"Adding header preparation measured {ratio(m['previous'])} against that baseline "
        f"({m['increment'].lower()}). The total M17 speedup includes all three operations. "
        "Only M17 replays a selected project. The TESS export includes opening each file "
        "and writing 80 corners to ECSV. It leaves the image pixels unread.\n"
    )
    print("## Replication before the final two guards\n")
    print("The first campaign used the same inputs and timing protocol with a different binary.")
    print("The final version checks time-pixel bounds and the presence of alternate axes.\n")
    print("| Case | Stock / scoped | Stock / repeat | Decision |")
    print("|---|---:|---:|---|")
    for r in prior:
        print(
            f"| [{r['label']}](first/{r['task']}.json) | {ratio(r['pair'])} | "
            f"{ratio(r['control'])} | {r['verdict']} |"
        )
    print(
        f"\nFor the earlier M17 job the incremental ratio was {ratio(prior[-1]['previous'])} "
        f"({prior[-1]['increment'].lower()})."
    )
    print(
        "Cross-run differences in the observed results appeared in " + ", ".join(differing) + "."
        if differing
        else "All six reference records also matched between campaigns."
    )
    print("\n## Resources on the final version\n")
    print("CPU milliseconds use the same units per call or complete operation. Peak RSS")
    print("is the largest observed value including setup, across all arms.\n")
    print("| Case | Processor | Stock CPU | Scoped CPU | Peak MiB |")
    print("|---|---|---:|---:|---:|")
    for r in rows:
        cpu = r["clocks"]["cpu"]
        print(
            f"| {r['label']} | {r['model']} | {cpu['stock']:.3f} | "
            f"{cpu['current']:.3f} | {r['peak']:.1f} |"
        )
    repo = "https://github.com/BowangLan/rastropy"
    print(
        f"\nThe verifier checks {visits} visits counting warm-ups across both campaigns. "
        f"[Five jobs]({repo}/actions/runs/{RUN}) at [{REVISION[:7]}]({repo}/tree/{REVISION}) · "
        f"[M17]({repo}/actions/runs/{MOSAIC_RUN}) at [{MOSAIC[:7]}]({repo}/tree/{MOSAIC}) · "
        f"[Earlier run]({repo}/actions/runs/{FIRST_RUN}) at [{FIRST[:7]}]({repo}/tree/{FIRST}) · "
        "[Main checksums](pins.json) · [Earlier checksums](first/pins.json)."
    )


def chart(rows, update):
    path = HERE / "results.html"
    s = path.read_text()
    match = re.search(r'<script type="application/json" id="data">(.*?)</script>', s, re.S)
    require(match is not None, "missing chart data")
    if update:
        txt = json.dumps(rows, sort_keys=True, allow_nan=False, separators=(",", ":"))
        path.write_text(s[: match.start(1)] + txt + s[match.end(1) :])
    else:
        require(json.loads(match[1]) == rows, "chart differs from paired records")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--update-chart", action="store_true")
    args = p.parse_args()
    data = load()
    n = verify(data)
    rows = calculate(data)
    chart(rows, args.update_chart)
    first = load(True)
    n += verify(first, first=True)
    report(
        rows,
        calculate(first),
        n,
        [k for k in TASKS if data[k]["reference"] != first[k]["reference"]],
    )
