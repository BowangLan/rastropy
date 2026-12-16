"""Reconstruct the UTC timing series from the underlying process records."""

import argparse
import json
import re
from pathlib import Path

import numpy as np
from run import ARMS, CASES, HERE, SCHEDULES, digest, plan, read, validation

from docs.benchmarks.development275 import schedule
from docs.benchmarks.development275.schedule import SEED, require, sha

REVISION = "78dfc1441ddc2d1b8b2d1034e21f25a8e9c31df3"
NATIVE = "2c8fa542eab84a653156c0118d4f9dc9182186b0b8f8f2b64eee48c08db8ecc7"
ARCHIVE = HERE / "measurements.json"
COMMON = ("host", "versions", "code", "replay")
LABEL = {
    "adapted": "Corrected tutorial",
    "medium": "100,000 photons",
    "large": "1,000,000 photons",
    "super": "3,776,789 photons",
}
CAPTIONS = ["Stock control", "Prior scope", "Current scope", "Prior / current"]


PHOTONS = tuple(case for case in CASES if case not in SCHEDULES)


def collect(folder, cases=CASES):
    data = {"cases": {}}
    for case in cases:
        group = data["cases"][case] = {"records": []}
        directory = folder / case
        names = [f"{i:02d}-{a}.json" for i, (_, a) in enumerate(plan(case))]
        require(set(names) == {p.name for p in directory.glob("*.json")}, "worker list")
        rows = [read(directory / name) for name in names]
        validation(case, rows)
        for row in rows:
            signature = digest(row)
            for key in COMMON:
                require(data.setdefault(key, row[key]) == row.pop(key), key)
            out = row.pop("output")
            if case in SCHEDULES:
                row["figures"] = out.pop("figures")
            require(group.setdefault("output", out) == out, "common output")
            group["records"].append(dict(row, signature=signature))
    return data


def validate(data, published=True, cases=CASES):
    require(set(data["cases"]) == set(cases), "cases")
    require(data["host"]["schedule"] == sha(Path(schedule.__file__)), "pairing")
    if published:
        require(data["host"]["revision"] == REVISION, "measured revision")
    complete = {}
    builds = set()
    for case in cases:
        group = data["cases"][case]
        rows = []
        for record in group["records"]:
            row = {**record, **{k: data[k] for k in COMMON}}
            signature = row.pop("signature")
            output = group["output"].copy()
            if case in SCHEDULES:
                output["figures"] = row.pop("figures")
            row["output"] = output
            require(signature == digest(row), "worker signature")
            if row["native"] is not None:
                builds.add(row["native"])
            rows.append(row)
        validation(case, rows)
        complete[case] = rows
    require(len(builds) == 1 and (not published or builds == {NATIVE}), "native extension")
    return complete


def verdict(control, point, low, high):
    if not control:
        return "Inconclusive"
    if low >= 100:
        return "Clears 100×"
    if point > 1.05 and low > 1:
        return "Gain"
    if point < 1 / 1.05 and high < 1:
        return "Regression"
    return "No clear change"


def summarize(case, rows):
    gate = rows[3]
    timed = rows[4:]

    def matrix(key):
        return np.array([[r[key] for r in timed if r["arm"] == a] for a in ARMS])

    times = matrix("elapsed_ns")
    require(times.shape == (4, 8), "complete paired blocks")
    m = np.median(times, axis=1)
    samples = np.random.default_rng(SEED).integers(0, 8, (10000, 8))
    estimates = np.median(times[:, samples], axis=2)
    pairs = []
    for i, (a, b) in enumerate([(0, 1), (0, 2), (0, 3), (2, 3)]):
        point = m[a] / m[b]
        low, high = np.percentile(estimates[a] / estimates[b], [2.5, 97.5])
        if i == 0:
            stable = bool(0.95 <= low <= high <= 1.05)
            decision = "Stable" if stable else "Inconclusive"
        else:
            decision = verdict(stable, point, low, high)
        pairs.append(
            dict(
                label=CAPTIONS[i],
                ratio=float(point),
                low=float(low),
                high=float(high),
                decision=decision,
            )
        )
    hits = sum(
        n for op, backend, _, n in gate["calls"] if op == "time.utc_offset" and backend == "rust"
    )
    return dict(
        case=case,
        title=LABEL[case],
        elapsed=(m / 1e9).tolist(),
        hits=hits,
        cpu=None if case == "adapted" else (np.median(matrix("cpu_ns"), axis=1) / 1e9).tolist(),
        rss=(np.max(matrix("peak_kib"), axis=1) / 1024).tolist(),
        accepted=gate["output"].get("accepted"),
        pairs=pairs,
    )


def chart(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def plots(rows):
    stock = {
        (i, digest(p))
        for r in rows
        if r["arm"] in ("stock", "control")
        for i, p in enumerate(r["output"]["figures"])
    }
    checks = [
        (i, digest(p)) in stock
        for r in rows
        if r["arm"] == "current"
        for i, p in enumerate(r["output"]["figures"])
    ]
    return sum(checks), len(checks)


def render(archive, rows, summary):
    print("# UTC exposure windows\n")
    if "original" in rows:
        print("The unmodified tutorial failed at the same step in all four processes.")
    if "adapted" in rows:
        print("The timed variant has two source corrections.")
    print("Each photon tier includes")
    print("the FITS read, conversion, window grid and selection. The [protocol](METHOD.md)")
    print("defines the clocks and controls. Each timed case uses eight matched rounds.\n")
    print("## Elapsed time\n")
    print("Medians in seconds. The previous and current scopes use the same extension.")
    print("The last column counts native UTC additions and subtractions in one separate")
    print("audit process. It excludes other accelerated operations.\n")
    print("| Workload | Stock | Control | Prior | Current | UTC shifts |")
    print("|---|---:|---:|---:|---:|---:|")
    for r in summary:
        values = " | ".join(f"{s:.5f}" for s in r["elapsed"])
        print(f"| {r['title']} | {values} | {r['hits']:,} |")
    print("\n## Ratios of medians\n")
    print("The first three ratios divide stock elapsed time by the named arm.")
    print("The last divides prior by current to isolate the change in the adapter.")
    print("An unstable stock control overrides the performance decision. The")
    print("intervals use 10,000 paired bootstrap samples without multiplicity adjustment.\n")
    print("| Workload | Comparison | Ratio | 95% interval | Decision |")
    print("|---|---|---:|---:|---|")
    for r in summary:
        for p in r["pairs"]:
            print(
                f"| {r['title']} | {p['label']} | {p['ratio']:.3f}× | "
                f"{p['low']:.3f}–{p['high']:.3f} | {p['decision']} |"
            )
    print("\n## Checks\n")
    for c in SCHEDULES:
        if c not in rows:
            continue
        matched, n = plots(rows[c])
        print(f"* {c.capitalize()} had {matched}/{n} candidate rasters matching a stock")
        print("  raster at the same plot index. All captured scientific curves agreed.")
    for r in summary:
        if r["case"] not in PHOTONS:
            continue
        print(f"* {r['title']} yielded {r['accepted']:,} complete one-minute windows.")
    print("\nAll stock, control, prior and current records matched the selected")
    print("outputs. Each mask matched the calculation in mission elapsed seconds.")
    print("These cases carry no additional project weight.\n")
    print("## Resources\n")
    print("Maximum process RSS in MiB across timed runs, including validation.\n")
    for key in ("rss", "cpu"):
        if key == "cpu":
            print("\nMedian process CPU seconds for the photon calculation only.\n")
        print("| Workload | Stock | Control | Prior | Current |")
        print("|---|---:|---:|---:|---:|")
        for r in summary:
            if r[key] is not None:
                vals = " | ".join(f"{v:.4f}" for v in r[key])
                print(f"| {r['title']} | {vals} |")
    h = archive["host"]
    print(f"\n{h['model']}, CPU {h['cpus'][0]}, Python {h['python']}, Astropy 7.2.4,")
    print(f"NumPy 2.5.5 and Astroplan 0.10.1. Revision `{h['revision']}`.")
    print(f"Extension SHA-256 `{next(iter(rows.values()))[3]['native']}`.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fresh", type=Path)
    p.add_argument("--publish", action="store_true")
    p.add_argument("--photons", action="store_true", help="Check only the three Fermi sizes")
    args = p.parse_args()
    if args.photons and (not args.fresh or args.publish):
        p.error("--photons requires --fresh and cannot publish")
    cases = PHOTONS if args.photons else CASES
    data = collect(args.fresh, cases) if args.fresh else read(ARCHIVE)
    rows = validate(data, published=args.publish or not args.fresh, cases=cases)
    summary = [summarize(k, v) for k, v in rows.items() if k != "original"]
    if args.publish:
        ARCHIVE.write_text(json.dumps(data, indent=2, allow_nan=False, sort_keys=True) + "\n")
        html = HERE / "results.html"
        content, count = re.subn(
            r'(<script id="records" type="application/json">).*?(</script>)',
            lambda m: m[1] + chart(summary) + m[2],
            html.read_text(),
            flags=re.DOTALL,
        )
        require(count == 1, "chart slot")
        html.write_text(content)
    render(data, rows, summary)


if __name__ == "__main__":
    main()
