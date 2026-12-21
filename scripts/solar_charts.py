"""Build the solar comparison from the checked SunPy and SDO/AIA observations."""

import argparse
import json
import re

from docs.benchmarks.development330.analysis import SIZES, summary
from docs.benchmarks.development330.run import HERE, STAGES, TIERS, sha
from scripts.benchmark_charts import GUIDES, chart

CALLS = {
    "rotate": ("points.transform(matrix)", "Change the axis order and signs using SunPy’s matrix."),
    "norm": (
        "rotated.norm()",
        "Astropy reads packed xyz directly. Both runs use ERFA to compute distance.",
    ),
    "polar": ("S.from_cartesian(rotated)", "Recover longitude, latitude and distance."),
    "xyz": ("sky.to_cartesian()", "Reconstruct the three Cartesian components."),
}
ROUTES = {
    "rotate": "CartesianRepresentation.transform",
    "norm": "CartesianRepresentation.norm",
    "polar": "SphericalRepresentation.from_cartesian",
    "xyz": "SphericalRepresentation.to_cartesian",
}
SEQUENCE = "Four calls in one scope"
GALLERY = "SunPy reprojection"


def measure():
    path = HERE / "measurements.json"
    if sha(path) != json.loads((HERE / "pins.json").read_bytes())["sha256"]:
        raise ValueError("Changed solar observations")
    raw = json.loads(path.read_bytes())
    routes = {}
    for tier in TIERS:
        calls = raw["rounds"][0]["entries"]["current"]["series"][tier]["calls"]
        seen = {k: backend for k, backend, _, count in calls if count == 1}
        for stage, method in ROUTES.items():
            routes[f"{tier}_{stage}"] = seen["coordinates." + method]
    records = {}
    for row in summary(raw):
        ratio, low, high = row["ratios"][1]
        verdict = row["decisions"][0]
        records[row["case"]] = dict(
            stock=row["wall"][0],
            previous=row["wall"][2],
            scoped=row["wall"][3],
            ratio=ratio if row["stable"] else None,
            stable=row["stable"],
            low=low,
            high=high,
            scope="accelerate_geometry",
            backend=routes.get(row["case"], "mixed"),
            note={
                "Unstable control": "Noisy repeat",
                "Inconclusive": "No clear gain",
                "Slower": "Slower",
            }.get(verdict, ""),
            repeat=row["ratios"][0],
        )
    return records


def rows(records, tier):
    if tier == "gallery":
        yield GALLERY, "FITS to two plots", records[tier]
        return
    label = SIZES[TIERS.index(tier)] + " positions"
    yield SEQUENCE, label, records[tier]
    for stage in STAGES:
        m = records[f"{tier}_{stage}"]
        backend = {"astropy": "Astropy", "rust": "Rust"}[m["backend"]]
        yield CALLS[stage][0], f"{label} · {backend}", m


def chart_rows(records):
    yield from rows(records, "gallery")
    yield from rows(records, "super")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    measurements = measure()
    for name, title, entries in (
        ("sunpy", "Solar imaging · one CPU", list(chart_rows(measurements))),
        ("grids", "Four calls · one CPU", [next(rows(measurements, tier)) for tier in TIERS]),
    ):
        for mobile in (False, True):
            path = HERE / (name + ("-mobile" if mobile else "") + ".svg")
            raw = chart(title, entries, mobile, seconds_at_ms=1000, show_saved=True)
            if not check:
                path.write_text(raw)
            elif path.read_bytes() != raw.encode():
                raise SystemExit(f"Refresh {path.name}")
        if check:
            page = GUIDES / "solar.md" if name == "sunpy" else HERE / "README.md"
            text = page.read_text()
            alt = re.search(rf'src="[^"]*{name}\.svg" alt="([^"]+)"', text)
            ratios = [f"{m['ratio']:.2f}×" for _, _, m in entries if m["stable"]]
            if not alt or re.findall(r"[\d.]+×", alt[1]) != ratios:
                raise SystemExit(f"Refresh {name} description in {page}")
            if f"{name}-mobile.svg" not in text:
                raise SystemExit(f"Missing mobile chart for {name}")


if __name__ == "__main__":
    main()
