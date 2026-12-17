"""Rebuild the TESS comparison and chart data from paired measurements."""

import argparse
import json
import re
from statistics import median

import numpy as np
from audit import REVISION, load, verify
from study import HERE, SEED, SIZES, TASKS

from docs.benchmarks.development275.schedule import require

RUN = 50075544782
LABELS = dict(
    medium="1,024 peaks",
    large="16,384 peaks",
    super="54,268 peaks",
    exposure="One FITS exposure",
    series="Ten FITS exposures",
    astropy="8,192 Astropy cutouts",
    photutils="8,192 Photutils cutouts",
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
                array=estimate("array", "current") if task in SIZES else None,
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
    print("# TESS centroid and cutout results\n")
    print("Each ratio is a median of 12 paired wall-time ratios. Brackets show a")
    print("95% bootstrap interval. Each time is a median in milliseconds. The")
    print("three prepared catalogs overlap and use one detector image. The")
    print("tracking jobs include FITS reads, median subtraction, initial peak")
    print("selection and measuring positions. The cutout jobs sum the stamps")
    print("and collect their bounds. Each job used a separate runner.\n")
    print("| Task | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |")
    print("|---|---:|---:|---:|---:|---|")
    for r in rows:
        w = r["clocks"]["wall"]
        print(
            f"| [{r['label']}]({r['task']}.json) | {w['stock']:.3f} | {w['current']:.3f} | "
            f"{ratio(r['pair'])} | {ratio(r['control'])} | {r['verdict']} |"
        )
    print("\n## Independent array comparison\n")
    print("The separate NumPy method groups stamps by clipped dimensions.")
    print("It uses integer centers and a fixed 7 × 7 window. It runs last in")
    print("each round, so cache and order effects can influence these ratios.\n")
    print("| Prepared catalog | NumPy ms | Scoped ms | NumPy / scoped |")
    print("|---|---:|---:|---:|")
    for r in rows:
        if r["array"]:
            w = r["clocks"]["wall"]
            print(f"| {r['label']} | {w['array']:.3f} | {w['current']:.3f} | {ratio(r['array'])} |")
    print("\n## Resources and checks\n")
    print("Each job used one logical CPU in a warm process. RSS is the")
    print("high-water mark over all methods and validation within a job.\n")
    print("| Task | CPU model | Stock CPU ms | Scoped CPU ms | Peak MiB |")
    print("|---|---|---:|---:|---:|")
    for r in rows:
        c = r["clocks"]["cpu"]
        print(
            f"| {r['label']} | {r['model']} | {c['stock']:.3f} | "
            f"{c['current']:.3f} | {r['peak']:.1f} |"
        )
    print(f"\nAll {visits} visits matched the output observations of the local")
    print("preflight and their own stock reference. Warnings and hook leaks")
    print("were absent. The prepared NumPy observations also matched.")
    print("The pipeline centroids of the first frame match the full prepared")
    print("catalog. Both cutout implementations agree on the bounds and sums.")
    print("Native call counts come from the unscored validation visits.\n")
    print(f"The [timed revision](https://github.com/BowangLan/rastropy/tree/{REVISION})")
    print(
        f"was built by these [public jobs](https://github.com/BowangLan/rastropy/actions/runs/{RUN})."
    )
    print("The subsequent Python adapter accepts additional coordinate layouts.")
    print("It was checked separately for output parity. These times apply to the")
    print("measured revision only. See [method](METHOD.md), [checksums](pins.json),")
    print("[equivalence limits](PROOF.md) and [reproduction steps](README.md).")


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
