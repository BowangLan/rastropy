"""Build the README charts and embed all four file sizes offline."""

import argparse
import json
import re
from xml.etree import ElementTree

from docs.benchmarks.development365.analysis import TITLES as METHODS
from docs.benchmarks.development365.analysis import for_chart, read, results
from docs.benchmarks.development365.study import HERE, SIZES, TASKS, truth
from scripts.benchmark_charts import chart

TITLES = {
    "overview": "Gaia DR3 · 6,306,468 stars",
    "motion": "SkyCoord.apply_space_motion",
    "basis": "Unit-spherical conversion",
    "helper": "Lightkurve · correct RA and Dec",
    "job": "Gaia DR3 · FITS to FITS",
}
HINTS = {
    "job": "Read, correct and save",
    "helper": "Inside the file job",
    "motion": "Prepared SkyCoord",
    "basis": "Position and rates",
}


def data(tasks=TASKS):
    return {
        tier: dict(size=SIZES[tier], blocks=len(truth(tier)["lengths"]), clocks=results(read(tier)))
        for tier in tasks
    }


def labels(groups, key):
    if key == "overview":
        for method, name in METHODS.items():
            yield name, HINTS[method], for_chart(groups["super"]["clocks"][method])
        return
    for group in groups.values():
        n = group["blocks"]
        desc = f"{n} block" if n == 1 else f"{n} blocks"
        yield f"{group['size']:,} stars", desc, for_chart(group["clocks"][key])


def build(groups):
    for key, heading in TITLES.items():
        records = list(labels(groups, key))
        for mobile in (False, True):
            svg = chart(
                heading,
                records,
                mobile,
                seconds_at_ms=1000,
                show_saved=True,
                microseconds=True,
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
