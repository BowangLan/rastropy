"""Retrospective checks of both winning periods with both weight choices.

For each of the 33 stars and each score, hold the period *only* fixed.
Re-optimize the box at the other winner with the same error model as
the current solution. Never compare raw scores across error models.
"""

import math

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.weighted_bls import analysis as a
from docs.benchmarks.weighted_bls import audit, study


def counts(series, box):
    """Recover the scoring bin membership. The geometric mask may differ."""
    t, x, errors = series[:3]
    mask = BoxLeastSquares(t, x).transit_mask(t, box["days"], box["duration"], box["center"])
    require(digest(mask) == box["mask"], "geometric mask")
    mask[box["mask_only_indices"]] = False
    mask[box["bins_only_indices"]] = True
    require(digest(mask) == box["bin_digest"], "phase bins")
    n = int(mask.sum())
    require(0 < n < len(t) and n == box["binned"], "two groups")
    require(box["duplicated"] == 0, "distinct observations")
    inv = 1.0 / errors**2
    return dict(
        n=n,
        share=n / len(t),
        weight_share=math.fsum(inv[mask]) / math.fsum(inv),
        error_in=float(np.median(errors[mask])),
        error_out=float(np.median(errors[~mask])),
    )


def refit(series, fit, weighted, objective):
    """Reproduce the scalar box and verify every output against local Astropy."""
    t, x, errors = series[:3]
    error = errors if weighted else None
    widths = study.grid(fit["selected"], 0.0005)[1]
    trial = fit["days"]
    model = BoxLeastSquares(t, x, dy=error)
    result = model.power([trial], widths, method="fast", objective=objective, oversample=10)
    box = audit.replay(t, x, error, trial, widths, objective)
    require(box is not None and box["power"] > 0, "valid competing fit")
    names = dict(transit_time="center", period="days")
    for k in result.keys() - {"objective"}:
        require(float(result[k][0]).hex() == box[names.get(k, k)].hex(), f"refit {k}")
    return box


def rows(stars):
    out = []
    for r in stars:
        series, info = study.prepare(r["index"], False)
        require(info["name"] == r["name"], "paired source")
        for score in a.SCORES:
            keys = a.pair(score)
            for weighted, key in enumerate(keys):
                winner, other = r[key], r[keys[1 - weighted]]
                current = r["windows"][key][winner["selected"]]
                stats = counts(series, current)
                second = refit(series, other, bool(weighted), score)
                require(second["power"] <= current["power"], "winner by power")
                if other["days"] == winner["days"]:
                    require(second == current, "same winning period")
                out.append(
                    dict(
                        index=r["index"],
                        name=r["name"],
                        primary=r["primary"],
                        objective=score,
                        weighted=bool(weighted),
                        days=winner["days"],
                        direct=winner["direct"],
                        steps=winner["steps"],
                        **stats,
                        width=current["duration"],
                        power=current["power"],
                        bin_digest=current["bin_digest"],
                        other_days=other["days"],
                        other_direct=other["direct"],
                        refit_width=second["duration"],
                        refit_power=second["power"],
                        refit_bin_digest=second["bin_digest"],
                        relative_power=second["power"] / current["power"],
                    )
                )
    require(len(out) == 132, "four entries per star")
    return out
