"""Recreate the indexed-gather charts and the offline comparison."""

import argparse
import json
import re

from docs.benchmarks.development336 import report as study
from scripts.benchmark_charts import chart

HERE = study.HERE


def panels(jobs):
    for size, n in study.SIZES.items():
        lookup, gather, selection, whole = study.rows(jobs, size)
        yield dict(
            size=size,
            name=f"{n:,} rows",
            targets=jobs[0][size]["info"]["requests"],
            bands=5 if size == "super" else 1,
            lookup=lookup,
            rows=[gather, selection, whole],
        )


def graphics(panel, mobile):
    details = (
        "Prepared list of positions",
        "Search and gather rows",
        "Read, index, select and write",
    )
    rows = [(m["label"], detail, m) for m, detail in zip(panel["rows"], details, strict=True)]
    return chart(
        "SDSS · " + panel["name"],
        rows,
        mobile,
        seconds_at_ms=1000,
        previous_label="Lookup",
        show_saved=True,
    )


def interactive(groups):
    data = json.dumps(groups, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    return (HERE / "selection.html").read_text().replace("RECORDS", data)


def write(path, data, check):
    if check:
        if path.read_bytes() != data.encode():
            raise SystemExit(f"Stale {path}")
    else:
        path.write_text(data)


def main(check):
    groups = list(panels(study.load()))
    for panel in groups:
        size = panel["size"]
        for mobile in (True, False):
            suffix = "-mobile" if mobile else ""
            write(HERE / f"{size}{suffix}.svg", graphics(panel, mobile), check)
        if check:
            page = (HERE / "README.md").read_text()
            alt = re.search(rf'src="{size}\.svg" alt="([^"]+)"', page)
            expected = [f"{v['ratio']:.2f}×" for v in panel["rows"] if v["stable"]]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != expected:
                raise SystemExit(f"Incorrect {size} alt text")
    write(HERE / "compare.html", interactive(groups), check)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    main(parser.parse_args().check)
