"""Pair synthetic eclipses with the same times, systematics and filter coverage."""

import csv
import json
import lzma
from decimal import Decimal, localcontext
from pathlib import Path
from typing import NamedTuple

import numpy as np

from docs.benchmarks.eclipse_selection.sample import HERE, SEED, K, status
from examples.keller_population import cuts

CASES = ("observed", "shuffled", "depth2", "depth4", "depth8", "limit4")
DEPTH = {"depth2": 2, "depth4": 4, "depth8": 8, "limit4": 4}
GROUPS = (("short", 54), ("short", 108), ("long", 54), ("long", 108))
EPOCHS = HERE / "epochs.csv.xz"


class Signal(NamedTuple):
    band: str
    period: float
    center: float
    seconds: int
    scale: float
    origin: float


class LightCurve(NamedTuple):
    time: np.ndarray | None
    flux: np.ndarray | None
    error: np.ndarray | None
    info: dict


def sources(folder=HERE):
    draws = json.loads((Path(folder) / "selection.json").read_bytes())["draws"]
    used = [d for d in draws if d["status"] == "included"]
    names = tuple(d["gaia"]["Source"] for d in used)
    if len(set(names)) != K or [d["index"] for d in used] != list(range(K)):
        raise ValueError("sample")
    return names


def load(path=EPOCHS):
    rows = {}
    with lzma.open(path, "rt", encoding="ascii", newline="") as f:
        for row in csv.DictReader(f):
            rows.setdefault(row["Source"], []).append(row)
    return rows


def rng(*keys):
    return np.random.Generator(np.random.PCG64([SEED, *keys]))


def assign(index, discovery):
    """Balance band and duration independently of the photometry at the selected positions."""
    if not 0 <= index < K or status(discovery) != "included":
        raise ValueError("discovery curve")
    group = rng(0).permutation(K)[index] % len(GROUPS)
    band, seconds = GROUPS[group]
    lo, hi = (0.004, 0.01) if band == "short" else (0.01, 0.1)
    u, v = rng(1, index).random(2)
    period = float(lo + (hi - lo) * u)
    center = float(v * period)
    scale = float(np.median([float(r["magerr"]) for r in discovery]))
    return Signal(band, period, center, seconds, scale, float(discovery[0]["hjd"]))


def coverage(time, exposure, signal):
    """Fraction in eclipse per integration. Includes long integrations and wraparound."""
    p, d = signal.period, signal.seconds / 86400.0
    if not 0 < d < p or not np.all(np.isfinite(exposure) & (exposure > 0)):
        raise ValueError("eclipse geometry")
    # Shift phase zero to ingress. Cover all full cycles, then the observed
    # suffix of this eclipse and any prefix of the one after the phase wrap.
    length = exposure / 86400.0
    start = ((time - signal.center) % p + (d - length) / 2) % p
    cycles, tail = np.divmod(length, p)
    first = np.minimum(tail, np.maximum(0.0, d - start))
    last = np.minimum(d, np.maximum(0.0, tail - (p - start)))
    return np.clip((cycles * d + first + last) / length, 0.0, 1.0)


def magnitude_loss(q, depth):
    """Integrate the flux before converting back to magnitudes.

    Use the analytic endpoints. Decimal arithmetic on the few partial
    exposures avoids a platform-specific vector log in the frozen inputs.
    """
    if not np.isfinite(depth) or depth <= 0 or not ((0 <= q) & (q <= 1)).all():
        raise ValueError("flux loss")
    loss = np.zeros_like(q, dtype=np.float64)
    loss[q == 1] = depth
    with localcontext() as ctx:
        ctx.prec = 50
        drop = 1 - Decimal(10) ** (Decimal("-0.4") * Decimal.from_float(float(depth)))
        for i in np.flatnonzero((q > 0) & (q < 1)):
            ratio = 1 - drop * Decimal.from_float(float(q[i]))
            loss[i] = float(Decimal("-2.5") * ratio.log10())
    return loss


def prepare(rows, index, case, signal, *, later=False):
    """Return times from the same origin in both windows, aligned magnitudes and cuts."""
    if case not in CASES or not 0 <= index < K:
        raise ValueError("scenario")
    minimum = 10 if later else 100
    why = status(rows, minimum=minimum)
    if why != "included":
        if not later:
            raise ValueError("invalid discovery measurements")
        return LightCurve(None, None, None, dict(eligible=False, reason=why, original=len(rows)))

    def numbers(key):
        return np.array([float(r[key]) for r in rows], dtype=np.float64)

    t = numbers("hjd") - signal.origin
    mag, error = numbers("mag"), numbers("magerr")
    band = np.array([r["filtercode"] for r in rows])
    q = np.zeros_like(mag)
    keep = np.ones(len(mag), dtype=bool)
    if case == "shuffled":
        random = rng(2, index, int(later))
        for f in np.unique(band):
            ids = np.flatnonzero(band == f)
            order = random.permutation(ids)
            mag[ids], error[ids] = mag[order], error[order]
    elif case in DEPTH:
        q = coverage(t, numbers("exptime"), signal)
        mag += magnitude_loss(q, DEPTH[case] * signal.scale)
        if case == "limit4":
            keep &= (q == 0) | (mag <= numbers("limitmag"))

    t, mag, error, band = (v[keep] for v in (t, mag, error, band))
    info = dict(
        original=len(rows),
        n=len(t),
        affected=int((q > 0).sum()),
        partial=int(((q > 0) & (q < 1)).sum()),
        lost=int((~keep).sum()),
        flagged=int((numbers("catflags")[keep] != 0).sum()),
        eligible=len(t) >= minimum and bool(np.any(band == "zr")),
    )
    if not info["eligible"]:
        info["reason"] = "too few after limit" if len(t) < minimum else "no r after limit"
        return LightCurve(None, None, None, info)
    ref = np.median(mag[band == "zr"])
    for f in np.unique(band):
        sub = band == f
        mag[sub] += ref - np.median(mag[sub])
    flux = -mag
    if not later:
        info["pre"] = cuts(flux, error)
    return LightCurve(t, flux, error, info)
