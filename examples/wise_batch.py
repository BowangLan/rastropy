"""Review short WISE light curves together while keeping each Bayesian Blocks fit separate.

This optional pipeline example uses the FITS inputs of examples.infrared_search.
Calling review with the original fitted edges also works without Rastropy.
"""

import argparse
import csv
import itertools
import math
from bisect import bisect_left
from pathlib import Path

import numpy as np
from astropy.stats import bayesian_blocks

from examples import infrared_search as survey
from examples.wise_followup import Alert

CHUNK = 2048


def _check(visits, edges):
    parents, offsets, times, flux, errors, counts = visits
    n = len(times)
    if (
        parents.ndim != 1
        or parents.dtype != np.int64
        or offsets.dtype != np.int64
        or offsets.shape != (len(parents) + 1,)
        or len(edges) != len(parents)
        or offsets[0] != 0
        or offsets[-1] != n
        or np.any(offsets < 0)
        or np.any(offsets > n)
        or times.ndim != 1
        or counts.shape != (n,)
        or flux.shape != (2, n)
        or errors.shape != (2, n)
    ):
        raise ValueError("unaligned WISE sample")
    sizes = np.diff(offsets)
    if np.any((sizes < 0) | (sizes > 64)):
        raise ValueError("expected zero to 64 visits per source")
    for x in (times, flux, errors):
        if type(x) is not np.ndarray or x.dtype != np.float64 or (n and x.strides[-1] != 8):
            raise ValueError("expected contiguous binary64 observations in each band")
        if not np.all(np.isfinite(x)):
            raise ValueError("nonfinite observations")
    if np.any((flux < 1e-12) | (flux > 1e12) | (errors < 1e-12) | (errors > 1e12)):
        raise ValueError("expected WISE visit fluxes and errors in [1e-12, 1e12]")
    if n:
        # A break in time order is allowed only between two sources.
        ordered = times[1:] > times[:-1]
        ordered[offsets[(offsets > 0) & (offsets < n)] - 1] = True
        if not ordered.all():
            raise ValueError("expected increasing visit dates")
    return sizes


def _gate(visits, sizes):
    """Group equal lengths so no padding, NaN rules or inferred missing data enter."""
    result = [False] * len(sizes)
    for n in np.unique(sizes[sizes >= 2]).tolist():
        ids = np.flatnonzero(sizes == n)
        ix = visits.offsets[ids, None] + np.arange(n)
        for band in (0, 1):
            y = visits.flux[band, ix]
            scaled = (y - np.median(y, axis=1, keepdims=True)) / visits.errors[band, ix]
            scores = (scaled**2).tolist()
            for i, row in zip(ids.tolist(), scores, strict=True):
                passed = math.fsum(row) / (n - 1) > 1.0
                result[i] = passed if not band else (result[i] and passed)
    return result


def _order(times, offsets, edges, band, y, s):
    """Find nonempty blocks and reduce all runs in one band together."""
    starts, limits = [], [0]
    for a, b, pair in zip(offsets[:-1], offsets[1:], edges, strict=True):
        if a < b:
            starts.append(a)
        if b - a < 2:
            if pair is not None:
                raise ValueError("unexpected short fit")
        else:
            if pair is None or len(pair) != 2:
                raise ValueError("expected two fitted bands")
            cuts = pair[band]
            if (
                type(cuts) is not np.ndarray
                or cuts.ndim != 1
                or cuts.dtype != np.float64
                or not 2 <= len(cuts) <= b - a + 1
                or cuts[0] != times[a]
                or cuts[-1] != times[b - 1]
            ):
                raise ValueError("unaligned fitted edges")
            for x in cuts.tolist()[1:-1]:
                j = bisect_left(times, x, a, b)
                if not starts[-1] < j < b or x >= times[b - 1]:
                    raise ValueError("invalid or empty fitted block")
                starts.append(j)
        limits.append(len(starts))
    # A single visit occupies a placeholder run, so it cannot enter a neighbor's sum.
    stops = starts[1:] + [len(times)]
    length = np.subtract(stops, starts)
    means = np.add.reduceat(y, starts) / length
    variances = np.add.reduceat(s * s, starts)
    owner = np.repeat(np.arange(len(edges)), np.diff(limits))
    order = np.lexsort((means, owner))
    return limits, order.tolist(), starts, stops, means.tolist(), variances.tolist()


def _scatter(values, mean):
    # Retain the NumPy scalar power in the original scatter calculation.
    return math.sqrt(math.fsum((v - mean) ** 2 for v in values) / len(values))


def _baselines(visits, edges, offsets, times, band):
    y, s = visits.flux[band], visits.errors[band]
    limits, order, starts, stops, means, variances = _order(times, offsets, edges, band, y, s)
    flux = list(y)
    states = []
    for i, (a, b) in enumerate(zip(offsets[:-1], offsets[1:], strict=True)):
        if b - a < 2:
            states.append(None)
            continue
        values = []
        high = np.ones(b - a, dtype=bool)
        total = mean = error = 0.0
        scatter = None
        for k in order[limits[i] : limits[i + 1]]:
            u, v = starts[k], stops[k]
            if values:
                noise = math.hypot(error, math.sqrt(variances[k]) / (v - u))
                # If the difference cannot exceed five times the noise, the
                # (possibly larger) scatter cannot change this decision.
                diff = means[k] - mean
                if diff > 5 * noise:
                    scatter = _scatter(values, mean)
                    if diff > 5 * scatter:
                        break
            values.extend(flux[u:v])
            high[u - a : v - a] = False
            total += variances[k]
            mean = math.fsum(values) / len(values)
            error = math.sqrt(total) / len(values)
            scatter = None
        if scatter is None:
            scatter = _scatter(values, mean)
        states.append(survey.Baseline(mean, scatter, error, high))
    return states


def _chunk(visits, edges, sizes):
    if not np.any(sizes >= 2):
        choices, states = survey.detect(visits, edges)
        return choices, states, [None] * len(choices)
    offsets, times = visits.offsets.tolist(), visits.times.tolist()
    passed = _gate(visits, sizes)
    first, second = (_baselines(visits, edges, offsets, times, k) for k in (0, 1))
    choices, states, alerts = [], [], []
    for i, parent in enumerate(visits.parents.tolist()):
        a, b = offsets[i], offsets[i + 1]
        peak = alert = bases = None
        if b - a >= 2:
            bases = first[i], second[i]
            inside = np.flatnonzero(bases[0].high & bases[1].high).tolist()
            if any(right == left + 1 for left, right in itertools.pairwise(inside)):
                peak = survey.peak(
                    visits.times[a:b], visits.flux[:, a:b], visits.errors[:, a:b], bases
                )
            else:
                for j in inside:
                    score = 0.0
                    for k, base in enumerate(bases):
                        scale = max(base.scatter, math.hypot(base.error, visits.errors[k, a + j]))
                        score += float(visits.flux[k, a + j] - base.mean) / scale
                    if alert is None or score > alert.score:
                        alert = Alert(j, times[a + j], score)
        choices.append(survey.Prediction(parent, b - a, passed[i], peak))
        states.append(bases)
        alerts.append(alert)
    return choices, states, alerts


def review(visits, edges):
    """Return the original choices and baseline state plus isolated review alerts."""
    sizes = _check(visits, edges)
    result = ([], [], [])
    for i in range(0, len(sizes), CHUNK):
        stop = min(len(sizes), i + CHUNK)
        a, b = visits.offsets[i], visits.offsets[stop]
        tile = survey.Visits(
            visits.parents[i:stop],
            visits.offsets[i : stop + 1] - a,
            visits.times[a:b],
            visits.flux[:, a:b],
            visits.errors[:, a:b],
            visits.counts[a:b],
        )
        selected = _chunk(tile, edges[i:stop], sizes[i:stop])
        for dest, rows in zip(result, selected, strict=True):
            dest.extend(rows)
    return result


def save(path, choices, alerts):
    """Match the CSV of examples.wise_followup including priority and ordering."""
    with Path(path).open("x", encoding="ascii", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["parent", "visits", "passes", "kind", "date", "score"])
        for p, a in zip(choices, alerts, strict=True):
            lead = p.peak if p.peak is not None else a
            if lead is not None:
                rule = "run" if p.peak is not None else "review"
                writer.writerow([p.parent, p.visits, int(p.passes), rule, lead.date, lead.score])


def run(exposures, output, blocks=bayesian_blocks):
    visits, _ = survey.prepare(*survey.read(exposures))
    choices, _, alerts = review(visits, survey.fit(visits, blocks))
    save(output, choices, alerts)
    return sum(p.peak is not None for p in choices), sum(a is not None for a in alerts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("exposures", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument(
        "--rust", action="store_true", help="Use Rastropy for the separate Bayesian Blocks fits"
    )
    opts = cli.parse_args()
    blocks = bayesian_blocks
    if opts.rust:
        from rastropy.stats import bayesian_blocks as blocks
    runs, alerts = run(opts.exposures, opts.output, blocks)
    print(f"{runs:,} original candidates and {alerts:,} additional alerts for review")
