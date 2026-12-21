"""Exact calendar weights for rectangular pulses observed at irregular visit dates."""

from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass

import numpy as np

from docs.benchmarks.development275.schedule import require

TICKS = 2**37  # Exact spacing of binary64 days for MJD in [32768, 65536).
FIRST, LAST = 55200, 59945
DAYS = (30, 90, 180, 270, 365, 540, 730)
EMPTY = (0, 0)


def ticks(times):
    dates = np.asarray(times)
    require(dates.ndim == 1 and dates.dtype == np.float64, "binary64 visit dates")
    require(bool(np.all((32768 <= dates) & (dates < 65536))), "date range")
    require(bool(np.all(dates[:-1] < dates[1:])), "increasing dates")
    return tuple(map(int, dates * TICKS))


def span(duration):
    require(type(duration) is int and 0 < duration < LAST - FIRST, "duration in days")
    return (LAST - FIRST - duration) * TICKS


def sweep(t, width, low, high):
    """Start in (low, high]. On (x, y] use the exact membership at y."""
    require(low < high and width > 0, "positive start interval and pulse")
    corners = {low, high}
    corners.update(x for time in t for x in (time - width, time) if low < x < high)
    result = Counter()
    left = low
    for right in sorted(corners)[1:]:
        a, b = bisect_left(t, right), bisect_left(t, right + width)
        result[(a, b) if a < b else EMPTY] += right - left
        left = right
    require(sum(result.values()) == high - low and min(result.values()) > 0, "partition")
    return dict(result)


def intersections(t, width, low, high):
    """Independent construction from constraints on the first, last and neighboring visits."""
    require(low < high and width > 0, "positive start interval and pulse")
    lengths = {}
    for a in range(len(t)):
        for b in range(a + 1, len(t) + 1):
            # Include t[a:b] and exclude the immediate neighbors when present.
            left = max(low, t[b - 1] - width, t[a - 1] if a else low)
            right = min(high, t[a], t[b] - width if b < len(t) else high)
            if left < right:
                lengths[a, b] = right - left
    empty = high - low - sum(lengths.values())
    require(empty >= 0, "nonoverlapping slice lengths")
    if empty:
        lengths[EMPTY] = empty
    return lengths


@dataclass(frozen=True)
class Calendar:
    # For every source and duration, time at zero, one, all (>=2) or eligible visits.
    coverage: np.ndarray
    # Each row is a unique eligible (source position, first visit, stop visit) triple.
    patterns: np.ndarray
    # Corresponding start interval length at each duration, zero if impossible.
    lengths: np.ndarray


def calendar(visits, *, independent=False):
    """Coalesce equal eligible injections before a single fit. Keep ineligible time."""
    count = len(visits.parents)
    offsets = visits.offsets
    require(
        len(offsets) == count + 1
        and offsets[0] == 0
        and offsets[-1] == len(visits.times)
        and np.all(np.diff(offsets) >= 0),
        "source offsets",
    )
    coverage = np.zeros((count, len(DAYS), 4), dtype=np.int64)
    lengths = {}
    for i, (lo, hi) in enumerate(zip(offsets[:-1], offsets[1:], strict=True)):
        t = ticks(visits.times[lo:hi])
        for j, days in enumerate(DAYS):
            window = (t, days * TICKS, FIRST * TICKS, (LAST - days) * TICKS)
            segments = (intersections if independent else sweep)(*window)
            for (a, b), length in segments.items():
                size = b - a
                if size <= 1:
                    category = size
                elif size == len(t):
                    category = 2
                else:
                    category = 3
                    key = (i, a, b)
                    if key not in lengths:
                        lengths[key] = [0] * len(DAYS)
                    lengths[key][j] = length
                coverage[i, j, category] += length
    require(np.all(coverage.sum(axis=2) == list(map(span, DAYS))), "calendar conservation")
    keys = sorted(lengths)
    patterns = np.array(keys, dtype=np.int64).reshape(-1, 3)
    values = np.array([lengths[k] for k in keys], dtype=np.int64).reshape(-1, len(DAYS))
    eligible = np.zeros((count, len(DAYS)), dtype=np.int64)
    np.add.at(eligible, patterns[:, 0], values)
    require(np.array_equal(eligible, coverage[:, :, 3]), "eligible time accounted")
    return Calendar(coverage, patterns, values)
