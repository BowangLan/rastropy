"""Reconstruct paired estimates and compare the distinct sampling choices."""

import argparse
import json
import re
from pathlib import Path
from statistics import median

import numpy as np
from audit import REVISION, audit, load, local, read
from study import ARMS, CASES, CHEAPER, HERE, MODES, SEED, SIZES

from docs.benchmarks.development275.schedule import require

LABELS = {
    **{k: f"M67 · {v} stars" for k, v in SIZES.items()},
    "field": "M67 · image smoothing",
    "spectrum": "SDSS · spectrum smoothing",
}


def calculate(data):
    for task in CASES:
        if task not in data:
            continue
        d = data[task]
        visits = [x["samples"] for x in d["rounds"][1:]]
        indices = np.random.default_rng(SEED).integers(0, len(visits), size=(10000, len(visits)))

        def estimate(den):
            ratio = np.array([r["stock"]["wall"] / r[den]["wall"] for r in visits])
            lo, hi = np.percentile(np.median(ratio[indices], axis=1), [2.5, 97.5])
            return dict(median=float(np.median(ratio)), low=float(lo), high=float(hi))

        pair, control = estimate("current"), estimate("control")
        stable = control["low"] >= 0.95 and control["high"] <= 1.05
        if not stable:
            verdict = "Unstable control"
        elif pair["low"] >= 100:
            verdict = "At least 100×"
        elif pair["median"] > 1.05 and pair["low"] > 1:
            verdict = "Gain"
        elif pair["median"] < 1 / 1.05 and pair["high"] < 1:
            verdict = "Regression"
        else:
            verdict = "Inconclusive"
        clocks = {
            clock: {a: median(r[a][clock] for r in visits) / 1e6 for a in (*ARMS, *CHEAPER)}
            for clock in ("wall", "cpu")
        }
        yield dict(
            task=task,
            label=LABELS[task],
            verdict=verdict,
            pair=pair,
            control=control,
            stable=stable,
            clocks=clocks,
            cpu=d["host"]["model"],
            differences=d["differences"],
            peak=max(v["rss_kib"] for r in d["rounds"] for v in r["samples"].values()) / 1024,
            rounds=len(visits),
        )


def ratio(v):
    return f"{v['median']:.3f}× [{v['low']:.3f}, {v['high']:.3f}]"


def report(data, rows):
    print("# Pixel-integrated Gaussian images and spectra\n")
    print("The [method](METHOD.md) uses 12 balanced rounds after a validation round")
    print("for each job. All times are medians in milliseconds. Each ratio is the")
    print("median of within-round wall time ratios. Brackets contain the 95%")
    print("paired bootstrap interval. The clocks include FITS reading, scope")
    print("entry, all calculations and scope exit in a warm interpreter.\n")
    print("## End-to-end comparisons\n")
    print("| Task | Stock | Repeat stock | Scoped | Stock / scoped | Stock / repeat | Decision |")
    print("|---|---:|---:|---:|---:|---:|---|")
    for r in rows:
        w = r["clocks"]["wall"]
        print(
            f"| [{r['label']}]({r['task']}.json) | {w['stock']:.3f} | {w['control']:.3f} | "
            f"{w['current']:.3f} | {ratio(r['pair'])} | {ratio(r['control'])} | {r['verdict']} |"
        )
    print("\nAll three stellar tests use the same observed plate with nested")
    print("catalogs. They measure injection and exact aperture sums at known")
    print("positions. Smoothing includes construction and convolution. These")
    print("experiments leave the selected Photutils and Specutils guides and the")
    print("[ten-project assessment](../../workflow-notes/project-results.json) unchanged.\n")
    print("## Alternative algorithms\n")
    print("The integrated scope, ordinary center sampling and ordinary factor-ten")
    print("oversampling generate different images. Changed counts, maximum absolute")
    print("differences and mean absolute differences compare each alternative with")
    print("stock integration. Use the before-to-after aperture increment for each")
    print("artificial star or all output pixels for smoothing. Differences are in")
    print("the native numerical units of each input. Each alternative is timed")
    print("after the main triple. The two alternatives exchange order across rounds.\n")
    print("| Task | Integrated ms | Alternative | Time ms | Changed / total | Max | Mean |")
    print("|---|---:|---|---:|---:|---:|---:|")
    for r in rows:
        w = r["clocks"]["wall"]
        for a in CHEAPER:
            v = r["differences"][a]
            print(
                f"| {r['label']} | {w['current']:.3f} | {a} | {w[a]:.3f} | "
                f"{v['changed']:,} / {v['count']:,} | {v['maximum']:.7g} | {v['mean']:.7g} |"
            )
    print("\n## Resources\n")
    print("All runs used one logical CPU. Peak RSS covers the whole job including")
    print("all algorithms and observation checks. CPU medians cover the timed calls.\n")
    print("| Task | Processor | Peak MiB | Stock CPU ms | Scoped CPU ms |")
    print("|---|---|---:|---:|---:|")
    for r in rows:
        c = r["clocks"]["cpu"]
        print(
            f"| {r['label']} | {r['cpu']} | {r['peak']:.1f} | "
            f"{c['stock']:.3f} | {c['current']:.3f} |"
        )
    print("\n## Comparisons and limits\n")
    print("All 335 visits matched the selected reference observations within")
    print("their own job and algorithm. Dispatch recording was confined to the")
    print("35 validation visits. Both extra scoped calls per job verified that")
    print("the center and oversample results still use the original algorithms.\n")
    print("The [local probes](local.json) ran before the timed jobs. Stock and")
    print("scoped integration matched on four stars and both smoothing cases.")
    print("The larger probes used only the scoped path for integration. The")
    print("following fields differ between these probes and the hosted stock")
    print("references for each corresponding method. A table field contains")
    print("the measured columns. Hashes cannot quantify a numerical difference.\n")
    print("| Task | Integrated | Center | Oversampled |")
    print("|---|---|---|---|")
    probes = local()
    for r in rows:
        t = r["task"]
        fields = []
        for mode in MODES:
            key = "current" if mode == "integrate" else mode
            a, b = probes[t][key], data[t]["reference"][mode]
            fields.append(", ".join(sorted(k for k in a if a[k] != b[k])) or "None")
        print(f"| {r['label']} | " + " | ".join(fields) + " |")
    print("\nThe [single-host comparison](CPU.md) measures the effect of changing")
    print("NumPy CPU dispatch on the same workload. Bitwise agreement across")
    print("machines remains open. See the")
    print("[proof obligations](PROOF.md), [reproduction commands](README.md),")
    print(f"[measured commit](https://github.com/BowangLan/rastropy/tree/{REVISION}),")
    print("[public jobs](https://github.com/BowangLan/rastropy/actions/runs/50056977504)")
    print("and [archive checksums](pins.json).")


def chart(rows, update):
    path = HERE / "results.html"
    html = path.read_text()
    result = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    require(result is not None, "chart dataset")
    if update:
        text = json.dumps(rows, separators=(",", ":"), allow_nan=False, sort_keys=True)
        path.write_text(html[: result.start(1)] + text + html[result.end(1) :])
    else:
        require(json.loads(result[1]) == rows, "chart disagrees with records")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--update-chart", action="store_true")
    mode.add_argument("--repeat", type=Path)
    args = p.parse_args()
    data = load()
    audit(data)
    if args.repeat:
        new = {t: read(args.repeat / t / "run.json") for t in CASES}
        audit(new)
        require(all(new[t]["sources"] == data[t]["sources"] for t in CASES), "repeat sources")
        print(json.dumps(list(calculate(new)), indent=2, allow_nan=False))
    else:
        rows = list(calculate(data))
        chart(rows, args.update_chart)
        report(data, rows)
