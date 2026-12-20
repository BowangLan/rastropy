"""Find candidate flares in the public GJ 1243 short-cadence measurements.

The fitter and simple threshold see identical raw fluxes and never see
the event list. The comparison code loads labels after both searches.
"""

from pathlib import Path

import numpy as np
from astropy.stats import bayesian_blocks
from scipy.ndimage import median_filter

DATA = "gj1243_master_slc.dat"
LABELS = "gj1243_master_flares.tbl"
THRESHOLD = 2.5


def segments(folder):
    # Do not use the catalog's fourth (detrended) column.
    time, flux, errors = np.loadtxt(Path(folder) / DATA, usecols=(0, 1, 2), unpack=True)
    if not (
        np.isfinite([time, flux, errors]).all() and (np.diff(time) > 0).all() and (errors > 0).all()
    ):
        raise ValueError("expected ordered, finite photometry and positive errors")
    breaks = np.flatnonzero(np.diff(time) > 30.0 / 1440.0) + 1
    spans = np.r_[0, breaks, time.size]
    result = []
    for lo, hi in zip(spans, spans[1:]):
        t = time[lo:hi].copy()
        y = flux[lo:hi]
        width = min(121, 2 * ((len(t) - 1) // 2) + 1)
        baseline = median_filter(y, size=width, mode="reflect")
        residual = (y - baseline) / errors[lo:hi]
        result.append((t, residual, np.ones_like(t)))
    return result


def candidates(mask):
    """Half-open sample ranges. Keep two or more consecutive bright points."""
    switches = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    runs = []
    for start, stop in switches.reshape(-1, 2):
        if stop - start < 2:
            continue
        if runs and start - runs[-1][1] <= 1:
            runs[-1][1] = stop
        else:
            runs.append([start, stop])
    return np.asarray(runs, dtype=np.int64).reshape(-1, 2)


def locate(series, edges):
    """Select bright blocks. With edges=None, apply the cut to individual samples."""
    found = []
    offset = 0
    if edges is None:
        edges = [None] * len(series)
    for (time, residual, _), bounds in zip(series, edges, strict=True):
        if bounds is None:
            bright = residual > THRESHOLD
        else:
            starts = np.searchsorted(time, bounds[:-1])
            lengths = np.diff(np.r_[starts, len(time)])
            means = np.add.reduceat(residual, starts) / lengths
            bright = np.repeat(means > THRESHOLD, lengths)
        found.append(candidates(bright) + offset)
        offset += len(time)
    return np.concatenate(found)


def fit(series, *, blocks=bayesian_blocks):
    return [blocks(t, x, s, fitness="measures", p0=0.05) for t, x, s in series]


def labels(folder, time):
    rows = np.loadtxt(Path(folder) / LABELS)
    first, last = rows[:, :2].astype("i8").T
    if not (
        np.array_equal(first, rows[:, 0])
        and np.array_equal(last, rows[:, 1])
        and np.all(first >= 0)
        and np.all(last >= first)
        and np.all(last < len(time))
        and np.all(first[1:] > last[:-1])
        and np.array_equal(time[first], rows[:, 2])
        and np.array_equal(time[last], rows[:, 3])
    ):
        raise ValueError("catalog index or time mismatch")
    # The input catalog uses inclusive start and stop indices.
    return np.column_stack((first, last + 1)), rows


def matches(predicted, reference, *, strict=False):
    """Maximum-cardinality ordered matches for sorted nonoverlapping intervals."""
    pairs = []
    i = j = 0
    while i < len(predicted) and j < len(reference):
        a, b = predicted[i]
        c, d = reference[j]
        common = min(b, d) - max(a, c)
        ok = common >= 2 and (not strict or 2 * common >= max(b, d) - min(a, c))
        if ok:
            pairs.append((i, j))
            i += 1
            j += 1
        elif b <= d:
            i += 1
        else:
            j += 1
    return np.asarray(pairs, dtype=np.int64).reshape(-1, 2)


def score(found, folder, time):
    truth, rows = labels(folder, time)
    pairs = matches(found, truth)
    hits = np.zeros(len(rows), bool)
    hits[pairs[:, 1]] = True
    high = rows[:, 12] >= 4
    long = (rows[:, 3] - rows[:, 2]) * 1440 >= 20
    complex_ = rows[:, 11] == 2
    # Coincidence check. Move the candidate intervals by half the number
    # of samples. Drop the at most one interval straddling the seam.
    shifted = found + len(time) // 2
    shifted[shifted[:, 0] >= len(time)] -= len(time)
    shifted = shifted[shifted[:, 1] <= len(time)]
    shifted = shifted[shifted[:, 0].argsort()]

    def ratio(mask):
        return [int(np.sum(hits[mask])), int(np.sum(mask))]

    return dict(
        predictions=len(found),
        catalog=len(rows),
        matches=len(pairs),
        strict=len(matches(found, truth, strict=True)),
        shifted=len(matches(shifted, truth)),
        shifted_candidates=len(shifted),
        four=ratio(high),
        fewer=ratio(~high),
        long=ratio(long),
        short=ratio(~long),
        complex=ratio(complex_),
        classical=ratio(~complex_),
        peaks_outside=int(np.sum((rows[:, 4] < rows[:, 2]) | (rows[:, 4] > rows[:, 3]))),
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--method", choices=("stock", "rust", "threshold"), default="stock")
    opts = parser.parse_args()
    series = segments(opts.folder)
    if opts.method == "rust":
        from rastropy.stats import bayesian_blocks as fast

        boundaries = fit(series, blocks=fast)
    else:
        boundaries = fit(series) if opts.method == "stock" else None
    found = locate(series, boundaries)
    print(score(found, opts.folder, np.concatenate([t for t, _, _ in series])))
