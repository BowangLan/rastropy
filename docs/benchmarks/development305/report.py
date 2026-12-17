"""Summarize paired Julian-date visits with one resample per whole round."""

import argparse
import json
import re
from statistics import median

import numpy as np
from audit import FIRST, FIRST_RUN, REVISION, RUN, TASKS, cross, load, verify
from study import HERE, SEED

from docs.benchmarks.development275.schedule import require

LABELS = dict(
    medium="8,192 dates",
    large="131,072 dates",
    full="829,357 observed dates",
    super="4,146,785 dates · repeated",
    unicode="131,072 dates · Unicode",
    file="829,357 dates · file I/O",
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
        clocks = {
            k: {arm: median(v[arm][k] for v in samples) / 1e6 for arm in samples[0]}
            for k in ("cpu", "wall")
        }
        rows.append(
            dict(
                task=task,
                label=LABELS[task],
                pair=pair,
                control=control,
                stable=stable,
                clocks=clocks,
                verdict=verdict(pair, stable),
                model=d["host"]["model"],
                warmup={
                    arm: sample["wall"] / 1e6 for arm, sample in d["rounds"][0]["samples"].items()
                },
                peak=max(v["rss_kib"] for r in d["rounds"] for v in r["samples"].values()) / 1024,
            )
        )
    return rows


def ratio(r):
    return f"{r['median']:.3f}× [{r['low']:.3f}, {r['high']:.3f}]"


def report(rows, prior, visits):
    print("# Decimal MJD input and JD export\n")
    print("[Method](METHOD.md) · [Interactive results](results.html) · [Parity](PROOF.md)\n")
    print("Each time is the median elapsed milliseconds for one complete call sequence.")
    print("Ratios use the median of 12 paired rounds with 95% bootstrap intervals.")
    print("A repeat runs stock Astropy again. An unstable repeat leaves the speed unresolved.\n")
    for title, edition, prefix in [
        ("Direct NumPy output", rows, ""),
        ("Earlier output with an extra copy", prior, "first/"),
    ]:
        print("## " + title + "\n")
        print("| Rows and case | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |")
        print("|---|---:|---:|---:|---:|---|")
        for row in edition:
            w = row["clocks"]["wall"]
            print(
                f"| [{row['label']}]({prefix}{row['task']}.json) | {w['stock']:.3f} | "
                f"{w['current']:.3f} | {ratio(row['pair'])} | {ratio(row['control'])} | "
                f"{row['verdict']} |"
            )
        print()
    print("The first four cases use byte strings. The largest repeats the entire")
    print("column five times. The file case adds local ASCII read and write.")
    print("Hosts differ across jobs and campaigns. A difference between campaigns")
    print("cannot establish the isolated effect of eliminating a copy.\n")
    print("## First visit with direct output\n")
    print("These are single observations in milliseconds, excluded from the estimates.")
    print("The fixed order was stock, repeat stock, then scoped. The first scoped")
    print("call includes lazy imports and dispatch tracing. The interpreter and")
    print("Astropy were already running. Use these to gauge setup cost only.\n")
    print("| Rows and case | Stock | Repeat | Scoped |")
    print("|---|---:|---:|---:|")
    for r in rows:
        warm = r["warmup"]
        print(
            f"| {r['label']} | {warm['stock']:.3f} | {warm['control']:.3f} | "
            f"{warm['current']:.3f} |"
        )
    print()
    print("## CPU time and peak memory\n")
    print("CPU times are median milliseconds for each arm. The process high-water")
    print("mark includes all arms, warm-ups, preparation and verification.\n")
    print("| Output | Rows and case | Runner | Stock CPU | Scoped CPU | Peak MiB |")
    print("|---|---|---|---:|---:|---:|")
    for name, edition in [("Direct", rows), ("Earlier", prior)]:
        for r in edition:
            cpu = r["clocks"]["cpu"]
            print(
                f"| {name} | {r['label']} | {r['model']} | {cpu['stock']:.3f} | "
                f"{cpu['current']:.3f} | {r['peak']:.1f} |"
            )
    repo = "https://github.com/BowangLan/rastropy"
    print(
        f"\nThe verifier checks {visits} visits including warm-ups. "
        f"[Direct]({repo}/actions/runs/{RUN}) at [{REVISION[:7]}]({repo}/tree/{REVISION}) · "
        f"[Earlier]({repo}/actions/runs/{FIRST_RUN}) at [{FIRST[:7]}]({repo}/tree/{FIRST}) · "
        "[Direct checksums](pins.json) · [Earlier checksums](first/pins.json)."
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
    data, first = load(), load(True)
    n = verify(data) + verify(first, first=True)
    cross(data, first)
    rows, prior = calculate(data), calculate(first)
    chart(dict(direct=rows, earlier=prior), args.update_chart)
    report(rows, prior, n)
