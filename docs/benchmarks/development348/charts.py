"""Recreate the direct Table.loc charts and the offline comparison."""

import argparse
import json
import re

from docs.benchmarks.development348 import order_report
from docs.benchmarks.development348 import report as study
from scripts.benchmark_charts import chart

HERE = study.HERE


def panels(jobs):
    controls = order_report.load()
    for size, n in study.SIZES.items():
        if size.endswith("_id"):
            continue
        rows = []
        for case, key in ((size, "names"), (size + "_id", "ids")):
            selection, job = study.rows(jobs, case, tasks=("selection", "fits job"))
            selection.update(label=f"table.loc[{key}]", detail="On an existing index", key=key)
            job.update(
                label="FITS to FITS",
                detail=("Names" if key == "names" else "Row IDs") + " · read through write",
                key=key,
            )
            rows.extend([selection, job])
        yield dict(
            size=size,
            name=f"{n:,} rows",
            targets=jobs[0][size]["info"]["requests"],
            bands=5 if size == "super" else 1,
            rows=rows,
            controls=list(order_report.rows(controls, size)),
        )


def graphics(panel, mobile):
    rows = [(m["label"], m["detail"], m) for m in panel["rows"]]
    return chart(
        "SDSS · " + panel["name"],
        rows,
        mobile,
        seconds_at_ms=1000,
        previous_label="List",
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
    native = dict(size="native", name="Native row IDs", rows=[])
    for panel in groups:
        first = panel["controls"][0]
        native["rows"].append(dict(first, label=panel["name"], detail="table.loc[ids]"))
    for panel in [*groups, native]:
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
