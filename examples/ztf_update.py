"""Refresh a ZTF eclipse prediction on a local grid around an existing discovery peak."""

import argparse
import csv
import lzma
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares

from benchmarks.keller_bls import BANDS, grid
from examples import keller_population as bls
from examples.ztf_eclipses import series

DENSITY = 64
INPUT = ("name", "expid", "hjd", "mag", "magerr", "filtercode")
OUTPUT = (
    "name",
    "fit",
    "band",
    "seed",
    "epochs",
    "origin_hjd",
    "periods",
    "first_index",
    "frequency_index",
    "grid_step",
    "days",
    "center_days",
    "duration_days",
    "depth_mag",
    "power",
    "in_transit",
    "initial",
    "post",
    "maxima",
    "no_fit",
    "exposure_ids",
)


def read_seeds(path, target=None):
    chosen = {}
    with Path(path).open(encoding="ascii", newline="") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames != ["name", "band", "index"]:
            raise ValueError("expected name,band,index")
        for row in reader:
            name, band = row["name"], row["band"]
            if None in row or not name or name in chosen or band not in BANDS:
                raise ValueError("expected unique names and short or long bands")
            if not row["index"] or not row["index"].isdecimal():
                raise ValueError("expected a nonnegative discovery index")
            chosen[name] = (band, int(row["index"]))
    if not chosen or (target is not None and target not in chosen):
        raise ValueError("missing discovery peak")
    return chosen if target is None else {target: chosen[target]}


def read_rows(path, seeds):
    selected = {name: [] for name in seeds}
    opener = lzma.open if Path(path).suffix == ".xz" else open
    with opener(path, "rt", encoding="ascii", newline="") as file:
        reader = csv.DictReader(file)
        names = reader.fieldnames or ()
        if len(set(names)) != len(names) or not set(INPUT) <= set(names):
            raise ValueError(f"expected columns {INPUT}")
        for row in reader:
            if row["name"] in selected:
                if None in row or not all(row[k] for k in INPUT) or not row["expid"].isdecimal():
                    raise ValueError("expected complete detections and a decimal expid")
                selected[row["name"]].append(row)
    if not all(selected.values()):
        raise ValueError("missing observations")
    return selected


def limits(band, span, index):
    if band not in BANDS or not np.isfinite(span) or span <= 0:
        raise ValueError("expected a discovery band and positive finite span")
    lo, hi, *_ = BANDS[band]
    last = int(np.floor(DENSITY * ((hi / lo - 1) / 0.0005 * span)))
    if type(index) is not int or not 0 <= index <= last // DENSITY:
        raise ValueError("discovery index out of bounds")
    radius = 1280 if band == "short" else 12800
    center = DENSITY * index
    return max(0, center - radius), min(last, center + radius), 0.0005 / (hi * span) / DENSITY


def local_grid(band, span, seed):
    """Use the exact discovery grid origin, even when fitting additional observations."""
    start, end, step = limits(band, span, seed)
    lo, hi, *_ = BANDS[band]
    indices = np.arange(start, end + 1, dtype=np.float64)
    freq = 1 / hi + indices * step
    freq[-1] = min(freq[-1], 1 / lo)
    _, widths, _ = grid(band, 0.001)
    return 1 / freq, widths, start, step


def one(name, fit, rows, band, seed, span, *, api=None, plan=False, audit=None):
    t, y, e = series(rows)
    summary = dict(
        name=name,
        fit=fit,
        band=band,
        seed=seed,
        epochs=len(rows),
        origin_hjd=float(rows[0]["hjd"]),
        initial=bls.cuts(y, e)["accepted"],
    )
    if plan:
        first, last, step = limits(band, span, seed)
        return dict(**summary, periods=last - first + 1, first_index=first, grid_step=step)
    periods, widths, first, step = local_grid(band, span, seed)
    model = BoxLeastSquares(t, y)
    state = model, t, y, periods, widths
    if audit is not None:
        audit.before(*state)
    context = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with context:
        output = bls.peak(model, t, periods, widths)
    result, k, mask = output
    c = bls.candidate(output)
    if not np.isfinite(c["power"]):
        raise ValueError(f"{name} has no local maximum")
    if audit is not None:
        audit.after(name, fit, state, output, context if api else None)
    return dict(
        **summary,
        periods=len(periods),
        first_index=first,
        frequency_index=first + k,
        grid_step=step,
        days=c["days"],
        center_days=c["center"],
        duration_days=c["duration"],
        depth_mag=c["depth"],
        power=c["power"],
        in_transit=c["in_transit"],
        post=c["accepted"],
        maxima=int(np.count_nonzero(result.power == c["power"])),
        no_fit=int(np.count_nonzero(np.isneginf(result.power))),
        exposure_ids=" ".join(rows[i]["expid"] for i in np.flatnonzero(mask)),
    )


def run(discovery, update, seeds, output, *, target=None, plan=False, rust=False, audit=None):
    """Fit the discovery-only control and updated series using the identical frequencies."""
    if Path(output).exists():
        raise FileExistsError(output)
    if plan and rust:
        raise ValueError("a planning pass does not run either solver")
    peaks = read_seeds(seeds, target)
    old = read_rows(discovery, peaks)
    new = read_rows(update, peaks)
    api = None
    if rust:
        import rastropy as api
    records = []
    for name, (b, k) in peaks.items():
        initial = old[name]
        span = float(initial[-1]["hjd"]) - float(initial[0]["hjd"])
        for label, rows in (("refined", initial), ("updated", initial + new[name])):
            records.append(one(name, label, rows, b, k, span, api=api, plan=plan, audit=audit))
    with Path(output).open("x", encoding="ascii", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=OUTPUT, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    return records


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("discovery", "update", "seeds", "output"):
        cli.add_argument(key, type=Path)
    cli.add_argument("--target", help="one source name from the seed list")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--rust", action="store_true", help="scope the matching Astropy calls")
    mode.add_argument(
        "--plan", action="store_true", help="count trials and apply input checks only"
    )
    results = run(**vars(cli.parse_args()))
    print(len(results), "fits,", sum(r["periods"] for r in results), "periods")
