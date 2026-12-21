"""Additional single-visit candidates on original and injected WISE visits."""

import json
import lzma
from pathlib import Path
from typing import NamedTuple

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.infrared_cadence import search as earlier
from docs.benchmarks.infrared_cadence import windows
from docs.benchmarks.infrared_controls.science import fields
from examples import infrared_search as app
from examples import wise_followup

HERE = Path(__file__).resolve().parent
LEVELS = (*earlier.LEVELS, "W1_only", "W2_only")
DAYS = windows.DAYS
PRIMARY = (DAYS.index(90), LEVELS.index("flux50"))
NO_ALERT, REGULAR, WRONG, OLD, NEW = range(5)
KINDS = ("none", "run", "elsewhere", "existing", "added")


def visits(practice=False):
    require(sha(earlier.ARCHIVE) == earlier.EXPECTED, "paired photometry archive")
    source = json.loads(lzma.decompress(earlier.ARCHIVE.read_bytes()))
    v = app.Visits(*(np.array(a) for a in source["visits"]))
    field = fields(v)
    require(len(field.parents) == 582 and len(field.times) == 3996, "field sample")
    require(len(v.times) == 10723 and np.count_nonzero(np.diff(v.offsets) >= 2) == 843, "fits")
    if practice:
        use = int(np.flatnonzero(np.diff(field.offsets) >= 8)[2]) + 1
        ids = np.r_[0:use, len(field.parents) : len(field.parents) + use]
        lengths = np.diff(v.offsets)[ids]
        index = np.concatenate([np.arange(*v.offsets[i : i + 2]) for i in ids])
        v = app.Visits(
            v.parents[ids],
            np.r_[0, np.cumsum(lengths)],
            v.times[index],
            v.flux[:, index].copy(),
            v.errors[:, index].copy(),
            v.counts[index],
        )
    return v


class Calendar(NamedTuple):
    source: np.ndarray
    visit: np.ndarray
    lengths: np.ndarray


def calendar(v):
    """Exact start intervals containing one visit and excluding both neighbors."""
    source = []
    ids = []
    lengths = []
    for i, (a, b) in enumerate(zip(v.offsets[:-1], v.offsets[1:], strict=True)):
        if b - a < 2:
            continue
        t = windows.ticks(v.times[a:b])
        for k, current in enumerate(t):
            source.append(i)
            ids.append(k)
            row = []
            for days in DAYS:
                width = days * windows.TICKS
                left = max(windows.FIRST * windows.TICKS, current - width)
                right = min(windows.LAST * windows.TICKS - width, current)
                if k:
                    left = max(left, t[k - 1])
                if k + 1 < len(t):
                    right = min(right, t[k + 1] - width)
                row.append(max(0, right - left))
            lengths.append(row)
    return Calendar(
        np.array(source, dtype=np.int64),
        np.array(ids, dtype=np.int64),
        np.array(lengths, dtype=np.int64).reshape(-1, len(DAYS)),
    )


def amounts(v):
    delta = np.zeros((len(v.parents), len(LEVELS), 2))
    for i, (a, b) in enumerate(zip(v.offsets[:-1], v.offsets[1:], strict=True)):
        if b - a >= 2:
            y = np.median(v.flux[:, a:b], axis=1)
            s = np.median(v.errors[:, a:b], axis=1)
            delta[i] = (y / 4, y / 2, y, 4 * s, 8 * s, (y[0] / 2, 0.0), (0.0, y[1] / 2))
    return delta


def batch(original, v, c):
    """Prepend all unmodified hosts and fields. Negative IDs denote injected copies."""
    label = np.repeat(c.source, len(LEVELS))
    offsets = np.r_[0, np.cumsum(np.diff(v.offsets)[label])]
    owners = np.repeat(np.arange(len(label)), np.diff(offsets))
    visit = np.arange(len(owners)) - offsets[owners]
    src = v.offsets[label[owners]] + visit
    change = offsets[:-1] + np.repeat(c.visit, len(LEVELS))
    flux = v.flux[:, src].copy()
    flux[:, change] += amounts(v)[c.source].reshape(-1, 2).T
    return app.Visits(
        np.r_[original.parents, -1 - np.arange(len(label))],
        np.r_[original.offsets, len(original.times) + offsets[1:]],
        np.r_[original.times, v.times[src]],
        np.concatenate([original.flux, flux], axis=1),
        np.concatenate([original.errors, v.errors[:, src]], axis=1),
        np.r_[original.counts, v.counts[src]],
    )


def outcome(original, choice, alert, index):
    if choice.peak is not None:
        return REGULAR
    if alert is None:
        return NO_ALERT
    if alert.visit != index:
        return WRONG
    if original is not None and original.visit == index:
        return OLD
    return NEW


def score(n, c, choices, alerts):
    """Separate misses, unchanged singletons and new matches. Durations share fits."""
    kinds = np.empty((len(c.source), len(LEVELS)), dtype=np.int8)
    ticks = np.zeros((n, len(DAYS), len(LEVELS), len(KINDS)), dtype=np.int64)
    for j, (i, k) in enumerate(zip(c.source, c.visit, strict=True)):
        for level in range(len(LEVELS)):
            pos = 2 * n + j * len(LEVELS) + level
            which = outcome(alerts[n + i], choices[pos], alerts[pos], k)
            kinds[j, level] = which
            ticks[i, :, level, which] += c.lengths[j]
    return kinds, ticks


class Result(NamedTuple):
    calendar: Calendar
    sample: app.Visits
    edges: list
    choices: list
    states: list
    alerts: list
    kinds: np.ndarray
    ticks: np.ndarray


def evaluate(original, blocks, clock=None):
    v = fields(original)
    c = calendar(v)
    sample = batch(original, v, c)
    if clock:
        clock()
    edges = app.fit(sample, blocks)
    if clock:
        clock()
    return finish(sample, c, edges, len(v.parents))


def finish(sample, c, edges, n):
    choices, states = app.detect(sample, edges)
    alerts = wise_followup.review(sample, choices, states)
    kinds, ticks = score(n, c, choices, alerts)
    return Result(c, sample, edges, choices, states, alerts, kinds, ticks)
