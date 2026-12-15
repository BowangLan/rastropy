"""Recompute and check the paired measurements without the external datasets."""

import argparse
import json
import re
from pathlib import Path
from statistics import median

import numpy as np
from measure import DIAGNOSTIC, ORDER, check_meta, validate
from schedule import ENV, HERE, ROOT, SEED, require, sha
from sightlines import CATALOG, SIZES
from sightlines import ORDER as SDSS_ORDER


def read(file):
    return json.loads(file.read_bytes())


def collect(folder, path):
    plan = read(folder / "plan.json")
    check_meta(plan)
    names = [f"{n:02}-{a}" for n, a in enumerate(a for row in ORDER for a in row)]
    require({p.stem for p in folder.glob("*.json")} == {"plan", *names}, "worker list")
    rows = []
    for name in names:
        require((folder / (name + ".log")).read_text().strip() == DIAGNOSTIC, "diagnostic")
        row = read(folder / (name + ".json"))
        validate(row, name.split("-")[1], plan)
        rows.append(row)
    path.write_text(json.dumps(rows, sort_keys=True, indent=2, allow_nan=False) + "\n")


def validate_sdss(data):
    require(data["worker"] == sha(HERE / "sightlines.py"), "SDSS driver")
    require(data["loader"] == sha(ROOT / "benchmarks/prepare_sdss_dr7.py"), "SDSS loader")
    require(data["catalog"] == CATALOG and data["integrity"]["gzip_CRC_and_EOF_passed"], "catalog")
    require(data["versions"]["astropy"] == "7.2.4", "Astropy version")
    require(data["host"]["schedule"] == sha(HERE / "schedule.py"), "schedule")
    require(data["host"]["environment"] == ENV and len(data["host"]["cpus"]) == 1, "runtime")
    require(data["peak_kib"] > 0 and len(data["cases"]) == len(SIZES), "SDSS sizes")
    for n, case in zip(SIZES, data["cases"], strict=True):
        require(0 < case["unique"] <= n and 0 < case["minimum"] < case["maximum"] <= 6, "redshifts")
        for name in ("input", "output"):
            state = case[name]
            require(
                state["shape"] == [n]
                and state["strides"] == [8]
                and state["flags"] == 1287
                and state["dtype"] == "<f8"
                and re.fullmatch("[0-9a-f]{64}", state["sha256"]),
                name,
            )
        require(len(case["records"]) == 52, "SDSS rounds")
        for j, row in enumerate(case["records"]):
            i, k = divmod(j, 4)
            arm = SDSS_ORDER[i][k]
            require(row["backend"] == arm and row["round"] == i, "SDSS order")
            require(row["hits"] == int(arm in ("scope", "local")), "SDSS dispatch")
            require(row["digest"] == case["output"]["sha256"], "SDSS result")
            require(row["cpu_ns"] > 0 and row["total_ns"] > 0, "SDSS clocks")


def validate_all(plan, rows, sdss):
    check_meta(plan)
    validate_sdss(sdss)
    require(plan["binary"] == sdss["binary"] and plan["host"] == sdss["host"], "host or wheel")
    require(len(rows) == 4 * len(ORDER), "notebook rounds")
    for i, row in enumerate(rows):
        validate(row, ORDER[i // 4][i % 4], plan)


def analyze(title, rows, arms, captions):
    """Each contiguous group of four is one complete paired round."""
    n = len(rows) // 4
    x = np.array([[r["total_ns"] for r in rows if r["backend"] == arm] for arm in arms])
    m = np.median(x, axis=1)
    idx = np.random.default_rng(SEED).integers(0, n, (10_000, n))
    estimates = np.median(x[:, idx], axis=2)
    ratios = []
    pairs = [(0, 1), (0, 2), (0, 3)]
    if arms[-1] == "grid":
        pairs.append((2, 3))
    for (a, b), label in zip(pairs, captions, strict=True):
        lo, hi = np.percentile(estimates[a] / estimates[b], [2.5, 97.5])
        ratio = m[a] / m[b]
        if b == 1:
            control_ok = bool(0.95 <= lo <= hi <= 1.05)
            decision = "Stable" if control_ok else "Inconclusive"
        elif not control_ok:
            decision = "Inconclusive"
        elif lo >= 100:
            decision = "Clears 100×"
        else:
            decision = "Gain" if ratio > 1.05 and lo > 1 else "No clear gain"
        ratios.append(
            dict(
                label=label,
                base=m[a] / 1e9,
                test=m[b] / 1e9,
                ratio=ratio,
                low=lo,
                high=hi,
                decision=decision,
            )
        )
    return dict(title=title, rounds=n, comparisons=ratios)


def sdss_cases(data):
    validate_sdss(data)
    return [
        analyze(
            f"{n:,} quasars",
            c["records"][4:],
            ("stock", "repeat", "scope", "local"),
            ("Stock repeat", "Astropy scope", "Local class"),
        )
        for n, c in zip(SIZES, data["cases"], strict=True)
    ]


def analyze_all(plan, rows, sdss):
    validate_all(plan, rows, sdss)
    return [
        analyze(
            "Three-lens notebook",
            rows,
            ("stock", "repeat", "density", "grid"),
            ("Stock repeat", "Density only", "Both scopes", "Grid vs density only"),
        ),
        *sdss_cases(sdss),
    ]


def describe(cases, plan, rows, sdss, interrupted):
    print("# Measured cosmology workloads\n")
    print(
        "Times are medians in seconds. Intervals resample paired rounds. "
        "The [protocol](METHOD.md) defines the control and decision thresholds.\n"
    )
    for case in cases:
        print(f"## {case['title']}\n")
        print(f"{case['rounds']} measured rounds per method.\n")
        print("| Comparison | Baseline (s) | Candidate (s) | Ratio | 95% interval | Decision |")
        print("|---|---:|---:|---:|---:|---|")
        for r in case["comparisons"]:
            print(
                f"| {r['label']} | {r['base']:.6f} | {r['test']:.6f} | {r['ratio']:.3f}× "
                f"| {r['low']:.3f}–{r['high']:.3f} | {r['decision']} |"
            )
        print()
    if interrupted:
        first = analyze(
            "Uninterrupted rounds",
            rows[:20],
            ("stock", "repeat", "density", "grid"),
            ("Control", "Density", "Both", "Grid"),
        )["comparisons"]
        a, b = first[0], first[2]
        print("## Sensitivity to the interruption\n")
        print(
            "The last round was interrupted. As a post hoc check, keeping just the "
            "first five complete rounds gives a stock repeat interval of "
            f"{a['low']:.3f}–{a['high']:.3f}×. The stock to both-scopes ratio is "
            f"{b['ratio']:.3f}× ({b['low']:.3f}–{b['high']:.3f}×). "
            f"The control decision is **{a['decision'].lower()}**. "
            "The primary analysis above retains all six rounds.\n"
        )
    print("## Process measurements\n")
    print(
        "Median phase and process CPU seconds for the notebook, with maximum peak RSS. "
        "Medians of separate phases need not sum to the median total.\n"
    )
    print("| Method | Mock | Sampling | Plot | CPU | Peak MiB |")
    print("|---|---:|---:|---:|---:|---:|")
    for arm in ("stock", "repeat", "density", "grid"):
        part = [r for r in rows if r["backend"] == arm]
        values = [
            median(r[phase + "_ns"] for r in part) / 1e9 for phase in ("mock", "sample", "draw")
        ]
        values.extend([median(r["cpu_s"] for r in part), max(r["rss_kib"] for r in part) / 1024])
        print(f"| {arm} | " + " | ".join(f"{x:.3f}" for x in values) + " |")
    print(
        f"\nThe single SDSS process peaked at {sdss['peak_kib'] / 1024:.2f} MiB. "
        "All sizes share this process.\n"
    )
    print(
        f"Measured revision `{plan['host']['revision']}` on {plan['host']['model']}, "
        f"{plan['host']['platform']}, Python {plan['host']['python']}. "
        f"Native extension SHA-256 `{plan['binary']}`."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=HERE)
    parser.add_argument("--collect", type=Path, help="raw notebook job directory")
    parser.add_argument("--update-chart", action="store_true")
    args = parser.parse_args()
    folder = args.directory
    if args.collect:
        collect(args.collect, folder / "notebook.json")
    plan, rows, sdss = [read(folder / name) for name in ("plan.json", "notebook.json", "sdss.json")]
    cases = analyze_all(plan, rows, sdss)
    if folder.resolve() == HERE:
        path = HERE / "results.html"
        html = path.read_text()
        start, tail = html.split('<script type="application/json" id="records">')
        payload, end = tail.split("</script>", 1)
        if args.update_chart:
            payload = json.dumps(cases, separators=(",", ":"), allow_nan=False)
            path.write_text(
                start
                + '<script type="application/json" id="records">'
                + payload
                + "</script>"
                + end
            )
        require(json.loads(payload) == cases, "chart drift")
    describe(cases, plan, rows, sdss, interrupted=folder.resolve() == HERE)


if __name__ == "__main__":
    main()
