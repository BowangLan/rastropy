"""Keep eclipses up to half an orbit while fitting, using ordinary Astropy calls.

Use days, relative times, plain float64 arrays and the two ZTF grids in this
repository. The search policy differs from rejecting a star after the fit.
"""

import argparse
import json
from contextlib import nullcontext

import numpy as np
from astropy.timeseries import BoxLeastSquares

from examples import keller_population as ztf
from examples.compare_bls_scores import EPOCHS, OBJECTIVES


def fitted_widths(widths):
    """Positive C round, including half-bin ties, at oversample=10."""
    if (
        widths.dtype != np.float64
        or widths.ndim != 1
        or not widths.size
        or not np.all(np.isfinite(widths))
        or not np.all(widths[1:] >= widths[:-1])
        or widths[0] < np.finfo(float).eps
    ):
        raise ValueError("expected increasing positive durations in days")
    step = widths[0] / 10
    fraction, integral = np.modf(widths / step)
    return (integral + (fraction >= 0.5)) * step


def groups(periods, widths):
    """Yield nonempty runs in frequency order. Every run keeps the shortest duration."""
    if (
        periods.dtype != np.float64
        or periods.ndim != 1
        or not periods.size
        or not np.all(np.isfinite(periods))
        or not np.all(periods[1:] <= periods[:-1])
        or periods[-1] <= 0
    ):
        raise ValueError("expected decreasing positive periods in days")
    fits = fitted_widths(widths)
    if fits[0] > 0.5 * periods[-1]:
        raise ValueError("even the shortest fitted duration exceeds half the shortest period")
    # Equality is allowed. The periods are ordered from long to short.
    ends = periods.size - np.searchsorted(periods[::-1], 2 * fits, side="left")
    start = 0
    for count in range(len(widths), 0, -1):
        stop = int(ends[count - 1])
        if stop > start:
            yield slice(start, stop), widths[:count]
            start = stop


def peak(model, t, periods, widths, objective):
    """Return the first best fit and mask count, without concatenating large outputs."""
    best = None
    for region, allowed in groups(periods, widths):
        r = model.power(periods[region], allowed, method="fast", objective=objective, oversample=10)
        k = int(np.argmax(r.power))
        score = r.power[k]
        if np.isneginf(score):
            # No fit in this whole run. The other fields can be undefined.
            continue
        if not np.isfinite(score):
            raise ArithmeticError("invalid periodogram")
        if best is None or score > best["power"]:
            mask = model.transit_mask(t, r.period[k], r.duration[k], r.transit_time[k])
            best = ztf.candidate((r, k, mask))
            best["index"] += region.start
        del r
    return best


def search(source, objective="likelihood", *, errors=False, rust=False):
    """Use either implementation without injecting the published period."""
    scope = nullcontext()
    if rust:
        from rastropy import accelerate_transit_search

        scope = accelerate_transit_search(workers=1)
    t, y, dy = ztf.read(EPOCHS, source)
    model = BoxLeastSquares(t, y, dy=dy if errors else None)
    best = None
    with scope:
        for band in ztf.BANDS:
            p, w, _ = ztf.grid(band, np.ptp(t))
            row = peak(model, t, p, w, objective)
            if row is not None and (best is None or row["power"] > best["power"]):
                best = dict(band=band, **row)
    if best is None:
        raise ValueError("no fit in either band")
    return best


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", help="Keller target such as J1637+4917. Can take minutes.")
    cli.add_argument("--objective", choices=OBJECTIVES, default="likelihood")
    cli.add_argument("--errors", action="store_true", help="weight by the reported errors")
    cli.add_argument("--rust", action="store_true", help="accelerate supported calls")
    print(json.dumps(search(**vars(cli.parse_args())), indent=2, allow_nan=False))
