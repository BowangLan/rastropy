"""Reproduce the tables and plot, binding them to the complete public experiment."""

import argparse
import json
from pathlib import Path

from benchmarks import apparent_benchmark as timing
from benchmarks import gcrs_catalog as catalog
from benchmarks import observing
from benchmarks.time_objects import require

HERE = Path(__file__).resolve().parent
BUILD = "1a849e464b8f55a038d6ed1655db7c3f7cf38f8a0f346afe99062bb58dd8f718"
METHODS = {"C": "Scope", "L": "Local"}
METRICS = {
    "total": "File to separation, wall time",
    "transform": "Frame transformation only, wall time",
    "cpu": "File to separation, CPU time",
}


def read(case, base=HERE):
    return list(map(json.loads, (base / "raw" / (case + ".jsonl")).read_text().splitlines()))


def verify():
    cells = read("cells")
    catalog.audit(cells)
    identity = cells[0]["identity"]
    require(all(r["native"] in (None, BUILD) for r in cells), "parity build")
    cases = []
    for case in timing.SIZES:
        rows = read(case)
        report = timing.summary(rows, case)
        require(report["identity"] == identity and report["native"] == BUILD, "timing build")
        # The earlier study supplies only independent stock outputs, never timings.
        prior = read(case, HERE.parent / "development262")
        observing.validate(prior, case)
        old = prior[0]["output"]
        stock = rows[0]["output"]
        require(all(stock[k] == v for k, v in old.items()), "stock reference drift")
        if case == "super":
            require(stock == cells[0]["output"], "full-file parity reference")
        cases.append(report)
    return cases, cells


def span(bounds):
    return f"{bounds[0]:.3f}–{bounds[1]:.3f}"


def tables(cases, cells):
    yield "# NEOWISE apparent directions\n"
    yield (
        "All times are medians in milliseconds. A and B are fresh stock workers. "
        "Scope uses the Astropy imports with two accelerators. Local uses Rastropy "
        "imports with no scopes. Intervals are 95% paired bootstrap estimates. "
        "Only total wall time is eligible for the 100× test.\n"
    )
    for metric, label in METRICS.items():
        yield f"## {label}\n"
        yield "| Rows | Method | A | B | Candidate | Ratio and interval | A/B interval | Screen |"
        yield "|---:|---|---:|---:|---:|---:|---:|---|"
        for row in cases:
            data = row[metric]
            a, b, *times = data["median_ms"]
            for i, (role, name) in enumerate(METHODS.items()):
                arm = data[role]
                if metric != "total":
                    status = "Diagnostic"
                elif not data["stable"]:
                    status = "Unstable control"
                else:
                    status = "Pass" if arm["clears_threshold"] else "Below floor"
                yield (
                    f"| {row['rows']:,} | {name} | {a:,.2f} | {b:,.2f} | {times[i]:,.2f} "
                    f"| {arm['ratio']:.2f}× ({span(arm['ratio_ci'])}) | {span(data['control_ci'])} "
                    f"| {status} |"
                )
        yield ""
    yield "## Maximum measured worker RSS in MiB\n"
    yield "| Rows | Stock A | Stock B | Scope | Local |"
    yield "|---:|---:|---:|---:|---:|"
    for row in cases:
        yield (
            "| "
            + " | ".join([f"{row['rows']:,}", *(f"{v / 1024:.1f}" for v in row["peak_kib"])])
            + " |"
        )
    yield ""
    yield "## Untimed full-file comparisons\n"
    yield "| HEALPix k5 | Detections | Epochs | SHA-256 of angular separations in degrees |"
    yield "|---:|---:|---:|---|"
    for row in cells[::2]:
        out = row["output"]
        yield f"| {row['job'][0]} | {out['rows']:,} | {out['epochs']} | `{out['separation'][-1]}` |"
    yield ""
    yield "[Method](METHOD.md) · [Records](raw/) · [Interactive view](results.html)"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    cases, cells = verify()
    payload = json.dumps(cases, sort_keys=True, indent=2, allow_nan=False)
    template = (HERE / "chart.template").read_text()
    require(template.count("DATA_HERE") == 1, "template")
    artifacts = {
        "summary.json": payload + "\n",
        "METRICS.md": "\n".join(tables(cases, cells)) + "\n",
        "results.html": template.replace("DATA_HERE", payload.replace("<", r"\u003c")),
    }
    for name, expected in artifacts.items():
        path = HERE / name
        if args.check:
            require(path.read_text() == expected, name)
        else:
            path.write_text(expected)
    print(
        sum(r["workers"] for r in cases),
        "experiment workers and",
        len(cells),
        "parity workers verified",
    )


if __name__ == "__main__":
    main()
