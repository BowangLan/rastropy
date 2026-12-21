"""Evaluate the whole of a finer ZTF frequency grid, one subset at a time."""

import argparse
import json
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares

from benchmarks.keller_bls import BANDS, grid
from examples import keller_population as original

# A quarter index is a position on the finest grid. Store it as an
# integer even when a subset has very many trials.
SLOTS = {1: (0,), 2: (0, 2), 4: (0, 1, 2, 3)}


def size(band, baseline, slot):
    """Number of finest-grid indices congruent to slot modulo four."""
    if slot not in SLOTS[4] or not np.isfinite(baseline) or baseline <= 0:
        raise ValueError("expected a slot from 0 to 3 and a positive observing span")
    lo, hi, *_ = BANDS[band]
    last = int(np.floor(4 * ((hi / lo - 1) / 0.0005 * baseline)))
    return (last - slot) // 4 + 1


def prepare(t, flux, band, slot):
    """All subsets share the original step, widths and model."""
    if slot == 0:
        return original.prepare(t, flux, band)
    span = float(np.ptp(t))
    count = size(band, span, slot)
    if not count:
        raise ValueError("observing span does not reach this subset")
    lo, hi, *_ = BANDS[band]
    step = 0.0005 / (hi * span)
    frequency = np.arange(count, dtype=np.float64)
    frequency += slot / 4
    frequency *= step
    frequency += 1.0 / hi
    frequency[-1] = min(frequency[-1], 1.0 / lo)
    periods = 1.0 / frequency
    # Widths depend on the band only. Use a short grid to avoid allocating
    # another copy of the full period array.
    _, widths, _ = grid(band, 0.001)
    return BoxLeastSquares(t, flux), periods, widths, step


def winner(solutions, slots):
    """The first maximum in band order, then in increasing frequency order."""
    best = None
    for band in BANDS:
        for slot in slots:
            x = solutions[f"{band}{slot}"]
            if not np.isfinite(x["power"]):
                raise ValueError("no finite maximum")
            pos = 4 * x["index"] + slot
            key = (-x["power"], band == "long", pos)
            if best is None or key < best[0]:
                best = key, dict(band=band, slot=slot, quarter_index=pos, fit=x)
    if best is None:
        raise ValueError("no trials")
    return best[1]


def fit(t, flux, band, slot, api):
    model, periods, widths, _ = prepare(t, flux, band, slot)
    with api.accelerate_transit_search(workers=1) if api else nullcontext():
        return original.candidate(original.peak(model, t, periods, widths))


def search(path, name, *, density=1, plan=False, rust=False):
    if density not in SLOTS:
        raise ValueError("density must be 1, 2 or 4")
    slots = SLOTS[density]
    t, flux, errors = original.read(path, name)
    span = float(np.ptp(t))
    counts = {b: sum(size(b, span, i) for i in slots) for b in BANDS}
    output = dict(name=name, initial=original.cuts(flux, errors), density=density, trials=counts)
    if plan:
        return output
    api = None
    if rust:
        import rastropy as api
    solutions = {f"{b}{i}": fit(t, flux, b, i, api) for b in BANDS for i in slots}
    result = winner(solutions, slots)
    # The index in fit is local to the selected call. The global
    # frequency index is relative to this density and band.
    output["frequency_index"] = result["quarter_index"] // (4 // density)
    output.update(result)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="observations in the Keller example CSV format")
    parser.add_argument("name", help="one source in the file")
    parser.add_argument("--density", type=int, choices=(1, 2, 4), default=1)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="only count trial periods")
    mode.add_argument("--rust", action="store_true", help="enable the Rastropy transit scope")
    print(json.dumps(search(**vars(parser.parse_args())), allow_nan=False, indent=2))
