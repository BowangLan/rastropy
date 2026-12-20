"""Build the README charts and embed the signed-off paired comparisons offline."""

import argparse
import json
import re
from xml.etree import ElementTree

from docs.benchmarks.development363.analysis import LABELS
from docs.benchmarks.development363.stage import FILES, SIZES
from docs.benchmarks.development364.analysis import for_chart, read, results
from docs.benchmarks.development364.storage import HERE
from docs.benchmarks.development364.study import TASKS
from scripts.benchmark_charts import chart

TITLES = {
    "overview": "Fermi · 4,076,144 positions",
    "close": "HDUList.close",
    "job": "Fermi · FITS to FITS",
}


def data(tasks=TASKS):
    return {
        tier: dict(
            sample=LABELS[tier],
            size=SIZES[tier],
            files=len(FILES[tier]),
            clocks=results(read(tier)),
        )
        for tier in tasks
    }


def labels(groups, key):
    if key == "overview":
        full = groups["super"]["clocks"]
        yield "HDUList.close", "Copy fields · eight files", for_chart(full["close"], "close")
        yield "from_geodetic", "Convert the full track", for_chart(full["call"], "geodetic")
        yield "FITS → FITS", "Both scopes · full job", for_chart(full["job"], "both")
        return
    for group in groups.values():
        row = group["clocks"][key]
        m = for_chart(row, "close" if key == "close" else "both")
        if key == "job":
            m.update(previous=row["times"]["geodetic"], baseline=row["times"]["close"])
        yield f"{group['size']:,} positions", group["sample"], m


def build(groups):
    for key, heading in TITLES.items():
        args = {}
        if key == "job":
            args.update(previous_label="Geo", baseline_label="Close", scoped_label="Both")
        records = list(labels(groups, key))
        for mobile in (False, True):
            svg = chart(
                heading,
                records,
                mobile,
                seconds_at_ms=1000,
                show_saved=True,
                microseconds=True,
                **args,
            )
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
