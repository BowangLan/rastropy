"""Fit both Astropy objectives. Run a small example or a complete pair of ZTF grids."""

import argparse
import json
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares

from examples import keller_population as ztf

EPOCHS = Path(__file__).resolve().parents[1] / "docs/benchmarks/keller_sample/epochs.csv"
OBJECTIVES = ("likelihood", "snr")


def peak(model, t, periods, widths, objective, oversample=10):
    """Refit each period, preserving the caller's order and the first peak on ties."""
    fit = model.power(periods, widths, objective=objective, method="fast", oversample=oversample)
    k = int(np.argmax(fit.power))
    if not np.isfinite(fit.power[k]):
        raise ValueError("no valid fitted window")
    mask = model.transit_mask(t, fit.period[k], fit.duration[k], fit.transit_time[k])
    return fit, k, mask


def demonstration():
    # One bright and one dim phase in each of eight cycles. Evaluate
    # the same period eight times to exercise the optional Rust path.
    t = np.arange(64, dtype=float) / 8
    t[np.arange(64) % 8 != 0] += 1 / 64
    y = np.tile([0.75, 0, 0, 0, -1.0, 0, 0, 0], 8)
    return t, y, np.ones(8), np.array([0.125, 0.25, 0.5, 0.75, 0.875])


def solve(model, t, p, widths, oversample, rust):
    context = nullcontext
    if rust:
        from rastropy import accelerate_transit_search

        context = accelerate_transit_search
    for objective in OBJECTIVES:
        with context():
            result = peak(model, t, p, widths, objective, oversample)
        yield objective, ztf.candidate(result)


def compare(name=None, rust=False):
    if name is None:
        t, flux, p, widths = demonstration()
        return dict(solve(BoxLeastSquares(t, flux), t, p, widths, 4, rust))
    t, flux, _ = ztf.read(EPOCHS, name)
    best = {}
    for band in ztf.BANDS:
        model, p, widths, _ = ztf.prepare(t, flux, band)
        for objective, summary in solve(model, t, p, widths, 10, rust):
            if objective not in best or summary["power"] > best[objective]["power"]:
                best[objective] = dict(band=band, **summary)
    return best


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", help="Keller target such as J1637+4917. Can take minutes.")
    parser.add_argument("--rust", action="store_true", help="enable the scope around both calls")
    args = parser.parse_args()
    print(json.dumps(compare(args.source, args.rust), allow_nan=False, indent=2))
