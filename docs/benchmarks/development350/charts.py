"""Build the name index charts and offline catalog comparison from all paired rounds."""

import argparse
import json
import re

from docs.benchmarks.development350 import report
from scripts.benchmark_charts import chart

HERE = report.HERE
CASES = {
    "index": ("Table.add_index", "index"),
    "selection": ("Table.loc", "selection"),
    "job": ("FITS to FITS", "fits job"),
}
NAMES = {
    "medium": "10,000 rows · g band",
    "large": "105,783 rows · g band",
    "super": "528,915 rows · five bands",
    "redshift": "105,783 rows · g band",
}


def panels(jobs):
    result = {}
    for key, (title, task) in CASES.items():
        rows = []
        for size in NAMES:
            m = report.rows(jobs, size, tasks=[task])[0]
            caption = "Redshift order" if size == "redshift" else "Catalog order"
            if key == "index":
                caption += " · Astropy sort" if size == "redshift" else " · Rust sort"
            rows.append(dict(m, size=size, name=NAMES[size], caption=caption))
        result[key] = dict(title=title, rows=rows)
    return result


def overview(groups):
    rows = []
    for key, name, caption, scope, work in (
        (
            "index",
            'table.add_index("name")',
            "Build the name index",
            "accelerate_column_sort()",
            "Rust orders the names. Astropy builds the index.",
        ),
        (
            "selection",
            "table.loc[names]",
            "Select every quasar",
            "2 selection scopes",
            "Rust searches names and gathers matching rows.",
        ),
        (
            "job",
            "Read → index → select → write",
            "Complete FITS job",
            "All 4 scopes",
            "Includes both calls and FITS input and output.",
        ),
    ):
        source = next(m for m in groups[key]["rows"] if m["size"] == "large")
        rows.append(
            dict(source, name=name, caption=caption, scope="", scope_label=scope, work=work)
        )
    return dict(title="Overview", rows=rows)


def graphics(key, panel, mobile):
    title = "SDSS · 105,783 quasars" if key == "large" else "SDSS · " + panel["title"]
    return chart(
        title,
        [(r["name"], r["caption"], r) for r in panel["rows"]],
        mobile,
        previous_label="Prior" if key == "job" else None,
        show_saved=True,
        seconds_at_ms=1000,
    )


def interactive(groups):
    data = json.dumps(groups, allow_nan=False, ensure_ascii=False).replace("<", r"\u003c")
    return (HERE / "index.html").read_text().replace("RECORDS", data)


def main(check):
    def emit(name, data):
        path = HERE / name
        if check:
            if path.read_bytes() != data.encode():
                raise SystemExit(f"Stale {path}")
        else:
            path.write_text(data)

    stages = panels(report.load())
    groups = {"large": overview(stages), **stages}
    emit("compare.html", interactive(groups))
    for key, panel in groups.items():
        for suffix in ("", "-mobile"):
            emit(key + suffix + ".svg", graphics(key, panel, bool(suffix)))
        if check:
            alt = re.search(rf'src="{key}\.svg" alt="([^"]+)"', (HERE / "README.md").read_text())
            expected = [f"{v['ratio']:.2f}×" for v in panel["rows"] if v["stable"]]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != expected:
                raise SystemExit(f"Wrong alternative text for {key}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    main(parser.parse_args().check)
