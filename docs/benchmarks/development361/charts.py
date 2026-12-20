"""Responsive Astropy/Rastropy bars and a switchable stock-array comparison."""

import argparse
import json
import re
from xml.etree import ElementTree

from docs.benchmarks.development361.analysis import for_chart, read, results, rows
from docs.benchmarks.development361.study import CASES, HERE, SELECTED, SIZES, TASKS
from scripts.benchmark_charts import chart

NAMES = {
    "positions": "SkyCoord from lists",
    "catalog": "Parquet → search → FITS",
    "table": "QTable from angles",
}
TITLES = {
    "overview": "ZTF DR24 · sky positions",
    "positions": "SkyCoord · two lists",
    "catalog": "Parquet to FITS · 2° search",
    "table": "QTable · scalar angles",
}
CALL = {
    "positions": 'SkyCoord(ra, dec, unit="deg", frame="icrs")',
    "catalog": "cone_search(path, destination, rows)",
    "table": 'QTable({"objectid": ids, "radius": measurements})',
}
NOTES = {
    "positions": "Rust collects two Python lists. Astropy constructs the ICRS frame.",
    "catalog": "Includes the SkyCoord call, angular separation, filtering and FITS output.",
    "table": "One scalar Angle per match. This separate call excludes input preparation.",
}
UNITS = dict(positions="positions", catalog="objects", table="matches")


def data(tasks=TASKS):
    groups = {k: [] for k in CASES}
    for task in tasks:
        doc = read(task)
        for key, result in results(doc).items():
            n = rows(task, key)
            groups[key].append(
                dict(
                    **result,
                    key=key,
                    task=task,
                    rows=n,
                    name=NAMES[key],
                    detail=f"{n:,} {UNITS[key]}",
                    call=CALL[key],
                    info=NOTES[key],
                    source=SIZES[task],
                    selected=SELECTED[task],
                    rounds=len(doc["samples"]),
                )
            )
    return groups


def labels(groups, key):
    if key == "overview":
        for case in CASES:
            entry = groups[case][-1]
            yield entry["name"], entry["detail"], for_chart(entry)
        return
    for entry in groups[key]:
        if key == "catalog":
            note = f"{entry['selected']:,} saved to FITS"
        elif key == "positions":
            note = "RA and Dec in degrees"
        else:
            note = "Object ID and radius"
        yield entry["detail"], note, for_chart(entry)


def build(groups):
    for key, title in TITLES.items():
        records = list(labels(groups, key))
        for mobile in (False, True):
            svg = chart(title, records, mobile, seconds_at_ms=1000, show_saved=True)
            root = ElementTree.fromstring(svg)
            if len(root.findall("{*}g")) != len(records):
                raise ValueError("unexpected chart size")
            yield HERE / (key + ("-mobile" if mobile else "") + ".svg"), svg
    payload = json.dumps(groups, indent=2, ensure_ascii=False, allow_nan=False).replace(
        "<", r"\u003c"
    )
    path = HERE / "compare.html"
    html, count = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: m[1] + "\n" + payload + "\n" + m[2],
        path.read_text(),
        flags=re.S,
    )
    if count != 1:
        raise ValueError("missing data element")
    yield path, html


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for file, content in build(data()):
        if args.check:
            if file.read_bytes() != content.encode():
                raise ValueError(f"stale comparison {file}")
        else:
            file.write_text(content)
