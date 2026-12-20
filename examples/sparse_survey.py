"""A reproducible injection and recovery experiment on short irregular light curves."""

from typing import NamedTuple

import numpy as np
from astropy.stats import bayesian_blocks

from examples.neowise_blocks import prior

LENGTHS = (8, 12, 16, 20, 22)
AMPLITUDES = (2, 3, 4, 6, 10)
SHAPES = ("quiet", "flash", "plateau", "dip")
WIDTHS = (0, 1, 3, 2)
THRESHOLD = 4.0
SEED = 3812026


class Batch(NamedTuple):
    times: np.ndarray
    values: np.ndarray
    errors: np.ndarray
    kind: np.ndarray
    strength: np.ndarray
    start: np.ndarray
    stop: np.ndarray


class Detections(NamedTuple):
    source: np.ndarray
    start: np.ndarray
    stop: np.ndarray
    sign: np.ndarray


def simulate(template, n, size, draw):
    """Balanced signals in independent Gaussian noise, with known zero baseline."""
    if n not in LENGTHS or size < 20 or size % 20 or draw < 0:
        raise ValueError("expected a visit count in LENGTHS and an equal number per cell")
    times, _, sigma, _ = template
    t = times[:n].copy()
    s = sigma[:n] / np.median(sigma[:n])
    if len(t) != n or not (np.diff(t) > 0).all() or not (np.isfinite(s) & (s > 0)).all():
        raise ValueError("need a complete finite observing template with positive errors")
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence([SEED, draw, n])))
    cells = rng.permutation(size) % 20
    kind = cells // 5
    width = np.take(WIDTHS, kind)
    strength = np.where(kind == 0, 0, np.take(AMPLITUDES, cells % 5))
    start = rng.integers(1, n - width, size=size, dtype=np.int64)
    stop = start + width
    j = np.arange(n)
    inside = (start[:, None] <= j) & (j < stop[:, None])
    amplitude = np.where(kind == 3, -strength, strength)
    # Amplitudes are in units of the median visit error for this window.
    y = rng.standard_normal((size, n)) * s + amplitude[:, None] * inside
    return Batch(t, y, s, kind, strength, start, stop)


def fit(t, values, sigma, *, blocks=bayesian_blocks):
    """Use the same caller for Astropy and the optional Rastropy function."""
    p = prior(len(t))
    return [blocks(t, x, sigma, fitness="measures", ncp_prior=p) for x in values]


def detect(times, values, sigma, edges):
    """Detect blocks above or below a known zero level without using injected labels."""
    # Map rightmost endpoint to the exclusive upper bound. All other
    # edges are the initial time or a midpoint between distinct visits.
    size, n = values.shape
    lengths = np.fromiter(map(len, edges), dtype=np.int64, count=size)
    rows = np.repeat(np.arange(size), lengths - 1)
    limits = np.searchsorted(times, np.concatenate(edges))
    ends = np.cumsum(lengths) - 1
    limits[ends] = n
    left = np.delete(limits, ends)
    right = np.delete(limits, ends - lengths + 1)
    weights = 1.0 / (sigma * sigma)
    precision = np.r_[0.0, np.cumsum(weights)]
    weighted = np.empty((size, n + 1))
    weighted[:, 0] = 0.0
    np.cumsum(values * weights, axis=1, out=weighted[:, 1:])
    z = (weighted[rows, right] - weighted[rows, left]) / np.sqrt(precision[right] - precision[left])
    chosen = (np.abs(z) >= THRESHOLD) & (right - left < n)
    return Detections(rows[chosen], left[chosen], right[chosen], np.sign(z[chosen]).astype("i1"))


def evaluate(batch, detection):
    """Require sign and at least half intersection over union in visit indices."""
    row, i, j, sign = detection
    a, b = batch.start[row], batch.stop[row]
    overlap = np.maximum(0, np.minimum(j, b) - np.maximum(i, a))
    union = j - i + b - a - overlap
    right_sign = sign == np.where(batch.kind[row] == 3, -1, 1)
    hit = right_sign & (overlap * 2 >= union) & (batch.kind[row] != 0)
    recovered = np.zeros(len(batch.kind), bool)
    flagged = np.zeros(len(batch.kind), bool)
    recovered[row[hit]] = True
    flagged[row] = True
    return flagged, recovered
