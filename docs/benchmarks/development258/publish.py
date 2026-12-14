"""Render the public timing tables and chart from the checked worker journal."""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from benchmarks.index_lookup import SIZES, TIERS, summarize  # noqa: E402

NAMES = {"catalog": "ZTF catalog", "visits": "ZTF visits"}
LABELS = {"file_to_table": "File to table", "selection": "Select rows", "lookup": "Look up IDs"}


def interval(bounds):
    return "–".join(f"{v:.2f}" for v in bounds)


def tables(rows):
    lines = [
        "# All ZTF lookup measurements",
        "",
        "Medians are elapsed milliseconds. A and B are independent stock Astropy runs.",
        "C uses the lookup scope. Brackets show paired bootstrap 95% intervals.",
        "Peak memory is the largest worker RSS across six timed repetitions in MiB.",
        "Only the file-to-table stage is the primary endpoint. See the [method](METHOD.md).",
    ]
    for key, title in LABELS.items():
        lines.extend(
            [
                "",
                "## " + title,
                "",
                "| Case | Rows | A ms | B ms | C ms | A/C | A/B | Peak A / B / C MiB | Qualifies |",
                "|---|---:|---:|---:|---:|---:|---:|---:|:---:|",
            ]
        )
        for r in rows:
            if r["stage"] != key:
                continue
            a, b, c = r["median_ms"]
            peak = " / ".join(f"{v / 1024:.1f}" for v in r["peak_kib"])
            lines.append(
                f"| {NAMES[r['case']]} | {r['rows']:,} | {a:.3f} | {b:.3f} | {c:.3f} | "
                f"{r['ratio']:.2f}× [{interval(r['ratio_ci'])}] | "
                f"{r['control']:.2f} [{interval(r['control_ci'])}] | {peak} | "
                f"{'yes' if r['qualifies'] else 'no'} |"
            )
    lines.extend(
        [
            "",
            "## Separate NumPy algorithm",
            "",
            "The vectorized search runs after the selection on the same resident index.",
            "Each column gives milliseconds for the explicit NumPy computation in that",
            "worker group. The final column repeats the public lookup time for comparison.",
            "These secondary measurements do not count towards the goal.",
            "",
            "| Task | Rows | NumPy in A | NumPy in B | NumPy in C | Scoped `loc_indices` |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for r in rows:
        if r["stage"] == "numpy_lookup":
            a, b, c = r["median_ms"]
            t = next(
                x["median_ms"][2]
                for x in rows
                if x["case"] == r["case"] and x["tier"] == r["tier"] and x["stage"] == "lookup"
            )
            lines.append(
                f"| {NAMES[r['case']]} | {r['rows']:,} | {a:.3f} | {b:.3f} | {c:.3f} | {t:.3f} |"
            )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    raw = (HERE / "raw/lookup.jsonl").read_text().splitlines()
    records = list(map(json.loads, raw))
    data = summarize(records, list(SIZES), TIERS[1:])
    html = (HERE / "chart.template").read_text()
    for tag, value in (("DATA", data), ("NAMES", NAMES), ("LABELS", LABELS)):
        html = html.replace("{{" + tag + "}}", json.dumps(value, separators=(",", ":")))
    for name, body in [
        ("METRICS.md", tables(data)),
        ("summary.json", json.dumps(data, indent=2) + "\n"),
        ("results.html", html),
    ]:
        path = HERE / name
        if args.check:
            if not path.is_file() or path.read_text() != body:
                raise ValueError(f"Regenerate {name}")
        else:
            path.write_text(body)
    for key in LABELS:
        subset = [v for v in data if v["stage"] == key]
        stable = sum(v["control_ci"][0] >= 0.95 and v["control_ci"][1] <= 1.05 for v in subset)
        print(
            key, "cells", len(subset), "stable", stable, "pass", sum(v["qualifies"] for v in subset)
        )


if __name__ == "__main__":
    main()
