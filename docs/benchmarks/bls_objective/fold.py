"""Compact offline plots. Compute and check every mask before rounding coordinates."""

import base64

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks.bls_objective import analysis, study
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.eclipse_selection import signals

# Observation order never changes. Store just one magnitude, one phase for
# each fit, and one byte of membership flags per observation.
LEVELS = 65535
PLOT = (
    "selected",
    "days",
    "duration",
    "center",
    "depth",
    "in_transit",
    "maxima",
    "steps",
    "direct",
    "closest_steps",
    "rejected",
    "post",
    "hit",
)
LATER = ("confirmed", "phase_inside", "phase_tail", "phase_support", "threshold_attainable")


def phase(model, t, fit):
    p, w, c = fit["days"], fit["duration"], fit["center"]
    dt = (t - c + p * 0.5) % p - p * 0.5
    measured = np.abs(dt) < w * 0.5
    reference = model.transit_mask(t, p, w, c)
    require(digest(measured) == digest(reference) == fit["mask"], "plotted membership")
    require(int(measured.sum()) == fit["in_transit"], "membership count")
    return dt / p, measured


def pack(series, fits):
    """Quantize coordinates only. Preserve even a membership exactly at an edge."""
    require(1 <= len(fits) <= 8, "number of fits")
    t, flux, e = series[:3]
    y = np.median(flux) - flux
    low, high = float(np.min(y)), float(np.max(y))
    require(np.isfinite([low, high]).all() and low < high, "magnitude span")
    scale = (high - low) / LEVELS
    xy = np.empty((len(t), len(fits) + 1), dtype="<u2")
    xy[:, 0] = np.rint((y - low) / scale)
    bits = np.zeros(len(t), dtype=np.uint8)
    model = BoxLeastSquares(t, flux, dy=e)
    for i, fit in enumerate(fits):
        offset, mask = phase(model, t, fit)
        xy[:, i + 1] = np.rint((offset + 0.5) * LEVELS)
        bits[mask] |= 1 << i
    return dict(
        low=low, high=high, points=base64.b64encode(xy.tobytes() + bits.tobytes()).decode("ascii")
    )


def pair(row, series):
    known = "name" in row
    info = (
        ("name", "period", "primary", "table", "pre", "ref")
        if known
        else (
            "source",
            "case",
            "eligible",
            "passes",
            "band",
            "seconds",
            "injected_days",
            "depth_mag",
            "affected",
            "lost",
            "later",
            "eligible_later",
            "affected_later",
            "no_fit",
        )
    )
    result = {k: row[k] for k in ("index", "n", "periods", *info)}
    fits = [row[k] for k in analysis.SCORES]
    if not known and not row["eligible"]:
        require(series.time is None and all(r["days"] is None for r in fits), "missing light curve")
        return dict(result, reason=series.info["reason"], fits=[], curve=None)
    require(len(series.time) == result["n"], "photometry order")
    fields = PLOT if known else (*PLOT, *LATER)
    data = [{k: r[k] for k in fields} for r in fits]
    return dict(result, fits=data, curve=pack(series, fits))


def binaries(stars):
    rows = [pair(row, study.prepare(row["index"], "known")[0]) for row in stars]
    require([r["index"] for r in rows] == list(range(33)), "binary order")
    return rows


def data(stars, gaia):
    """No survey queries at viewing time, no search or thresholding in JavaScript."""
    raw = signals.load()
    groups = {k: [] for k in signals.CASES}
    for row in gaia:
        name = row["source"]
        series, _ = study.prepare(row["index"], row["case"], rows=(name, raw[name]))
        groups[row["case"]].append(pair(row, series))
    groups["known"] = binaries(stars)
    for k, rows in groups.items():
        require(
            [r["index"] for r in rows] == list(range(33 if k == "known" else 64)), "source order"
        )
    return groups
