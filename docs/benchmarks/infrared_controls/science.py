"""Preassigned injections and paired comparisons. No choice of target depends on a fit."""

import math
from collections import Counter

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_controls.catalog import OFFSET
from examples import infrared_search as survey

LEVELS = (4, 8)
BINS = ("0–3", "4–8", "9–15", "16+")


def fields(v):
    """Only the comparison half. Preserve empty series and the per-visit metadata."""
    n = len(v.parents) // 2
    require(n and len(v.parents) == 2 * n, "paired series")
    require(np.array_equal(v.parents[:n] + OFFSET, v.parents[n:]), "paired identifiers")
    a = v.offsets[n]
    return survey.Visits(
        v.parents[n:].copy(),
        v.offsets[n:] - a,
        v.times[a:].copy(),
        v.flux[:, a:].copy(),
        v.errors[:, a:].copy(),
        v.counts[a:].copy(),
    )


def first(parent, n):
    """Zero-based index of a two-visit event with both neighbors observed."""
    if n < 4:
        return None
    return int(np.random.default_rng([4122026, int(parent)]).integers(1, n - 2))


def inject(v, level):
    require(level in LEVELS and np.all(v.parents > OFFSET), "field injection")
    flux = v.flux.copy()
    starts = []
    for name, a, b in zip(v.parents, v.offsets[:-1], v.offsets[1:], strict=True):
        index = first(int(name) - OFFSET, int(b - a))
        starts.append(index)
        if index is None:
            continue
        inc = level * np.median(v.errors[:, a:b], axis=1)
        flux[:, a + index : a + index + 2] += inc[:, None]
    return v._replace(flux=flux), starts


def overlap(span, start):
    """Selected [begin, end) shares at least half the union with [start, start+2)."""
    if span is None or start is None:
        return False
    a, b = span
    common = max(0, min(b, start + 2) - max(a, start))
    return 2 * common >= b - a + 2 - common


def selected(times, p):
    if p.peak is None:
        return None
    a, b = map(int, np.searchsorted(times, [p.peak.first, p.peak.last]))
    require(0 <= a < b < len(times), "peak interval")
    require(times[a] == p.peak.first and times[b] == p.peak.last, "peak boundaries")
    return a, b + 1


def rows(v, clean, choices, trials, labels):
    """Score only after all fits are locked. Calendar dates belong to the host."""
    n = len(fields(v).parents)
    require(len(choices) == len(clean) == 2 * n, "source counts")
    require(set(trials) == set(LEVELS) and all(len(x) == n for x in trials.values()), "trials")
    records = []
    for i in range(n):
        h, c = choices[i], choices[i + n]
        require(c.parent == h.parent + OFFSET, "pair")
        date = float(labels[h.parent]["RefTime"])
        entry = dict(parent=h.parent, control=c.parent, published=date)
        for prefix, p, k in (("host", h, i), ("field", c, i + n)):
            a, b = v.offsets[k : k + 2]
            require(p.parent == v.parents[k] and p.visits == b - a, "row alignment")
            require(int(clean[k]) >= int(v.counts[a:b].sum()), "clean exposure count")
            entry[prefix + "_clean"] = int(clean[k])
            entry[prefix + "_visits"] = p.visits
            entry[prefix + "_fit"] = p.visits >= 2
            entry[prefix + "_flag"] = p.peak is not None
            entry[prefix + "_peak"] = None if p.peak is None else p.peak.date
            entry[prefix + "_near"] = p.peak is not None and abs(p.peak.date - date) <= 90
        start = first(h.parent, c.visits)
        t = v.times[v.offsets[i + n] : v.offsets[i + n + 1]]
        entry.update(
            both_fit=h.visits >= 2 and c.visits >= 2,
            bin=BINS[sum(c.visits >= m for m in (4, 9, 16))],
            start=start,
            attempted=start is not None,
            preexisting=overlap(selected(t, c), start),
        )
        for level in LEVELS:
            p = trials[level][i]
            require((p.parent, p.visits) == (c.parent, c.visits), "injection identity")
            hit = overlap(selected(t, p), start)
            entry[f"flag{level}"] = p.peak is not None
            entry[f"hit{level}"] = hit
            entry[f"new{level}"] = hit and not entry["preexisting"]
        records.append(entry)
    return records


def wilson(yes, n):
    require(0 <= yes <= n and n > 0, "proportion")
    z = 1.959963984540054
    p, d = yes / n, 1 + z * z / n
    center = (p + z * z / (2 * n)) / d
    half = (z / d) * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return [0.0 if not yes else center - half, 1.0 if yes == n else center + half]


def describe(values):
    return dict(
        total=int(values.sum()),
        median=float(np.median(values)),
        minimum=int(np.min(values)),
        maximum=int(np.max(values)),
        mean=float(np.mean(values)),
    )


def totals(records):
    keys = [
        "host_flag",
        "field_flag",
        "host_fit",
        "field_fit",
        "both_fit",
        "host_near",
        "field_near",
        "attempted",
        "preexisting",
        "hit4",
        "new4",
        "hit8",
        "new8",
    ]
    return {"n": len(records), **{k: sum(int(r[k]) for r in records) for k in keys}}


def summarize(records):
    n = len(records)
    require(
        n and [r["parent"] for r in records] == sorted({r["parent"] for r in records}),
        "parent order",
    )
    counts = totals(records)
    strata = {b: totals([r for r in records if r["bin"] == b]) for b in BINS}
    require(sum(t["n"] for t in strata.values()) == n, "visit bins")
    observed = Counter(
        ("both" if r["field_flag"] else "host")
        if r["host_flag"]
        else ("field" if r["field_flag"] else "neither")
        for r in records
    )
    sampling, intervals = {}, {}
    for key in ("visits", "clean"):
        h, c = (np.array([r[k + "_" + key] for r in records]) for k in ("host", "field"))
        sampling[key] = dict(
            host=describe(h),
            field=describe(c),
            signed=describe(h - c),
            absolute=describe(np.abs(h - c)),
        )
    idx = np.random.default_rng(4112026).integers(0, n, size=(10000, n))
    for k in (
        "field_flag",
        "host_flag",
        "difference",
        "preexisting",
        "hit4",
        "hit8",
        "new4",
        "new8",
    ):
        values = np.array(
            [
                int(r["host_flag"]) - int(r["field_flag"]) if k == "difference" else int(r[k])
                for r in records
            ]
        )
        boot = values[idx].mean(axis=1)
        lo, hi = np.percentile(boot, [2.5, 97.5], method="linear")
        intervals[k] = [float(values.mean()), float(lo), float(hi)]
    return dict(
        counts=counts,
        strata=strata,
        intervals=intervals,
        sampling=sampling,
        outcomes={k: observed[k] for k in ("both", "host", "field", "neither")},
        wilson=wilson(counts["field_flag"], n),
    )
