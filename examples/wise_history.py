"""Compare each new WISE visit with the previous visits of the same source.

The decision stage receives only the completed visits. Associations and
exposure stacks in this example are prepared from an existing archive.
"""

import argparse
import csv
import math
from pathlib import Path
from typing import NamedTuple

import numpy as np
from astropy.stats import bayesian_blocks

from examples import infrared_search as survey
from examples.neowise_blocks import prior


class History(NamedTuple):
    source: int
    start: int
    stop: int
    edges: tuple[np.ndarray, np.ndarray]


class Update(NamedTuple):
    parent: int
    visit: int
    mjd: float
    w1: bool
    w2: bool

    @property
    def alert(self):
        return self.w1 and self.w2


def check(visits):
    """Require two positive fluxes and errors per strictly ordered visit."""
    parents, offsets, t, y, s, counts = visits
    for field in (parents, offsets, counts):
        if field.dtype != np.int64 or field.ndim != 1:
            raise ValueError("expected integer source IDs, offsets and visit sizes")
    if (
        len(np.unique(parents)) != len(parents)
        or len(offsets) != len(parents) + 1
        or offsets[0] != 0
        or offsets[-1] != len(t)
        or np.any(offsets[1:] < offsets[:-1])
        or counts.shape != t.shape
        or np.any(counts < 3)
    ):
        raise ValueError("inconsistent source or visit index")
    if (
        t.ndim != 1
        or y.shape != s.shape
        or y.shape != (2, len(t))
        or any(a.dtype != np.float64 or not np.isfinite(a).all() for a in (t, y, s))
        or np.any(y <= 0)
        or np.any(s <= 0)
    ):
        raise ValueError("expected two bands of positive flux, error and finite dates")
    for a, b in zip(offsets[:-1], offsets[1:], strict=True):
        if b > a + 1 and np.any(t[a + 1 : b] <= t[a : b - 1]):
            raise ValueError("visit dates must increase within each source")


def fit(visits, blocks=bayesian_blocks):
    """Fit the baseline history for each decision. None uses one block."""
    check(visits)
    histories = []
    offsets = visits.offsets
    for i, (start, end) in enumerate(zip(offsets[:-1], offsets[1:], strict=True)):
        start = int(start)
        for j in range(start + 2, end):
            t = visits.times[start:j]
            if blocks is None:
                edges = (t[[0, -1]], t[[0, -1]])
            else:
                penalty = prior(len(t))
                edges = tuple(
                    blocks(t, y[start:j], s[start:j], fitness="measures", ncp_prior=penalty)
                    for y, s in zip(visits.flux, visits.errors, strict=True)
                )
            histories.append(History(i, start, j, edges))
    return histories


def bright(value, error, base):
    """A strict cutoff. Keep the subtraction on the left to avoid rerounding it."""
    return float(value) - base.mean > 5 * max(base.scatter, math.hypot(base.error, error))


def compare(visits, histories):
    """Classify the new measurement after fixing both baselines."""
    bases, updates = [], []
    for i, a, j, edges in histories:
        t = visits.times[a:j]
        if not (int(visits.offsets[i]) == a <= j - 2 and j < visits.offsets[i + 1]):
            raise ValueError("history crosses a source boundary")
        pair = tuple(
            survey.baseline(t, y[a:j], s[a:j], bounds)
            for y, s, bounds in zip(visits.flux, visits.errors, edges, strict=True)
        )
        flags = tuple(
            bright(y[j], s[j], base)
            for y, s, base in zip(visits.flux, visits.errors, pair, strict=True)
        )
        bases.append(pair)
        updates.append(Update(int(visits.parents[i]), j - a, float(visits.times[j]), *flags))
    return bases, updates


def save(path, updates):
    """Save all decisions, including visits with no alert."""
    with path.open("x", encoding="ascii", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(("parent", "visit", "mjd", "w1", "w2", "alert"))
        for u in updates:
            out.writerow((u.parent, u.visit, u.mjd, int(u.w1), int(u.w2), int(u.alert)))


def run(visits, path, blocks=bayesian_blocks):
    histories = fit(visits, blocks)
    _, updates = compare(visits, histories)
    save(path, updates)
    return len(updates), sum(u.alert for u in updates), len({u.parent for u in updates if u.alert})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--paired", action="store_true", help="Use the archived host and field visits"
    )
    source.add_argument(
        "--exposures", type=Path, help="Local WISE exposures in the infrared example format"
    )
    method = parser.add_mutually_exclusive_group()
    method.add_argument("--rust", action="store_true", help="Use Rastropy's Bayesian Blocks")
    method.add_argument(
        "--single-block", action="store_true", help="Use all earlier visits without fitting"
    )
    parser.add_argument("output", type=Path, help="New CSV file")
    opts = parser.parse_args()
    if opts.paired:
        from docs.benchmarks.infrared_alerts.search import visits

        data = visits()
    else:
        data, _ = survey.prepare(*survey.read(opts.exposures))
    blocks = None if opts.single_block else bayesian_blocks
    if opts.rust:
        from rastropy.stats import bayesian_blocks as blocks
    n, alerts, count = run(data, opts.output, blocks)
    print(f"{n:,} updates, {alerts:,} alerts on {count:,} sources")


if __name__ == "__main__":
    main()
