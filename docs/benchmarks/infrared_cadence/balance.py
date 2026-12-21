"""Exploratory comparison with a common distribution of the number of retained visits."""

from fractions import Fraction

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_cadence import analysis, search, windows

NAMES = ("Lower errors", "Higher errors")


def by_count(n, groups, eligible, found, span):
    """Give each group min(n_low, n_high) mass at every shared visit count."""
    require(n.shape == eligible.shape == found.shape and span > 0, "source axis")
    require(len(groups) == 2 and all(mask.shape == n.shape for mask in groups), "two groups")
    require(not np.any(groups[0] & groups[1]), "overlapping sources")
    require(np.all((0 <= found) & (found <= eligible) & (eligible <= span)), "nested outcomes")
    rows = []
    sums = [[Fraction(0), Fraction(0)] for _ in groups]
    total = 0
    support = [0, 0]
    for count in sorted(set(map(int, n[groups[0] | groups[1]]))):
        masks = [(n == count) & g for g in groups]
        sizes = [int(m.sum()) for m in masks]
        weight = min(sizes)
        total += weight
        row = dict(visits=count, weight=weight)
        for j, (size, mask) in enumerate(zip(sizes, masks, strict=True)):
            prefix = ("lower", "higher")[j]
            row[prefix + "_n"] = size
            if weight:
                support[j] += size
            for k, (label, times) in enumerate(zip(("eligible", "recovered"), (eligible, found))):
                value = sum(map(int, times[mask]))
                row[prefix + "_" + label + "_ticks"] = value
                if weight:
                    sums[j][k] += Fraction(weight * value, size * span)
        rows.append(row)
    require(total > 0, "no shared visit counts")
    gap = sums[0][1] - sums[1][1]
    # Small shared strata can dominate the comparison. Quantify the effect
    # of dropping each shared count once, renormalizing all remaining mass.
    for row in rows:
        weight = row["weight"]
        row["difference_without"] = None
        if 0 < weight < total:
            rates = [
                Fraction(row[k + "_recovered_ticks"], row[k + "_n"] * span)
                for k in ("lower", "higher")
            ]
            row["difference_without"] = float(
                (gap - weight * (rates[0] - rates[1])) / (total - weight)
            )
    rates = []
    for j, (cover, hit) in enumerate(sums):
        rates.append(
            dict(
                name=NAMES[j],
                contributors=support[j],
                eligible=float(cover / total),
                recovered=float(hit / total),
                conditional=float(hit / cover) if cover else None,
            )
        )
    return dict(
        weight=total,
        shared=sum(r["weight"] > 0 for r in rows),
        rows=rows,
        groups=rates,
        difference=float(gap / total),
    )


def observed(v, result):
    n = np.diff(v.offsets)
    masks, _, _ = analysis.strata(v)
    j = search.DURATION
    return by_count(
        n,
        tuple(masks[k] for k in NAMES),
        result.calendar.coverage[:, j, 3],
        result.outcomes[:, j, search.PRIMARY, 2],
        windows.span(windows.DAYS[j]),
    )


def display(v, result):
    """Use the same weights for all amplitudes and durations in the explorer."""
    sizes = np.diff(v.offsets)
    masks = analysis.strata(v)[0]
    groups = tuple(masks[k] for k in NAMES)
    values = []
    for j, days in enumerate(windows.DAYS):
        row = []
        for k in range(len(search.LEVELS)):
            record = by_count(
                sizes,
                groups,
                result.calendar.coverage[:, j, 3],
                result.outcomes[:, j, k, 2],
                windows.span(days),
            )
            drops = [r["difference_without"] for r in record["rows"] if r["weight"]]
            row.append(dict(rates=[g["recovered"] for g in record["groups"]], drops=drops))
        values.append(row)
    primary = observed(v, result)
    keys = ("visits", "lower_n", "higher_n", "weight")
    return dict(
        rows=[[r[k] for k in keys] for r in primary["rows"] if r["weight"]],
        weight=primary["weight"],
        values=values,
        support=[g["contributors"] for g in primary["groups"]],
    )
