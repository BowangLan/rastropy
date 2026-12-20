"""Search both Keller et al. bands without using a target period or ephemeris."""

import csv
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares

from benchmarks.keller_bls import grid

BANDS = ("short", "long")


def read(path, name):
    """The frozen fields are current IRSA measurements in the DR3 observation windows."""
    with Path(path).open() as source:
        rows = [r for r in csv.DictReader(source) if r["name"] == name]
    if not rows or len(set(r["expid"] for r in rows)) != len(rows):
        raise ValueError("missing target or duplicate exposure")

    def numbers(key):
        return np.array([float(r[key]) for r in rows])

    t, mag, error = (numbers(k) for k in ("hjd", "mag", "magerr"))
    bands = np.array([r["filtercode"] for r in rows])
    if not (
        np.isfinite([t, mag, error]).all()
        and np.all(np.diff(t) > 0)
        and np.all(error > 0)
        and np.any(bands == "zr")
        and set(bands) <= {"zg", "zr", "zi"}
    ):
        raise ValueError("check epochs, brightnesses, errors and filters")
    reference = np.median(mag[bands == "zr"])
    for band in np.unique(bands):
        where = bands == band
        mag[where] += reference - np.median(mag[where])
    return (t - t[0], -mag, error)


def cuts(flux, errors):
    """Record initial cuts for every target, including those still searched after failing."""
    mag = -flux
    std = float(np.std(mag))
    center = float(np.median(mag))
    if not std > 0:
        raise ValueError("constant magnitudes")
    ratio = float(np.var(mag) / np.mean(errors**2))
    skew = float((np.mean(mag) - center) / std)
    faint = int(np.count_nonzero(mag > center + 2 * std))
    return dict(
        epochs=len(mag),
        variance_ratio=ratio,
        skew=skew,
        faint=faint,
        accepted=len(mag) >= 100 and ratio >= 1.5 and skew > 0 and faint >= 5,
    )


def prepare(t, flux, band):
    periods, widths, df = grid(band, np.ptp(t))
    return BoxLeastSquares(t, flux), periods, widths, df


def peak(model, t, periods, widths):
    """Same public Astropy call, first maximum and winning mask in both implementations."""
    r = model.power(periods, widths, objective="likelihood", method="fast", oversample=10)
    k = int(np.argmax(r.power))
    mask = model.transit_mask(t, r.period[k], r.duration[k], r.transit_time[k])
    return r, k, mask


def candidate(output):
    r, k, mask = output
    duration = float(r.duration[k])
    period = float(r.period[k])
    inside = int(mask.sum())
    return dict(
        index=k,
        power=float(r.power[k]),
        days=period,
        duration=duration,
        center=float(r.transit_time[k]),
        depth=float(r.depth[k]),
        in_transit=inside,
        accepted=duration <= 0.5 * period
        and min(abs(period - p) for p in (0.02, 0.1)) > 0.0005
        and inside >= 5,
    )


def search(path, name, *, rust=False):
    """Run both full period grids on one CPU. Read no labels and apply no period refinement."""
    if rust:
        from rastropy import accelerate_transit_search

    t, flux, errors = read(path, name)
    initial = cuts(flux, errors)
    best = {}
    for band in BANDS:
        model, periods, widths, _ = prepare(t, flux, band)
        with accelerate_transit_search(workers=1) if rust else nullcontext():
            best[band] = candidate(peak(model, t, periods, widths))
        del periods
    return initial, best, max(BANDS, key=lambda b: best[b]["power"])


if __name__ == "__main__":
    import argparse
    import json

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("epochs", type=Path)
    p.add_argument("name")
    p.add_argument("--rust", action="store_true")
    args = p.parse_args()
    pre, hits, selected = search(args.epochs, args.name, rust=args.rust)
    print(
        json.dumps(dict(input_cuts=pre, peaks=hits, strongest=selected), indent=2, allow_nan=False)
    )
