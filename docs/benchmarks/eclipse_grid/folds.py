"""Refit 14 nearby trial periods with Astropy, outside all timing intervals."""

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.eclipse_grid.worker import prepare


def fold(case, science):
    model, t, x, periods, widths, df, truth, eclipse = prepare(case)
    require(digest(np.stack([t, x])) == science["input_sha256"], "light curve")
    require(digest(periods) == science["sha256"]["period"], "grid")
    require(widths.tolist() == science["widths"] and df == science["df"], "spacing")
    nearby = np.arange(-6, 8) + science["winner"]
    trial = periods[nearby]
    result = model.power(trial, widths, objective="likelihood", method="fast", oversample=10)
    require(np.array_equal(result.period, trial), "period order")
    require(result.power.max() == science["peak"], "neighborhood maximum")
    tied = np.flatnonzero(result.power == science["peak"])
    require(nearby[tied].tolist() == [p["index"] for p in science["ties"]], "ties")
    peaks = []
    for peak, i in zip(science["ties"], tied, strict=True):
        period, duration, center = result.period[i], result.duration[i], result.transit_time[i]
        selected = model.transit_mask(t, period, duration, center)
        require(digest(selected) == peak["mask"], "window")
        require(peak["days"] == period, "winning period")
        if eclipse is not None:
            require(np.array_equal(eclipse, selected), "injected observations")
        offset = float((1 / period - 1 / truth) / df)
        require(abs(offset) == peak["steps"], "frequency difference")
        peaks.append(
            dict(
                local=int(i),
                index=peak["index"],
                period=float(period),
                center=float(center),
                duration=float(duration),
                offset=offset,
                inside=np.flatnonzero(selected).tolist(),
            )
        )
    return dict(
        peaks=peaks,
        truth=truth,
        observed=eclipse is None,
        time=t.tolist(),
        signal=(-x if eclipse is None else x).tolist(),
        frequency=((1 / trial - 1 / truth) / df).tolist(),
        power=result.power.tolist(),
    )
