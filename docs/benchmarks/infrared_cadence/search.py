"""Build every distinct sampled pulse and recover it with the original two-band search."""

import hashlib
import json
import lzma
from pathlib import Path
from typing import NamedTuple

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_cadence import windows as w
from docs.benchmarks.infrared_controls.science import fields, selected
from examples import infrared_search as app

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "infrared_controls/evidence/stock/replay.json.xz"
EXPECTED = "a6c7008a2cabf537afe9d8362ab19acdf27b36f7b47589fc6ef9fcd0a2a93827"
LEVELS = ("flux25", "flux50", "flux100", "error4", "error8")
PRIMARY = LEVELS.index("flux50")
DURATION = w.DAYS.index(365)
SHORT = w.DAYS.index(180)


def visits():
    data = ARCHIVE.read_bytes()
    require(hashlib.sha256(data).hexdigest() == EXPECTED, "original visit archive")
    state = json.loads(lzma.decompress(data))
    all_visits = app.Visits(*(np.array(x) for x in state["visits"]))
    v = fields(all_visits)
    require(
        len(v.parents) == 582 and np.count_nonzero(np.diff(v.offsets) >= 2) == 278,
        "matched fields and fit counts",
    )
    require(np.all(np.diff(v.parents) > 0), "unique field positions")
    require(np.all(np.isfinite(v.errors)) and np.all(v.errors > 0), "errors")
    require(np.all(np.isfinite(v.flux)) and np.all(v.flux > 0), "fluxes")
    require(np.all(v.counts >= 3), "retained visits")
    return v


def amounts(v):
    """Flux additions by source, amplitude and band. Sources with <3 visits cannot qualify."""
    levels = np.zeros((len(v.parents), len(LEVELS), 2))
    for i, (a, b) in enumerate(zip(v.offsets[:-1], v.offsets[1:], strict=True)):
        if b - a < 3:
            continue
        y = np.median(v.flux[:, a:b], axis=1)
        s = np.median(v.errors[:, a:b], axis=1)
        levels[i] = (0.25 * y, 0.5 * y, y, 4 * s, 8 * s)
    return levels


def inject(v, c):
    """Each eligible slice becomes five curves, ordered by source, slice, then amplitude."""
    m = len(LEVELS)
    sources, left, right = c.patterns.T
    parents = np.arange(m * len(sources), dtype=np.int64)
    lengths = np.repeat(np.diff(v.offsets)[sources], m)
    offsets = np.r_[0, np.cumsum(lengths)]
    owner = np.repeat(parents, lengths)
    local = np.arange(len(owner)) - offsets[owner]
    sample = v.offsets[sources[owner // m]] + local
    inside = (left[owner // m] <= local) & (local < right[owner // m])
    level = amounts(v)[sources].reshape(-1, 2)
    flux = v.flux[:, sample].copy()
    flux[:, inside] += level[owner[inside]].T
    return app.Visits(
        parents, offsets, v.times[sample], flux, v.errors[:, sample].copy(), v.counts[sample]
    )


def match(start, stop, run):
    if run is None:
        return False
    left, right = run
    common = min(stop, right) - max(start, left)
    return common >= 2 and 2 * common >= stop - start + right - left - common


def select(test, choices):
    runs = []
    for i, p in enumerate(choices):
        a, b = test.offsets[i : i + 2]
        require(p.parent == i and p.visits == b - a, "choice order")
        run = selected(test.times[a:b], p)
        runs.append(run if run is not None else (-1, -1))
    return np.asarray(runs, dtype=np.int64).reshape(-1, len(LEVELS), 2)


def tally(c, runs):
    """Exact ticks per source, duration and amplitude. Outcomes are no run, miss and hit."""
    k = len(LEVELS)
    require(runs.shape == (len(c.patterns), k, 2), "one result per injected pulse")
    counts = np.zeros((*c.coverage.shape[:2], k, 3), dtype=np.int64)
    for row, ((i, a, b), lengths) in enumerate(zip(c.patterns, c.lengths, strict=True)):
        for j, (left, right) in enumerate(runs[row]):
            if (left, right) == (-1, -1):
                outcome = 0
            else:
                require(0 <= left and left + 2 <= right, "selected run")
                outcome = 2 if match(a, b, (left, right)) else 1
            counts[i, :, j, outcome] += lengths
    require(np.all(counts.sum(axis=-1) == c.coverage[:, :, 3, None]), "class totals")
    return counts


class Result(NamedTuple):
    calendar: w.Calendar
    injected: app.Visits
    edges: list
    choices: list
    baselines: list
    runs: np.ndarray
    outcomes: np.ndarray


def evaluate(v, blocks, clock=None):
    c = w.calendar(v)
    test = inject(v, c)
    if clock is not None:
        clock()
    edges = app.fit(test, blocks)
    if clock is not None:
        clock()
    choices, bases = app.detect(test, edges)
    runs = select(test, choices)
    return Result(c, test, edges, choices, bases, runs, tally(c, runs))
