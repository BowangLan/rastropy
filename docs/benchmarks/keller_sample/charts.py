"""Build the chart, searchable table and folded ZTF observations from the verified jobs."""

import argparse
import csv
import json
from collections import defaultdict

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.keller_sample import analysis, graphic, report, verify
from docs.benchmarks.keller_sample.archive import HERE
from examples.keller_population import BANDS, read

INPUT = HERE / "epochs.csv"


def bands_and_flags():
    others = defaultdict(list)
    with INPUT.open() as f:
        for row in csv.DictReader(f):
            others[row["name"]].append((row["filtercode"][1], int(row["catflags"])))
    return others


def folded(target, record, info):
    """Align displayed points with the exact input order and verify every plotted mask."""
    time, flux, errors = read(INPUT, target["name"])
    require(len(time) == len(info) == target["n"], "observation count")
    require(sum(flag == 0 for _, flag in info) == target["clear"], "unflagged observations")
    model = BoxLeastSquares(time, flux)
    bands = record["science"]["bands"]
    first = target["peak"]
    fits = []
    for band in BANDS:
        result = bands[band]
        if result["peak"] != first["power"]:
            continue
        periods = np.array([p["days"] for p in result["ties"]])
        widths = np.array(result["widths"])
        power = model.power(periods, widths, objective="likelihood", method="fast", oversample=10)
        for i, tie in enumerate(result["ties"]):
            t0 = float(power.transit_time[i])
            width = float(power.duration[i])
            mask = model.transit_mask(time, periods[i], width, t0)
            require(digest(mask) == tie["mask"], "folded transit mask")
            require(power.power[i] == first["power"], "equal power")
            expected = target["ties"][len(fits)]
            require((band, tie["index"]) == (expected["band"], expected["index"]), "fold order")
            fits.append(dict(center=t0, duration=width, inside=np.flatnonzero(mask).tolist()))
    require(len(fits) == len(target["ties"]), "all equal fits")
    require(
        fits[0]["center"] == first["center"]
        and fits[0]["duration"] == first["duration"]
        and len(fits[0]["inside"]) == first["in_transit"],
        "winning fit",
    )
    # Preserve exact observation times. Only tooltip magnitudes are rounded.
    relative = np.median(flux) - flux
    points = [
        [float(t), round(float(y), 6), round(float(e), 6), b, flag]
        for t, y, e, (b, flag) in zip(time, relative, errors, info, strict=True)
    ]
    return dict(points=points, fits=fits)


def interactive(summary, docs):
    info = bands_and_flags()
    folds = [
        folded(row, doc, info[row["name"]])
        for row, doc in zip(summary["systems"], docs, strict=True)
    ]
    controls = summary["costs"]["cpu"]["sum"]
    data = dict(**summary, folds=folds, decision=graphic.display(controls))
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    template = (HERE / "explorer.html").read_text()
    require(template.count("__RECORDS__") == 1, "record placeholder")
    return template.replace("__RECORDS__", payload.replace("<", "\\u003c"))


def products(docs):
    summary = analysis.results(docs)
    return {
        "REPORT.md": report.render(summary),
        "budget.svg": graphic.graphic(summary),
        "budget-mobile.svg": graphic.graphic(summary, small=True),
        "compare.html": interactive(summary, docs),
    }


def build(*, check=False, full=False, git=False):
    docs = verify.all_records(full=full, git=git)
    for name, body in products(docs).items():
        path = HERE / name
        if check:
            require(path.read_bytes() == body.encode(), f"stale file {name}")
        else:
            path.write_bytes(body.encode())
        print(name, len(body.encode()), "bytes", digest(body.encode()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify without rewriting")
    parser.add_argument("--git", action="store_true", help="also verify the measured source tree")
    parser.add_argument(
        "--grids", dest="full", action="store_true", help="also rebuild and hash all 66 grids"
    )
    build(**vars(parser.parse_args()))
