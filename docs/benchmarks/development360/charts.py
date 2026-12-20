"""Build the same Astropy vs. Rastropy comparison in SVG and offline HTML."""

import argparse
import json
import re
from xml.etree import ElementTree

from docs.benchmarks.development360.analysis import LABELS, for_chart, read, results
from docs.benchmarks.development360.study import HERE, TASKS
from examples.legacy_pixel_scales import SIZES
from scripts.benchmark_charts import chart

TITLES = {
    "overview": "Sky projections",
    "cube": "HI4PI · radio cube",
    "map": "Herschel · 350 µm",
    "m17": "2MASS · M17 mosaic",
    "bass": "DR9 · BASS detectors",
}
NAMES = {
    "select": "w.celestial",
    "scales": "Pixel scales",
    "area": "Pixel area",
    "units": "Pixel scales with units",
    "sky_scales": "Sky axes → pixel scales",
    "cached": "tile.celestial",
    "mosaic": "Plan the mosaic",
    "catalog": "FITS → sizes → FITS",
}
NOTES = {
    "select": "Rust restores axis names and sizes after WCSLIB selects the sky axes.",
    "scales": "Rust takes column norms. WCSLIB supplies the normalized coefficients.",
    "area": "The sky selection can use Rust. NumPy still computes the determinant.",
    "units": "Astropy attaches units to the values computed in Rust.",
    "sky_scales": "The selection and the scale calculation can both use Rust.",
    "cached": "The first tile already has an FK5 cache. Rust copies its supported components.",
    "mosaic": "Reproject plans the grid for eight tiles without resampling images.",
    "catalog": "Read and filter 146,792 records, measure sizes and write FITS.",
}
DETAILS = {
    "select": ("3 axes → 2 sky axes", "2 axes → 2 sky axes"),
    "scales": ("All 3 axes", "Both sky axes"),
    "area": ("Sky plane · deg²", "Sky plane · deg²"),
    "units": ("Degrees and velocity", "Degrees"),
    "sky_scales": ("Two lengths · degrees", "Two lengths · degrees"),
    "cached": ("One cached FK5 tile",),
    "mosaic": ("8 tiles → 2,201 × 1,800 grid",),
}
SAMPLE = {"cube": "HI4PI", "map": "Herschel", "m17": "2MASS M17", "bass": "DR9 BASS"}


def data():
    groups = {key: [] for key in SAMPLE}
    for task in TASKS:
        for k, m in results(read(task)).items():
            if task in SIZES:
                group = "bass"
                detail = f"{SIZES[task]:,} records"
                name = f"{task.capitalize()} · {detail}"
            else:
                group = "m17" if k in ("mosaic", "cached") else "cube" if task == "sky" else "map"
                detail = DETAILS[k][int(task == "map")]
                name = NAMES[k]
            groups[group].append(
                dict(
                    case=k, task=task, name=name, detail=detail, call=LABELS[k], info=NOTES[k], **m
                )
            )
    return groups


def rows(groups, key):
    if key == "overview":
        lookup = {(r["task"], r["case"]): r for group in groups.values() for r in group}
        for task, case, detail in (
            ("sky", "select", "HI4PI · 3 axes → 2"),
            ("sky", "sky_scales", "HI4PI · sky plane"),
            ("map", "area", "Herschel · sky plane"),
            ("sky", "mosaic", "2MASS · 8 tiles"),
            ("super", "catalog", "BASS · 132,312 records"),
        ):
            yield NAMES[case], detail, for_chart(lookup[task, case])
    else:
        for row in groups[key]:
            name, detail = row["name"], row["detail"]
            if key == "bass":
                name, detail = row["name"].split(" · ")[1], "Read, measure, write"
            yield name, detail, for_chart(row)


def build(groups):
    for key, title in TITLES.items():
        records = list(rows(groups, key))
        for mobile in (False, True):
            svg = chart(
                title,
                records,
                mobile,
                seconds_at_ms=1000,
                microseconds=True,
                show_saved=True,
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
        raise ValueError("missing timing data")
    yield path, html


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, content in build(data()):
        if args.check:
            if path.read_bytes() != content.encode():
                raise ValueError(f"stale comparison {path}")
        else:
            path.write_text(content)
