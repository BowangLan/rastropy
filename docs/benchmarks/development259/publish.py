"""Rebuild the timing tables and chart from the audited ordered-selection journal."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from benchmarks import index_materialize as ext  # noqa: E402
from benchmarks import index_order as study  # noqa: E402

NAMES = {"catalog": "Catalog", "visits": "Visits"}
LABELS = {
    "file_to_ordered": "Full task",
    "build": "Build index",
    "selection": "Select rows",
    "file_to_selected": "File to selection",
    "order": "Final sort",
    "materialize": "Gather ordered rows",
}
ALL = {
    **LABELS,
    "read": "Read and prepare",
    "lookup": "Look up positions",
    "gather": "Gather selected rows",
}
NATIVE = "37942685ec21749da9dcdb84f9a63cdbfeb4176371cb3f33ebfb906e36dc5641"


def band(row, name):
    low, high = row[name + "_ci"]
    return f"{row[name]:.2f} [{low:.2f}–{high:.2f}]"


def tables(data, followup):
    lines = [
        "# Ordered selections on observed ZTF rows",
        "",
        "Wall times are medians in milliseconds. Ratios are followed by paired 95% intervals.",
        "A and B are separate stock roles. L uses lookup alone. C adds the stable sorter.",
        "Only the full task is primary. [Measurement protocol](METHOD.md)",
        "",
    ]
    for stage, title in ALL.items():
        lines.extend(
            [
                "## " + title,
                "",
                "| Task | Index rows | A ms | B ms | L ms | C ms | A/C | L/C | A/B | Qualified |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|:---:|",
            ]
        )
        for row in data:
            if row["stage"] != stage:
                continue
            times = " | ".join(f"{value:.3f}" for value in row["median_ms"])
            ratios = " | ".join(band(row, key) for key in ["ratio", "incremental", "control"])
            lines.append(
                f"| {NAMES[row['case']]} | {row['rows']:,} | {times} | {ratios} | "
                f"{'yes' if row['qualifies'] else 'no'} |"
            )
        lines.append("")
    lines.extend(
        [
            "## Peak process memory",
            "",
            "Maximum RSS in MiB per timed role, including verification.",
            "",
            "| Task | Index rows | A | B | L | C |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for row in data:
        if row["stage"] == study.PRIMARY:
            peaks = " | ".join(f"{x / 1024:.1f}" for x in row["peak_kib"])
            lines.append(f"| {NAMES[row['case']]} | {row['rows']:,} | {peaks} |")
    lines.extend(
        [
            "",
            "## Separate relabeling experiment",
            "",
            "C and R are fresh paired runs. R adds the indexed slicing scope.",
            "Times are median milliseconds. Peak worker memory is in MiB.",
            "The C/R comparison has no concurrent stock control.",
        ]
    )
    for key, label in (
        ("file_to_ordered", "Full task"),
        ("materialize", "Final gather"),
        ("before_gather", "Before the final gather"),
    ):
        lines.extend(
            [
                "",
                "### " + label,
                "",
                "| Task | Index rows | C ms | R ms | C/R | Peak C | Peak R |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for row in followup:
            if row["stage"] != key:
                continue
            c, r = row["median_ms"]
            a, b = row["peak_kib"]
            lines.append(
                f"| {NAMES[row['case']]} | {row['rows']:,} | {c:.3f} | {r:.3f} | "
                f"{band(row, 'ratio')} | {a / 1024:.1f} | {b / 1024:.1f} |"
            )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    log = list(map(json.loads, (HERE / "raw/order.jsonl").read_text().splitlines()))
    data = study.summarize(log, study.CASES, study.TIERS)
    package = [
        hashlib.sha256((ROOT / "src/rastropy" / name).read_bytes()).hexdigest()
        for name in study.SOURCES
    ]
    for row in log:
        if row["job"][-1] in ("C", "L") and (row["native"] != NATIVE or row["package"] != package):
            raise ValueError("The published run has different package fingerprints")
    refs = ext.controls(log, study.CASES, study.TIERS)
    pairs = list(map(json.loads, (HERE / "raw/relabel.jsonl").read_text().splitlines()))
    followup = ext.summarize(pairs, refs)
    sources = [
        hashlib.sha256((ROOT / "src/rastropy" / f).read_bytes()).hexdigest() for f in ext.EXTRA
    ]
    if sources != pairs[0]["extra"]:
        raise ValueError("The indexed slicing helpers changed")
    html = (HERE / "chart.template").read_text()
    for tag, value in [
        ("DATA", data),
        ("FOLLOWUP", followup),
        ("NAMES", NAMES),
        ("LABELS", LABELS),
    ]:
        html = html.replace("{{" + tag + "}}", json.dumps(value, separators=(",", ":")))
    for name, body in [
        ("METRICS.md", tables(data, followup)),
        ("relabel.json", json.dumps(followup, indent=2) + "\n"),
        ("summary.json", json.dumps(data, indent=2) + "\n"),
        ("results.html", html),
    ]:
        dest = HERE / name
        if args.check:
            if not dest.exists() or dest.read_text() != body:
                raise ValueError(f"Regenerate {name}")
        else:
            dest.write_text(body)
    for stage in LABELS:
        group = [row for row in data if row["stage"] == stage]
        stable = sum(0.95 <= v["control_ci"][0] and v["control_ci"][1] <= 1.05 for v in group)
        print(stage, "stable controls", stable, "qualified", sum(x["qualifies"] for x in group))


if __name__ == "__main__":
    main()
