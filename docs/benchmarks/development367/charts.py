"""Static paired charts and a self-contained catalog explorer."""

import argparse
import json
import re
from xml.etree import ElementTree

from docs.benchmarks.development367.analysis import TITLES, for_chart, read, results
from docs.benchmarks.development367.study import HERE, TASKS, TRIALS
from scripts.benchmark_charts import chart

FIGURES = {
    "overview": "SDSS · 1,440,615 rows",
    "large-fields": "SDSS · 183 columns",
    "catalog": "SDSS · file to Table",
    "table": "SDSS · Table(rows)",
    "retained": "SDSS · file to columns",
    "close": "SDSS · hdus.close()",
}
OPERATIONS = {
    "catalog": ("FITS → Table", "Read, copy and decode text"),
    "table": ("Table(rows)", "Copy and decode text"),
    "retained": ("FITS → retained columns", "Open, retain fields and close"),
    "close": ("hdus.close()", "Detach fields on close"),
}


def group(tier, record):
    case = TRIALS[tier]
    return dict(
        title=TITLES[tier],
        size=case.rows,
        fields=case.fields,
        strings=case.strings,
        stride=case.stride,
        clocks=results(record),
    )


def data():
    return {t: group(t, read(t)) for t in TASKS}


def labels(groups, key):
    if key in ("overview", "large-fields"):
        tier = "super" if key == "overview" else "large"
        for op, (title, detail) in OPERATIONS.items():
            yield (title, detail, for_chart(groups[tier]["clocks"][op]))
    else:
        for g in groups.values():
            row = g["clocks"][key]
            result = for_chart(row)
            if "copy" in row:
                result["previous"] = row["times"]["copies"]
            yield (
                g["title"],
                f"{g['size']:,} rows · {g['fields']} fields",
                result,
            )


def build(groups):
    for key, title in FIGURES.items():
        rows = list(labels(groups, key))
        for mobile in (False, True):
            svg = chart(
                title,
                rows,
                mobile,
                seconds_at_ms=1000,
                show_saved=True,
                previous_label="Copies" if key in ("table", "catalog") else None,
                microseconds=True,
            )
            root = ElementTree.fromstring(svg)
            if len(root.findall("{*}g")) != len(rows):
                raise ValueError("unexpected row count")
            yield HERE / (key + ("-mobile" if mobile else "") + ".svg"), svg
    html = HERE / "compare.html"
    payload = json.dumps(groups, allow_nan=False, indent=2, ensure_ascii=False).replace(
        "<", r"\u003c"
    )
    text, n = re.subn(
        r'(<script id="timings" type="application/json">).*?(</script>)',
        lambda m: m[1] + "\n" + payload + "\n" + m[2],
        html.read_text(),
        flags=re.S,
    )
    if n != 1:
        raise ValueError("missing chart data")
    yield html, text


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, content in build(data()):
        if args.check:
            if path.read_text() != content:
                raise ValueError(f"stale {path}")
        else:
            path.write_text(content)
