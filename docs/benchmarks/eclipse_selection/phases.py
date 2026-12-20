"""Test a fixed prediction on new measurements without refitting the ephemeris."""

import math
from collections import defaultdict

import numpy as np

from docs.benchmarks.eclipse_selection.sample import K


def centered_ranks(y):
    """Twice the average (one-based) tied rank minus n+1, increasing for fainter values."""
    y = np.asarray(y)
    if y.ndim != 1 or len(y) < 10 or not np.isfinite(y).all():
        raise ValueError("at least ten finite magnitudes")
    _, index, counts = np.unique(y, return_inverse=True, return_counts=True)
    return (2 * np.cumsum(counts) - counts - y.size)[index]


def lengths(offset, period, half):
    """Lift exact binary64 offsets and thresholds to a common power-of-two denominator."""
    ratios = [float(x).as_integer_ratio() for x in (period, half, *offset)]
    unit = max(b for _, b in ratios)
    return [a * (unit // b) for a, b in ratios]


def support(offset, period, half, ranks):
    """Exact length in phase, conditional on the input floating-point residues.

    A point at r belongs to every shifted window with center in (r-h, r+h) modulo
    the period. As the center sweeps the circle, add its centered rank on entry
    and remove it on exit. Equal boundaries are processed as one event. They have
    zero length, but the actual prediction uses the original strict inequalities.
    """
    if not math.isfinite(period) or not 0 < half < 0.5 * period:
        raise ValueError("window")
    p, h, *offsets = lengths(offset, period, half)
    n = len(ranks)
    selected = [int(v) for x, v in zip(offsets, ranks, strict=True) if abs(x) < h]
    m, score = len(selected), sum(selected)
    evidence = dict(inside=m, n=n, centered=score)
    if m < 5 or n - m < 5 or score <= 0:
        return dict(**evidence, tail=None, supported=False)
    events = defaultdict(lambda: [0, 0])
    size = total = 0
    for x, v in zip(offsets, ranks, strict=True):
        left, right = (x - h) % p, (x + h) % p
        v = int(v)
        if left > right:  # Active immediately before crossing phase zero.
            size += 1
            total += v
        events[left][0] += 1
        events[left][1] += v
        events[right][0] -= 1
        events[right][1] -= v
    start = size, total
    events[p] = [0, 0]
    area = previous = 0
    for x, (dm, ds) in sorted(events.items()):
        # Squaring preserves the order on positive scores. Use Python integers.
        if (
            5 <= size <= n - 5
            and total > 0
            and total**2 * m * (n - m) >= score**2 * size * (n - size)
        ):
            area += x - previous
        size += dm
        total += ds
        previous = x
    if (size, total) != start or not 0 <= area <= p:
        raise ValueError("circular sweep")
    return dict(
        **evidence,
        tail=area / p,
        fraction=[str(area), str(p)],
        supported=area * 20 * K <= p,
    )


def prediction(times, magnitudes, fit):
    """The times use the exact discovery origin. No search is made on this sample."""
    t = np.asarray(times, dtype=np.float64)
    ranks = centered_ranks(magnitudes)
    if t.shape != ranks.shape or not np.isfinite(t).all() or not np.all(np.diff(t) > 0):
        raise ValueError("ordered validation times")
    period, center, width = (fit[k] for k in ("days", "center", "duration"))
    if not (0 < width < period and math.isfinite(center) and math.isfinite(period)):
        raise ValueError("prediction")
    hp = 0.5 * period
    offset = (t - center + hp) % period - hp
    return support(offset, period, 0.5 * width, ranks)
