"""Rebuild the catalog tables and interactive plot from the validated worker records."""

import argparse
import json
from pathlib import Path

from benchmarks.observing import SIZES, summary
from benchmarks.time_objects import require

HERE = Path(__file__).resolve().parent
BUILD = "746f2f0af602b6d0c3723742a72b27fee624b4755fb9c862b3bcbb07fe42b77e"
ROLES = {"C": "Scope", "D": "Direct"}
STAGES = {"total": "File to angular separation", "get_sun": "Solar calculation alone"}


def read(case):
    rows = list(map(json.loads, (HERE / "raw" / f"{case}.jsonl").read_text().splitlines()))
    require(all(r["native"] in (None, BUILD) for r in rows), "binary")
    result = summary(rows, case)
    result.update(identity=rows[0]["identity"], workers=len(rows))
    return result


def span(bounds):
    return f"{bounds[0]:.3f}–{bounds[1]:.3f}"


def tables(cases):
    yield "# Survey timing results\n"
    yield (
        "A and B are independent stock medians. Scope and Direct use the same time "
        "accelerator. Direct additionally changes the solar import and starts observing "
        "reuse at the subsequent transform. All times are milliseconds. Ratios use "
        "stock A and 95% paired percentile intervals.\n"
    )
    for metric, title in STAGES.items():
        yield f"## {title}\n"
        yield (
            "| Rows | Epochs | Method | A | B | Candidate | Ratio and interval "
            "| A/B interval | 100× screen |"
        )
        yield "|---:|---:|---|---:|---:|---:|---:|---:|---|"
        for row in cases:
            if row["case"] == "distinct":
                continue
            stage = row[metric]
            a, b, *times = stage["median_ms"]
            for i, (k, name) in enumerate(ROLES.items()):
                method = stage[k]
                status = (
                    "Pass"
                    if method["clears_threshold"]
                    else ("Below floor" if stage["stable"] else "Unstable control")
                )
                yield (
                    f"| {row['rows']:,} | {row['epochs']} | {name} | {a:,.2f} | {b:,.2f} "
                    f"| {times[i]:,.2f} | {method['ratio']:.2f}× ({span(method['ratio_ci'])}) "
                    f"| {span(stage['control_ci'])} | {status} |"
                )
        yield ""
    d = next(row for row in cases if row["case"] == "distinct")["total"]
    a, b, c = d["median_ms"]
    yield "## Fermi control\n"
    yield (
        f"The 8,192 distinct UTC epochs took {a:.2f} ms and {b:.2f} ms with stock "
        f"and {c:.2f} ms with the scopes. A/C was {d['C']['ratio']:.3f}× "
        f"({span(d['C']['ratio_ci'])}). The stock A/B interval was {span(d['control_ci'])}. "
        "The timer includes scope lifetime around the solar calculation on prepared times.\n"
    )
    yield "## Largest process RSS per arm in MiB\n"
    yield "| Input | Stock A | Stock B | Scope | Direct |"
    yield "|---|---:|---:|---:|---:|"
    for row in cases:
        values = [f"{kib / 1024:.1f}" for kib in row["peak_kib"]]
        yield "| " + " | ".join([row["case"], *values, *(["—"] if len(values) == 3 else [])]) + " |"
    yield ""
    yield (
        "Data include complete workers with imports and result checks. "
        "[Method and scoring](METHOD.md) · [Worker journals](raw/) · "
        "[Interactive view](results.html)"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    cases = [read(case) for case in (*SIZES, "distinct")]
    require(len({tuple(r["identity"][:7]) for r in cases}) == 1, "runtime")
    payload = json.dumps(cases, sort_keys=True, indent=2, allow_nan=False)
    template = (HERE / "chart.template").read_text()
    require(template.count("DATA_HERE") == 1, "template")
    contents = {
        "summary.json": payload + "\n",
        "METRICS.md": "\n".join(tables(cases)) + "\n",
        "results.html": template.replace("DATA_HERE", payload.replace("<", r"\u003c")),
    }
    for name, expected in contents.items():
        path = HERE / name
        if args.check:
            require(path.read_text() == expected, name)
        else:
            path.write_text(expected)
    print(sum(r["workers"] for r in cases), "catalog workers verified")


if __name__ == "__main__":
    main()
