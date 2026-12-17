"""Rebuild the Kepler comparison and chart data from paired measurements."""

import argparse
import json
import re
from statistics import median

import numpy as np
from audit import CONSTRUCTION, REVISION, TASKS, load, verify
from study import HERE, SEED

from docs.benchmarks.development275.schedule import require

RUN = 50089055172
BUILD_RUN = 50090960030
LABELS = dict(
    medium="661 events · 5 quarters",
    large="2,088 events · 17 quarters",
    super="1,024 keys · 16.8M simulated rows",
    windows="465 desaturation windows",
    export="17 FITS files to ECSV",
    sampled="Kepler · Sampled",
    binned="Kepler · Binned",
    million="1.05M ordered simulated rows",
    shuffled="1.05M shuffled simulated rows",
)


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
        if not stable:
            verdict = "Unstable control"
        elif pair["low"] >= 100:
            verdict = "At least 100×"
        elif pair["low"] > 1 and pair["median"] > 1.05:
            verdict = "Gain"
        elif pair["high"] < 1 and pair["median"] < 1 / 1.05:
            verdict = "Regression"
        else:
            verdict = "Inconclusive"
        clocks = {
            k: {
                arm: median(v[arm][k] for v in samples) / 1e6 / d.get("builds", 1)
                for arm in samples[0]
            }
            for k in ("cpu", "wall")
        }
        rows.append(
            dict(
                task=task,
                label=LABELS[task],
                pair=pair,
                control=control,
                stable=stable,
                direct=estimate("direct", "current") if task == "export" else None,
                clocks=clocks,
                verdict=verdict,
                model=d["host"]["model"],
                peak=max(v["rss_kib"] for r in d["rounds"] for v in r["samples"].values()) / 1024,
            )
        )
    return rows


def ratio(r):
    return f"{r['median']:.3f}× [{r['low']:.3f}, {r['high']:.3f}]"


def report(rows, visits):
    print("# Kepler time index measurements\n")
    print("Times are medians in milliseconds. Each ratio is the median of 12 paired")
    print("wall-time ratios with a 95% bootstrap interval. Each case used one CPU")
    print("on a separate runner. The prepared catalogs overlap. Rows measure")
    print("related operations and add no votes to the project workflow count.\n")
    for i, row in enumerate(rows):
        if i in (0, 5):
            print("## Retrieval and export\n" if not i else "\n## Time per constructor\n")
            print("| Task | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |")
            print("|---|---:|---:|---:|---:|---|")
        wall = row["clocks"]["wall"]
        print(
            f"| [{row['label']}]({row['task']}.json) | {wall['stock']:.3f} | "
            f"{wall['current']:.3f} | {ratio(row['pair'])} | "
            f"{ratio(row['control'])} | {row['verdict']} |"
        )
        if row["direct"]:
            print(
                f"\nWhen the bit mask already identifies the rows, direct selection took "
                f"{wall['direct']:.3f} ms including FITS input and ECSV output. "
                f"Direct / scoped was {ratio(row['direct'])}. All export arms wrote "
                "identical files."
            )
    print("\n## Resources\n")
    print("Times below are process CPU milliseconds per operation. Peak RSS is the")
    print("highest shared process reading across all arms, including setup.\n")
    print("| Case | Processor | Stock CPU | Scoped CPU | Peak MiB |")
    print("|---|---|---:|---:|---:|")
    for r in rows:
        cpu = r["clocks"]["cpu"]
        print(
            f"| {r['label']} | {r['model']} | {cpu['stock']:.3f} | {cpu['current']:.3f} | "
            f"{r['peak']:.1f} |"
        )
    repo = "https://github.com/BowangLan/rastropy"
    print(
        f"\nThe verifier checks {visits} visits including discarded warm-ups. "
        f"[Retrieval run]({repo}/actions/runs/{RUN}) at "
        f"[{REVISION[:7]}]({repo}/tree/{REVISION}) · "
        f"[Constructor run]({repo}/actions/runs/{BUILD_RUN}) at "
        f"[{CONSTRUCTION[:7]}]({repo}/tree/{CONSTRUCTION}). "
        "The export measurement predates native order checking. No combined "
        "speedup is inferred. See [retrieval](METHOD.md), [construction](ORDER.md), "
        "[checksums](pins.json) and [parity limits](PROOF.md)."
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
    report(rows, n)
