"""Search the public double white dwarf observations without loading the period labels."""

import argparse
import csv
import json
import lzma
import math
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares

SAMPLE = Path(__file__).resolve().parents[1] / "docs/benchmarks/double_wd/observations.csv.xz"
RANGES = {
    "short": (0.004, 0.01, 0.003),
    "long": (0.01, 0.1, 0.008),
    "extension": (0.1, 0.2, 0.008),
}
CUTOFF = {2019: 58849, 2023: 60310}
STEP = 0.0005
BATCH = 100_000


def observations(star, through, path=SAMPLE):
    stop = CUTOFF[through]
    with lzma.open(path, "rt", newline="") as f:
        rows = [
            r for r in csv.DictReader(f) if r["name"] == star and 58194 <= float(r["mjd"]) < stop
        ]
    return photometry(rows)


def photometry(rows):
    """Use detections from just this time window to remove differences between filters."""
    t = np.array([float(r["bjd_tdb_minus_2450000"]) for r in rows])
    mag = np.array([float(r["mag"]) for r in rows])
    filters = np.array([r["filtercode"] for r in rows])
    if not (
        len(rows) >= 32
        and len({int(r["expid"]) for r in rows}) == len(rows)
        and np.isfinite([t, mag]).all()
        and np.all(np.diff(t) > 0)
        and "zr" in filters
        and set(filters) <= {"zg", "zr", "zi"}
    ):
        raise ValueError("Need ordered g/r/i measurements, unique exposures and a red reference")
    ref = np.median(mag[filters == "zr"])
    for band in np.unique(filters):
        selected = filters == band
        mag[selected] += ref - np.median(mag[selected])
    return float(t[0]), t - t[0], -mag


def grid(key, span):
    lo, hi, ceiling = RANGES[key]
    count = 1 + math.floor((hi / lo - 1) / STEP * span)
    df = STEP / (hi * span)
    widths = STEP * 10 ** (0.1 * np.arange(1 + math.floor(math.log10(ceiling / STEP) / 0.1)))
    return count, df, widths


def periods(key, df, indices):
    lo, hi, _ = RANGES[key]
    return 1 / np.minimum(1 / hi + indices * df, 1 / lo)


def batches(count, limit=BATCH):
    """Leave at least eight periods in the last call, the minimum for acceleration."""
    if limit < 16 or count < 1:
        raise ValueError("Invalid batch limit or period count")
    start = 0
    while start < count:
        end = min(start + limit, count)
        if 0 < count - end < 8:
            end = count - 8
        yield start, end
        start = end


def power(model, p, widths):
    return model.power(p, widths, objective="snr", method="fast", oversample=10)


def peak(fit, key, start):
    j = int(np.argmax(fit.power))
    if np.isneginf(fit.power[j]):
        return None
    if not np.isfinite(fit.power[j]):
        raise ValueError("Unexpected non-finite score")
    return {
        "band": key,
        "index": start + j,
        "period": float(fit.period[j]),
        "transit_time": float(fit.transit_time[j]),
        "duration": float(fit.duration[j]),
        "power": float(fit.power[j]),
    }


def choose(best, candidate):
    # Strict improvement keeps the first period, even across a batch or range boundary.
    if candidate is not None and (best is None or candidate["power"] > best["power"]):
        return candidate
    return best


def run(star, through, *, extend=False, rust=False):
    if rust:
        import rastropy as rt

    first, t, flux = observations(star, through)
    model = BoxLeastSquares(t, flux)
    best = None
    total = 0
    for key in RANGES:
        if key == "extension" and not extend:
            break
        count, df, widths = grid(key, float(t[-1]))
        total += count
        with rt.accelerate_transit_search(workers=1) if rust else nullcontext():
            for start, end in batches(count):
                p = periods(key, df, np.arange(start, end))
                best = choose(best, peak(power(model, p, widths), key, start))
    if best is None:
        raise ValueError("No trial period produced a fit")
    return dict(
        star=star,
        through=through,
        n=len(t),
        trials=total,
        first_bjd_tdb_minus_2450000=first,
        peak=best,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--star", required=True, help="For example, J0221+1710")
    parser.add_argument("--through", type=int, choices=list(CUTOFF), required=True)
    parser.add_argument("--extend", action="store_true", help="Include 0.1 to 0.2 days")
    parser.add_argument("--rust", action="store_true", help="Enable the Rastropy scope")
    options = parser.parse_args()
    print(json.dumps(run(**vars(options)), allow_nan=False, indent=2))
