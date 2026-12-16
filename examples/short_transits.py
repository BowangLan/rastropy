"""Rank short transit windows on irregular ZTF light curves using plain Astropy."""

import argparse
import sys

import numpy as np
from astropy import units as u
from astropy.table import QTable
from astropy.timeseries import BoxLeastSquares


def read_curves(path, count=None):
    with np.load(path, allow_pickle=False) as z:
        return [(int(key), z[key]) for key in z.files[:count]]


def grid():
    return np.geomspace(1.0, 40.0, 512) * u.day, [2, 4, 8, 16, 32] * u.min


def search(curves):
    periods, durations = grid()
    results = []
    for key, (hmjd, mag, magerr) in curves:
        flux = 10.0 ** (-0.4 * (mag - np.median(mag)))
        errors = flux * (0.4 * np.log(10.0)) * magerr
        t = hmjd * u.day
        model = BoxLeastSquares(t, flux, dy=errors)
        result = model.power(
            periods, durations, objective="likelihood", method="fast", oversample=10
        )
        k = int(np.argmax(result.power))
        best = result.period[k], result.duration[k], result.transit_time[k]
        results.append((key, k, result, model.transit_mask(t, *best), model.model(t, *best)))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("curves", help="NPZ with 3 × N arrays of HMJD, magnitude and error")
    parser.add_argument("--count", type=int, default=4, help="number of targets from the file")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("count must be positive")
    data = search(read_curves(args.curves, args.count))
    QTable(
        rows=[
            (key, r.period[k], r.duration[k].to(u.min), r.transit_time[k], r.power[k], mask.sum())
            for key, k, r, mask, _ in data
        ],
        names=["source_id", "period", "duration", "epoch", "power", "in_window"],
    ).write(sys.stdout, format="ascii.ecsv")


if __name__ == "__main__":
    main()
