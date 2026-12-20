"""Find coincident W1 and W2 excesses in local WISE exposures.

Use the input builder in docs/benchmarks/infrared_survey. Only the
positions' numeric identifiers and exposure measurements enter this
job. This is an independent detector, not a physical classification.
"""

import argparse
import csv
import math
from pathlib import Path
from typing import NamedTuple

import numpy as np
from astropy.io import fits
from astropy.stats import bayesian_blocks

from examples.neowise_blocks import prior

END_MJD = 59_945
MAX_GAP = 60.0
FIELDS = np.dtype(
    [
        ("parent", "i8"),
        ("mjd", "f8"),
        ("dist", "f8"),
        ("allwise", "i8"),
        ("cc", "S2"),
        ("quality", "S2"),
        ("frame", "i4"),
        ("qi", "f8"),
        ("w1", "f8"),
        ("e1", "f8"),
        ("w2", "f8"),
        ("e2", "f8"),
    ]
)


class Visits(NamedTuple):
    parents: np.ndarray
    offsets: np.ndarray
    times: np.ndarray
    flux: np.ndarray
    errors: np.ndarray
    counts: np.ndarray


class Selection(NamedTuple):
    eligible: np.ndarray
    associated: np.ndarray
    nearest: np.ndarray
    clean: np.ndarray
    assignment: np.ndarray


class Baseline(NamedTuple):
    mean: float
    scatter: float
    error: float
    high: np.ndarray


class Peak(NamedTuple):
    first: float
    last: float
    peak_w1: float
    peak_w2: float
    score: float

    @property
    def date(self):
        return 0.5 * (self.peak_w1 + self.peak_w2)


class Prediction(NamedTuple):
    parent: int
    visits: int
    passes: bool
    peak: Peak | None


def read(path):
    """Take a native-endian copy so the FITS file can be closed."""
    with fits.open(path, memmap=False, character_as_bytes=True) as hdus:
        parents = np.array(hdus[0].data, dtype=np.int64, copy=True)
        data = hdus["EXPOSURES"].data
        if tuple(data.names) != FIELDS.names:
            raise ValueError("expected the infrared exposure columns in order")
        records = np.array(data.view(np.recarray), dtype=FIELDS, copy=True)
    return parents, records


def select(parents, rows):
    """Apply the association and quality tests in their declared order."""
    if parents.ndim != 1 or not len(parents) or np.any(np.diff(parents) <= 0):
        raise ValueError("expected unique parent IDs in increasing order")
    parent, t, distance, owner = (rows[k] for k in ("parent", "mjd", "dist", "allwise"))
    ids = np.searchsorted(parents, parent)
    if np.any(ids == len(parents)) or np.any(parents[ids] != parent):
        raise ValueError("unknown parent ID")
    if not (
        np.isfinite(t).all() and np.all((distance >= 0) & (distance <= 2)) and np.all(owner >= 0)
    ):
        raise ValueError("invalid observation metadata")

    eligible = t < END_MJD
    # Source positions are fixed within AllWISE. Prefer the nearest
    # catalog object per parent even if an individual estimate is poor.
    allwise = np.flatnonzero(eligible & (owner != 0))
    order = allwise[np.lexsort((owner[allwise], distance[allwise], parent[allwise]))]
    preferred = np.zeros(len(parents), dtype=owner.dtype)
    if len(order):
        first = order[np.r_[True, np.diff(parent[order]) != 0]]
        preferred[ids[first]] = owner[first]
    associated = eligible & ((owner == 0) | (owner == preferred[ids]))

    # np.lexsort is stable, so a final tie uses normalized input order.
    pos = np.flatnonzero(associated)
    order = pos[np.lexsort((owner[pos], distance[pos], t[pos], parent[pos]))]
    if len(order):
        first = np.r_[True, (np.diff(parent[order]) != 0) | (np.diff(t[order]) != 0)]
        order = order[first]

    both = np.isin(rows["quality"], [b"AA", b"AB", b"BA", b"BB"])
    ok = (owner != 0) | (both & (rows["frame"] > 0) & (rows["qi"] > 0))
    ok &= rows["cc"] == b"00"
    for b in ("1", "2"):
        err = rows["e" + b]
        ok &= np.isfinite(rows["w" + b]) & (err > 0) & (err <= 0.2)
    return eligible, associated, order, order[ok[order]]


def group_medians(values, groups, starts, counts):
    """Median per nonempty run in one sort, including even-sized runs."""
    order = np.lexsort((values, groups))
    left = starts + (counts - 1) // 2
    right = starts + counts // 2
    return 0.5 * (values[order[left]] + values[order[right]])


def prepare(parents, rows):
    eligible, associated, nearest, clean = select(parents, rows)
    parent, time = rows["parent"][clean], rows["mjd"][clean]
    assignment = np.full(len(rows), -1, dtype=np.int64)
    if len(time) == 0:
        empty = np.empty((2, 0))
        data = Visits(
            parents, np.zeros(len(parents) + 1, dtype=np.int64), time, empty, empty.copy(), clean
        )
        return data, Selection(eligible, associated, nearest, clean, assignment)

    starts = np.r_[0, 1 + np.flatnonzero((np.diff(parent) != 0) | (np.diff(time) > MAX_GAP))]
    counts = np.diff(np.r_[starts, len(time)])
    groups = np.repeat(np.arange(len(starts)), counts)
    retain = counts >= 3
    mapping = np.where(retain, np.cumsum(retain) - 1, -1)
    assignment[clean] = mapping[groups]
    selected = parent[starts[retain]]
    offsets = np.searchsorted(selected, parents)
    offsets = np.r_[offsets, len(selected)]

    def med(x):
        return group_medians(x, groups, starts, counts)

    def coadd(band):
        f = 10.0 ** (-0.4 * (rows["w" + band][clean] - 12.0))
        s = f * (0.4 * math.log(10)) * rows["e" + band][clean]
        center = med(f)
        spread = med(np.abs(f - center[groups]))
        formal = np.sqrt(np.add.reduceat(s * s, starts)) / counts
        scale = np.maximum(formal, 1.4826 * spread / np.sqrt(counts))
        return center[retain], scale[retain]

    (y1, s1), (y2, s2) = coadd("1"), coadd("2")
    visits = Visits(
        parents, offsets, med(time)[retain], np.stack([y1, y2]), np.stack([s1, s2]), counts[retain]
    )
    return visits, Selection(eligible, associated, nearest, clean, assignment)


def fit(visits, blocks=bayesian_blocks):
    """Keep both bands in the original increasing time order."""
    edges = []
    for a, b in zip(visits.offsets[:-1], visits.offsets[1:], strict=True):
        if b - a < 2:
            edges.append(None)
            continue
        penalty = prior(int(b - a))
        edges.append(
            tuple(
                blocks(visits.times[a:b], y[a:b], s[a:b], fitness="measures", ncp_prior=penalty)
                for y, s in zip(visits.flux, visits.errors, strict=True)
            )
        )
    return edges


def baseline(t, y, s, edges):
    """Merge the faintest fitted blocks up to the first five-sigma excursion."""
    limits = np.r_[0, np.searchsorted(t, edges[1:-1]), len(t)]
    start, stop = limits[:-1], limits[1:]
    means = np.add.reduceat(y, start) / (stop - start)
    variance = np.add.reduceat(s * s, start)
    order = np.argsort(means, kind="stable")
    high = np.ones(len(t), dtype=bool)
    total, values = 0.0, []
    mean = error = scatter = 0.0
    for pos, i in enumerate(order):
        a, b = start[i], stop[i]
        if pos:
            e = math.sqrt(variance[i]) / (b - a)
            if means[i] - mean > 5 * max(scatter, math.hypot(error, e)):
                break
        high[a:b] = False
        values.extend(y[a:b])
        total += variance[i]
        mean = math.fsum(values) / len(values)
        error = math.sqrt(total) / len(values)
        square = math.fsum((v - mean) ** 2 for v in values)
        scatter = math.sqrt(square / len(values))
    return Baseline(mean, scatter, error, high)


def peak(t, flux, errors, bases):
    """Select a joint run and average its two independently selected peak dates."""
    joint = bases[0].high & bases[1].high
    if not np.any(joint[1:] & joint[:-1]):
        return None
    limits = np.flatnonzero(np.diff(np.r_[False, joint, False]))
    best = None
    for a, b in limits.reshape((-1, 2)):
        if b - a < 2:
            continue
        scores, dates = [], []
        for y, s, base in zip(flux, errors, bases, strict=True):
            i = a + np.argmax(y[a:b])
            scale = max(base.scatter, math.hypot(base.error, s[i]))
            scores.append(float(y[i] - base.mean) / scale)
            dates.append(float(t[i]))
        score = sum(scores)
        if best is None or score > best.score:
            best = Peak(float(t[a]), float(t[b - 1]), *dates, score)
    return best


def detect(visits, edges):
    choices, states = [], []
    for i, (name, pair) in enumerate(zip(visits.parents, edges, strict=True)):
        a, b = visits.offsets[i : i + 2]
        if b - a < 2:
            if pair is not None:
                raise ValueError("unexpected short fit")
            choices.append(Prediction(int(name), int(b - a), False, None))
            states.append(None)
            continue
        t, y, s = visits.times[a:b], visits.flux[:, a:b], visits.errors[:, a:b]
        bases = tuple(baseline(t, f, e, c) for f, e, c in zip(y, s, pair, strict=True))
        states.append(bases)
        residuals = ((y - np.median(y, axis=1, keepdims=True)) / s) ** 2
        # Sum accurately so shuffling the dates preserves the gate.
        passed = all(math.fsum(band) / (len(t) - 1) > 1.0 for band in residuals)
        choices.append(Prediction(int(name), len(t), passed, peak(t, y, s, bases)))
    return choices, states


def save(path, choices):
    with Path(path).open("x", encoding="ascii", newline="") as output:
        dest = csv.writer(output, lineterminator="\n")
        dest.writerow(
            ["parent", "visits", "passes", "first", "last", "peak_w1", "peak_w2", "score", "date"]
        )
        for name, n, passed, candidate in choices:
            values = (*candidate, candidate.date) if candidate is not None else ("",) * 6
            dest.writerow([name, n, int(passed), *values])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exposures", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--rust", action="store_true", help="use the direct Rastropy function")
    args = parser.parse_args()
    if args.rust:
        from rastropy.stats import bayesian_blocks as blocks
    else:
        blocks = bayesian_blocks
    visits, _ = prepare(*read(args.exposures))
    choices, _ = detect(visits, fit(visits, blocks))
    save(args.output, choices)
    print(
        f"{len(choices)} hosts, {len(visits.times)} visits, "
        f"{sum(c.peak is not None for c in choices)} candidate peaks"
    )


if __name__ == "__main__":
    main()
