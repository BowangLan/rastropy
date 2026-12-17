"""Recreate the Markdown report and the data underlying the interactive view."""

import argparse
import json
import re
from pathlib import Path
from statistics import median

import numpy as np
from audit import SIZE, TASKS, WARNINGS, audit, load, prior
from study import ARMS, CASES, HERE, SEED, require

LABELS = {
    "elapsed_ns": "Full Kepler-69 notebook",
    "loading": "Load light curves · cell 8",
    "search_cell_ns": "Transit search · cells 15 and 32",
}
PAIRS = (("stock", "current"), ("previous", "current"), ("stock", "control"))


def parse_times(data):
    visits = [g["samples"] for g in data["rounds"][1:]]
    boot = np.random.default_rng(SEED).integers(0, 12, size=(10000, 12))
    for task in ("quarter", "eight", "seventeen", "sdss", "headers", "literals", "valid"):
        times = {arm: np.array([v[arm]["rows"][task]["wall"] for v in visits]) for arm in ARMS}
        ratios = [prior.ratio(times[a] / times[b], boot) if a in times else None for a, b in PAIRS]
        control = ratios[-1]
        stable = control["low"] >= 0.95 and control["high"] <= 1.05
        control["decision"] = "Stable" if stable else "Unstable"
        ratios[0]["decision"] = prior.classify(ratios[0], stable)
        yield dict(
            task=task,
            title=CASES[task],
            phase="read" if task in ("quarter", "eight", "seventeen", "sdss") else "parse",
            seconds={a: float(np.median(t) / 1e9) for a, t in times.items()},
            stable=stable,
            pairs=ratios,
        )


def summarize(data):
    groups = data["kepler"]["rounds"][1:]
    for task, label in LABELS.items():
        times = {}
        for arm in prior.ARMS:
            rows = [g["samples"][arm] for g in groups]
            times[arm] = [
                r["cell_wall_ns"]["cell-08"] if task == "loading" else r[task] for r in rows
            ]
        row = prior.summarize("elapsed_ns" if task == "loading" else task, times)
        row.update(task=task, title=label, phase="notebook")
        yield row
    yield from parse_times(data["tables"])


def ratio(p):
    return f"{p['ratio']:.3f}× ({p['low']:.3f}–{p['high']:.3f})"


def decision(row, i):
    return row["pairs"][i]["decision"] if row["stable"] else "Unstable control"


def notebook_budget(record):
    rows = [g["samples"] for g in record["rounds"][1:]]

    def seconds(values):
        return median(values) / 1e9

    print("\n### What would reaching 100× require?\n")
    print("The time budget is one hundredth of each stock visit. In a hypothetical")
    print("calculation, remove the complete loading and transit search cells from")
    print("each current visit and hold every other cost fixed. Compare the remainder")
    print("with that round's budget. The calculation assumes fixed costs.\n")
    budget = [r["stock"]["elapsed_ns"] / 100 for r in rows]
    current = [r["current"] for r in rows]
    remainders = [
        r["elapsed_ns"] - r["cell_wall_ns"]["cell-08"] - r["search_cell_ns"] for r in current
    ]
    multiples = [left / limit for left, limit in zip(remainders, budget, strict=True)]
    print(
        f"Median budget **{seconds(budget):.3f} s**. Median remaining time "
        f"**{seconds(remainders):.3f} s**. The remaining time spans "
        f"{min(multiples):.1f}–{max(multiples):.1f} times the budget.\n"
    )
    print("Median seconds by clock. Cell groups are disjoint. Medians need not add up.\n")
    print("| Clock | Stock | Current |")
    print("|---|---:|---:|")
    parts = {
        "Launch, checks and work outside cell timers": (),
        "Imports and plotting setup": (4,),
        "Load light curves": (8,),
        "Stitch and flatten": (11,),
        "Searches": (15, 32),
        "Other cells including diagnostics and plotting": (
            10,
            17,
            19,
            23,
            25,
            27,
            29,
            34,
            36,
            38,
            39,
            45,
        ),
    }
    cells = [cell for lst in parts.values() for cell in lst]
    require(sorted(cells) == sorted(prior.CELLS), "cell partition")
    for label, subset in parts.items():
        values = []
        for arm in ("stock", "current"):
            visits = [r[arm] for r in rows]
            values.append(
                seconds(
                    [
                        sum(r["cell_wall_ns"][f"cell-{c:02d}"] for c in subset)
                        if subset
                        else r["elapsed_ns"] - r["summed_cell_ns"]
                        for r in visits
                    ]
                )
            )
        print(f"| {label} | {values[0]:.4f} | {values[1]:.4f} |")


def write_report(records, rows, same):
    print("# Unit parsing on real FITS products and in the Kepler-69 notebook\n")
    print("Each ratio is the median of within-round wall time ratios. Numbers in parentheses")
    print("are paired 95% bootstrap intervals. A ratio above one favors the new scope.")
    print("Times are arm medians. Their quotient can differ from the paired result.\n")
    print("## Notebook on one logical CPU\n")
    print("Eight measured rounds. Current uses transit search, clipping, binning and unit parsing.")
    print("Previous omits the unit scope on the same build. Stock and control use Astropy.")
    print("Only the full elapsed clock can contribute to the Lightkurve vote.\n")
    print("| Clock | Stock s | Current s | Stock / current | Stock / control | Decision |")
    print("|---|---:|---:|---:|---:|---|")
    for row in rows[:3]:
        t = row["seconds"]
        a, _, c = row["pairs"]
        print(
            f"| {row['title']} | {t['stock']:.4f} | {t['current']:.4f} | {ratio(a)} | "
            f"{ratio(c)} | {decision(row, 0)} |"
        )
    print("\n### Contribution of unit parsing\n")
    print("| Clock | Previous s | Current s | Previous / current | Decision |")
    print("|---|---:|---:|---:|---|")
    for row in rows[:3]:
        t = row["seconds"]
        print(
            f"| {row['title']} | {t['previous']:.4f} | {t['current']:.4f} | "
            f"{ratio(row['pairs'][1])} | {decision(row, 1)} |"
        )
    print("\nEvery pair matched on the selected observations in 17 cells, including nine plots.")
    print("The current validation run recorded 108 generic parses, three suggestion searches")
    print("and 150 same-registry repeats. All 153 underlying unknown expressions went")
    print("through the reference grammar. All visits restored the original methods.")
    if same:
        print("The observation digest also matches the earlier reference run.")
    else:
        print("The earlier reference digest differs across runs. Equivalence across hosts is open.")
    notebook_budget(records["kepler"])
    print("\n## FITS reads and isolated operations\n")
    print("Twelve measured rounds. Each operation includes entering and leaving the scope.")
    print("The file cases count rows. The other cases count calls, including repeats.\n")
    print(
        "| Operation | Count | Warnings | Stock ms | Current ms | "
        "Stock / current | Stock / control | Decision |"
    )
    print("|---|---:|---:|---:|---:|---:|---:|---|")
    for row in rows[3:]:
        t, key = row["seconds"], row["task"]
        a, _, c = row["pairs"]
        print(
            f"| {row['title']} | {SIZE[key]:,} | {WARNINGS[key]} | "
            f"{1000 * t['stock']:.3f} | {1000 * t['current']:.3f} | {ratio(a)} | "
            f"{ratio(c)} | {decision(row, 0)} |"
        )
    print("\nAll 39 visits matched the seven stock observation hashes. The default unit")
    print("registry rejected 14 of the 102 source literals with matching ValueErrors.")
    print("The recognized sample contains the other 88 calls repeated 32 times.")
    print("The 306 nonempty Kepler units come from these same files. Their cost is")
    print("already included in table reads. The SDSS validation reached the native")
    print("suggestion filter once. No table or isolated call earns a project vote.\n")
    print("### CPU cost and memory\n")
    print("Median process CPU time summed over seven operations per visit. Peak resident")
    print("memory is the median worker high-water mark including startup and output checks.\n")
    print("| Arm | CPU s | Peak MiB |")
    print("|---|---:|---:|")
    for arm in ARMS:
        visits = [g["samples"][arm] for g in records["tables"]["rounds"][1:]]
        cpu = median(sum(r["cpu"] for r in v["rows"].values()) for v in visits)
        mem = median(v["rss"] for v in visits)
        print(f"| {arm} | {cpu / 1e9:.4f} | {mem / 1024:.1f} |")
    print("\n## Run provenance\n")
    for key, study in records.items():
        host = study["host"]
        print(f"* [{key}]({key}.json) ran on {host['model']} with Python {host['python']}.")
    rev = records["kepler"]["host"]["revision"]
    print(
        f"\n[Measured commit](https://github.com/BowangLan/rastropy/tree/{rev}) · "
        "[Method](METHOD.md) · [Proof limits](PROOF.md) · [Checksums](pins.json)"
    )


def chart(rows, write):
    path = HERE / "results.html"
    html = path.read_text()
    pattern = r'(<script id="records" type="application/json">)(.*?)(</script>)'
    match = re.search(pattern, html, re.S)
    require(match is not None, "chart")
    encoded = json.dumps(rows, allow_nan=False, sort_keys=True, separators=(",", ":"))
    if write:
        path.write_text(html[: match.start(2)] + encoded + html[match.end(2) :])
    else:
        require(json.loads(match[2]) == rows, "chart data")


def repeat(work, archived):
    """Summarize another run without silently overwriting the published results."""
    records = {task: prior.read(work / task / "measurements.json") for task in TASKS}
    for task, record in records.items():
        require(record["sources"] == archived[task]["sources"], "different study inputs")
    same = audit(records)
    return {
        "hosts": {k: r["host"] for k, r in records.items()},
        "historical_notebook_digest_repeats": same,
        "pairs": PAIRS,
        "timings": list(summarize(records)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--update-chart", action="store_true")
    mode.add_argument("--repeat", type=Path, help="audit the two new runs and print ratios as JSON")
    args = parser.parse_args()
    data = load()
    history = audit(data)
    if args.repeat:
        print(json.dumps(repeat(args.repeat, data), allow_nan=False, indent=2))
    else:
        rows = list(summarize(data))
        chart(rows, args.update_chart)
        write_report(data, rows, history)
