"""Build mobile, desktop and interactive geodetic comparisons from paired records."""

import argparse
import json
import re
from xml.etree import ElementTree

from docs.benchmarks.development363.analysis import LABELS, for_chart, read, results, title
from docs.benchmarks.development363.study import HERE, SIZES, TASKS
from scripts.benchmark_charts import chart

TITLES = {
    "overview": "Earth-fixed positions",
    "sites": "113 observatories",
    "call": "Fermi · from_geodetic",
    "job": "Fermi · FITS job",
}
SCALAR = "[EarthLocation.from_geodetic(*p) for p in points]"
VECTOR = "EarthLocation.from_geodetic(lon, lat, height)"
FERMI = 'EarthLocation.from_geodetic(lon, lat, height, ellipsoid="WGS84")'
STATION = dict(
    job=(
        "positions(source, destination)",
        "Read the JSON registry and write ECSV with site names.",
    ),
    registry=("SiteRegistry.from_json(records)", "Build the registry with 407 names and 324 keys."),
    call=(SCALAR, "Convert all 113 points individually using prepared quantities."),
    vector=(VECTOR, "Convert 113 positions in a single call with three prepared quantities."),
)
TRACK = dict(
    call=(FERMI, "Convert the entire track to Earth-fixed x, y and z in metres."),
    job=("track(paths, destination)", "Read the spacecraft records, convert and write FITS."),
)
IMPORTS = dict(
    registry="from astropy.coordinates.sites import SiteRegistry",
    call="from astropy.coordinates import EarthLocation",
    vector="from astropy.coordinates import EarthLocation",
)


def data(tasks=TASKS):
    groups = {}
    for tier in tasks:
        doc = read(tier)
        scores, batch = results(doc)
        sites = tier == "sites"
        group = groups[tier] = {}
        for clock, score in scores.items():
            call, info = (STATION if sites else TRACK)[clock]
            job_import = (
                "from examples.observatory_sites import positions"
                if sites
                else "from examples.fermi_earth import track"
            )
            group[clock] = dict(
                **score,
                task=tier,
                clock=clock,
                name=title(tier, clock),
                sample=LABELS[tier],
                detail=f"{SIZES[tier]:,} positions",
                call=call,
                info=info,
                imports=IMPORTS.get(clock, job_import),
                rounds=len(doc["samples"]),
                batch=batch if clock == "vector" else None,
            )
    return groups


def labels(groups, key):
    if key == "overview":
        for tier, clock, label, detail in [
            ("sites", "call", "113 scalar calls", "Observatory positions"),
            ("sites", "job", "JSON → ECSV", "113 sites with names"),
            ("super", "call", "One vector call", "4,076,144 LAT positions"),
            ("super", "job", "FITS → FITS", "Eight weeks of LAT data"),
        ]:
            yield label, detail, for_chart(groups[tier][clock])
    elif key == "sites":
        for clock, caption in [
            ("call", "Prepared coordinates"),
            ("registry", "Build the registry"),
            ("job", "Export all named sites"),
            ("vector", "Positions only"),
        ]:
            row = groups[key][clock]
            yield row["name"], caption, for_chart(row)
    else:
        for tier in TASKS[1:]:
            row = groups[tier][key]
            yield row["detail"], row["sample"], for_chart(row)


def build(groups):
    for key, heading in TITLES.items():
        records = list(labels(groups, key))
        for mobile in (False, True):
            svg = chart(
                heading, records, mobile, seconds_at_ms=1000, show_saved=True, microseconds=True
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
