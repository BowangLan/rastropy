"""Separate losses in the archive, quality filters, visit stacking and fit eligibility."""

from collections import Counter

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_controls import sample
from docs.benchmarks.infrared_survey import check
from examples import infrared_search as app

LABELS = {
    "all": "All exposures",
    "early": "Before the date limit",
    "associated": "Associated with the source",
    "nearest": "Nearest at each time",
    "profile": "NEOWISE quality",
    "clean_flags": "Clean flags in both bands",
    "w1": "W1 photometry and error",
    "w2": "W2 photometry and error",
    "visit": "In visits of at least three exposures",
}
ARMS = ("host", "field")
THRESHOLDS = (0, 2, 4, 8)


def quality(rows, nearest):
    """For explanation, split the single conjunction in the original selection."""
    ok = np.isin(rows["quality"], (b"AA", b"AB", b"BA", b"BB"))
    ok &= (rows["frame"] > 0) & (rows["qi"] > 0)
    ok |= rows["allwise"] != 0
    keep = nearest[ok[nearest]]
    yield "profile", keep
    keep = keep[rows["cc"][keep] == b"00"]
    yield "clean_flags", keep
    for band in ("1", "2"):
        e = rows["e" + band][keep]
        keep = keep[np.isfinite(rows["w" + band][keep]) & (e > 0) & (e <= 0.2)]
        yield "w" + band, keep


def retention(ids, rows, expected):
    """Reproduce the ordered cuts without reading a single candidate."""
    n = len(ids) // 2
    require(n > 0 and ids.tolist() == expected["parents"] and len(ids) == 2 * n, "pairs")
    require(check.arrays(ids, rows) == expected["exposures"], "archive bytes")
    v, m = app.prepare(ids, rows)
    require(check.arrays(*m) == expected["selection"], "exposure decisions")
    require(np.diff(v.offsets).tolist() == expected["lengths"], "visit counts")
    stage = dict(
        all=np.arange(len(rows)),
        early=np.flatnonzero(m.eligible),
        associated=np.flatnonzero(m.associated),
        nearest=m.nearest,
        **dict(quality(rows, m.nearest)),
        visit=np.flatnonzero(m.assignment >= 0),
    )
    require(list(stage) == list(LABELS) and np.array_equal(stage["w2"], m.clean), "step order")
    bins = np.searchsorted(ids, rows["parent"])
    data = {}
    for label, k in stage.items():
        counts = np.bincount(bins[k], minlength=2 * n).reshape(2, n)
        data[label] = {
            name: dict(exposures=int(values.sum()), sources=int(np.count_nonzero(values)))
            for name, values in zip(ARMS, counts, strict=True)
        }
    all_sizes = [
        len(stage[k]) for k in ("all", "early", "associated", "nearest", "w2", "visit")
    ] + [len(v.times)]
    require(all_sizes == expected["sizes"], "selection stages")
    error = {}
    subsets = {}
    for j, key in enumerate(ARMS):
        nearest = rows[m.nearest[(bins[m.nearest] // n) == j]]
        neo = nearest["e2"][(nearest["allwise"] == 0) & np.isfinite(nearest["e2"])]
        require(len(neo) > 0, "finite NEOWISE uncertainty")
        error[key] = dict(n=len(neo), median=float(np.median(neo)))
        length = np.diff(v.offsets)[j * n : (j + 1) * n]
        subsets[key] = {
            str(count): int(np.count_nonzero(length >= count)) for count in (0, 1, 2, 4, 8)
        }
        require(subsets[key]["1"] == data["visit"][key]["sources"], "covered sources")
    return dict(retention=data, errors=error, visits=subsets)


def conditional(records):
    """Require both members to reach each minimum. Never rematch after observing outcomes."""
    for r in records:
        for key in ARMS:
            require(r[key + "_visits"] >= 2 or not r[key + "_flag"], "lead without fit")
    subsets = []
    for minimum in THRESHOLDS:
        paired = [r for r in records if min(r["host_visits"], r["field_visits"]) >= minimum]
        flags = Counter((bool(r["host_flag"]), bool(r["field_flag"])) for r in paired)
        both = flags[True, True]
        subsets.append(
            dict(
                minimum=minimum,
                pairs=len(paired),
                host=both + flags[True, False],
                field=both + flags[False, True],
                both=both,
                host_only=flags[True, False],
                field_only=flags[False, True],
                neither=flags[False, False],
            )
        )
    return subsets


def summarize(data):
    result = retention(*sample.source(), data["inputs"])
    subset = conditional(data["rows"])
    counts = data["stats"]["counts"]
    require(subset[0]["pairs"] == counts["n"] and subset[1]["pairs"] == counts["both_fit"], "pairs")
    for name in ARMS:
        require(counts[name + "_fit"] == result["visits"][name]["2"], "fit eligibility")
        require(subset[0][name] == counts[name + "_flag"], "all leads")
    return dict(**result, subsets=subset)
