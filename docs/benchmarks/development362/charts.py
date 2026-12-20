"""Static and offline comparisons on two row-matched DR9 sweep files."""

import argparse
import json
import re
from xml.etree import ElementTree

from docs.benchmarks.development362.analysis import for_chart, read, results
from docs.benchmarks.development362.study import (
    CLOCKS,
    FIELDS,
    HERE,
    KEEP,
    LAYOUTS,
    SIZES,
    TASKS,
)
from scripts.benchmark_charts import chart

OPERATION = dict(stack="hstack", job="FITS job")
TITLES = {
    "overview": "Legacy Surveys · DR9",
    **{
        f"{layout}-{clock}": f"{OPERATION[clock]} · {FIELDS[layout]} columns"
        for clock in CLOCKS
        for layout in LAYOUTS
    },
}
CALL = 'hstack(tables, join_type="exact", table_names=["photo", "z"])'


def data(tasks=TASKS):
    groups = {k: [] for k in TITLES if k != "overview"}
    for tier in tasks:
        doc = read(tier)
        scores, projection = results(doc)
        for key, score in scores.items():
            layout, clock = key.split("-")
            project = layout == "projected"
            count = FIELDS[layout]
            if clock == "stack":
                call = CALL
                info = (
                    "Rust copies the fields into independent columns. "
                    "Astropy handles names, units and table metadata."
                )
            else:
                call = f"catalog(photo_path, redshift_path, destination, project={project})"
                choice = "Select 19 columns" if project else "Keep all 129 columns"
                info = (
                    f"Read two tables and check three ID columns. {choice}, "
                    "call hstack, filter rows and write 16 columns."
                )
            groups[key].append(
                dict(
                    **score,
                    task=tier,
                    layout=layout,
                    clock=clock,
                    name=f"{OPERATION[clock]} · {count} columns",
                    detail=f"{SIZES[tier]:,} objects",
                    call=call,
                    info=info,
                    selected=KEEP[tier],
                    rounds=len(doc["samples"]),
                    projection=projection if clock == "job" else None,
                )
            )
    return groups


def labels(groups, key):
    if key == "overview":
        for items in groups.values():
            entry = items[-1]
            yield entry["name"], entry["detail"], for_chart(entry)
        return
    for entry in groups[key]:
        note = (
            f"{entry['selected']:,} saved to FITS"
            if entry["clock"] == "job"
            else "Photometry + redshifts"
        )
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
        raise ValueError("missing measurements")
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
