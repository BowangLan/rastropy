"""Shuffled-date controls and held-out scoring on published peak times."""

import math

import numpy as np

from docs.benchmarks.development275.schedule import require
from examples.infrared_search import Peak, Prediction

SEED = 3892026
TRIALS = 100
METRICS = (
    "candidates",
    "matched",
    "overlap",
    "both",
    "passing",
    "passing_candidate",
    "passing_match",
)
BINS = ("0–1", "2–8", "9–15", "16+")


def shuffle(v, replicate):
    require(1 <= replicate <= TRIALS, "replicate")
    index = np.arange(len(v.times))
    for parent, a, b in zip(v.parents, v.offsets[:-1], v.offsets[1:], strict=True):
        if b - a >= 2:
            key = np.random.SeedSequence([SEED, int(parent), replicate])
            rng = np.random.Generator(np.random.PCG64(key))
            index[a:b] = a + rng.permutation(b - a)
    return v._replace(
        flux=v.flux[:, index].copy(order="C"), errors=v.errors[:, index].copy(order="C")
    )


def predictions(raw):
    return [
        Prediction(p, n, c, Peak(*event) if event is not None else None) for p, n, c, event in raw
    ]


def classification(pred, label):
    require(pred.parent == int(label["ParentSamp"]), "wrong reference")
    require(type(pred.visits) is int and pred.visits >= 0 and type(pred.passes) is bool, "fields")
    peak = pred.peak
    present = peak is not None
    require(pred.visits >= 2 or (not present and not pred.passes), "minimum visits")
    match = overlap = False
    delta = None
    if peak is not None:
        require(all(map(math.isfinite, peak)) and peak.first < peak.last, "peak fields")
        require(
            all(peak.first <= v <= peak.last for v in (peak.peak_w1, peak.peak_w2)), "peak dates"
        )
        delta = peak.date - float(label["RefTime"])
        match = abs(delta) <= 90.0
        overlap = all(
            peak.first <= float(label["end" + b]) and peak.last >= float(label["start" + b])
            for b in ("W1", "W2")
        )
    status = (
        present,
        match,
        overlap,
        match and overlap,
        pred.passes,
        pred.passes and present,
        pred.passes and match,
    )
    return dict(delta=delta, visits=pred.visits, **dict(zip(METRICS, status, strict=True)))


def classify(choices, labels):
    return [classification(p, label) for p, label in zip(choices, labels, strict=True)]


def totals(values):
    items = list(values)
    return dict(n=len(items), **{k: sum(int(r[k]) for r in items) for k in METRICS})


def strata(values):
    bins = [0, 2, 9, 16, math.inf]
    return {
        tag: totals(v for v in values if a <= v["visits"] < b)
        for a, b, tag in zip(bins[:-1], bins[1:], BINS, strict=True)
    }


def scores(observed, shuffled, labels):
    require(shuffled, "need shuffle draws")
    natural = classify(predictions(observed), labels)
    trials = [classify(predictions(c), labels) for c in shuffled]
    for rows in trials:
        require(
            all(
                a["visits"] == b["visits"] and a["passing"] == b["passing"]
                for a, b in zip(rows, natural, strict=True)
            ),
            "shuffled gate",
        )
    return dict(
        observed=totals(natural),
        visits=strata(natural),
        trials=[totals(v) for v in trials],
        by_host=[totals(draws) for draws in zip(*trials, strict=True)],
    )
