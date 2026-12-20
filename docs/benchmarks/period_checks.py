"""Untimed checks of recorded BLS maxima and reconstruction of measured input grids."""

import math

import numpy as np
from astropy.timeseries import BoxLeastSquares

from benchmarks.keller_bls import BANDS, grid
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_grid.worker import snapshot
from examples.keller_population import candidate


def check_window(band, t, x, record, full=False):
    """Refit every tied maximum on the original data without searching around a label."""
    span = float(np.ptp(t))
    lo, hi, *_ = BANDS[band]
    step = 0.0005 / (hi * span)
    model = BoxLeastSquares(t, x)
    ties = record["ties"]
    require(record["input_sha256"] == digest(np.stack([t, x])), "photometry")
    require(record["df"] == step and record["baseline_days"] == span, "sampling")
    if full:
        periods, widths, _ = grid(band, span)
        require(record["sha256"]["period"] == digest(periods), "trial grid")
        state = snapshot(model, t, x, periods, widths)[0]
        require(record["state"] == digest(canonical(state)), "input state")
        trial = periods[[k["index"] for k in ties]]
    else:
        _, widths, _ = grid(band, 0.0005)
        trial = np.array([1.0 / min(1.0 / lo, 1.0 / hi + v["index"] * step) for v in ties])
    require(record["widths"] == widths.tolist(), "durations")
    require(trial.tolist() == [v["days"] for v in ties], "periods")
    power = model.power(trial, widths, objective="likelihood", method="fast", oversample=10)
    require(np.all(power.power == record["peak"]), "peak power")
    require(math.isfinite(record["peak"]) and record["peak"] > 0, "score")
    for i, v in enumerate(ties):
        mask = model.transit_mask(t, trial[i], power.duration[i], power.transit_time[i])
        require(digest(mask) == v["mask"], "mask")
        if i == 0:
            expected = candidate((power, i, mask)) | {"index": v["index"]}
            require(canonical(expected) == canonical(record["candidate"]), "candidate")
            require(record["inside"] == int(mask.sum()), "count")
            require(v["mask"] == record["sha256"]["mask"], "first mask")
