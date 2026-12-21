"""First alerts on observed histories and on simulated first visits.

Every source has equal weight, including those with no measurements.
Decisions for the two baseline policies occupy adjacent columns.
"""

import csv
from dataclasses import dataclass

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.infrared_cadence import windows
from docs.benchmarks.wise_history import audit
from examples import wise_history as app

DATE_SHA = "0497d4e70796d3a3589ee200588c3ad6f259ed08f30140b019863d95f043aa82"
RULES = ("plain", "blocks")
CATEGORIES = ("neither", "lost", "gained", "retained")
N = 582


def lengths(t, days):
    """Exact start times by first visit. Check each interval by event sweep."""
    width = days * windows.TICKS
    lo = windows.FIRST * windows.TICKS
    hi = lo + windows.span(days)
    by_first = [
        max(0, min(hi, x) - max(lo, x - width, t[j - 1] if j else lo)) for j, x in enumerate(t)
    ]
    checked = [0] * len(t)
    missing = 0
    for (a, b), duration in windows.sweep(t, width, lo, hi).items():
        if a == b:
            missing += duration
        else:
            checked[a] += duration
    require(checked == by_first and missing + sum(checked) == hi - lo, "pulse partition")
    return missing, by_first


def categories(first, second):
    """Paired answer index 0..3 in CATEGORIES order."""
    return first.astype(np.int8) + 2 * second.astype(np.int8)


def at_first(v, j, bases, update, addition):
    """Any later affected visits cannot change this decision."""
    if update.alert:
        return False
    return all(
        app.bright(y[j] + dy, s[j], state)
        for y, s, state, dy in zip(v.flux, v.errors, bases, addition, strict=True)
    )


@dataclass(frozen=True)
class Answer:
    # Source by duration counts in 2**-37 days.
    missed: np.ndarray
    short: np.ndarray
    # Source by duration by amplitude by outcome. Includes only eligible time.
    outcomes: np.ndarray
    # Every observed visit by method, including the first two rows per source.
    flags: np.ndarray
    # All field visits by amplitude by method, excluding any pre-existing alerts.
    new: np.ndarray

    def contrast(self, d, level):
        return self.outcomes[:, d, level, 2] - self.outcomes[:, d, level, 1]


def evaluate(v, plain, blocks):
    """Reuse frozen fits on histories ending before the first affected visit."""
    app.check(v)
    field = search.fields(v)
    n = len(field.parents)
    start = int(v.offsets[n])
    additions = search.amounts(field)
    flags = np.zeros((len(v.times), 2), dtype=bool)
    new = np.zeros((len(field.times), len(search.LEVELS), 2), dtype=bool)
    for rule, (bases, updates) in enumerate((plain, blocks)):
        for (i, a, j), state, u in zip(audit.indices(v), bases, updates, strict=True):
            require(u[:3] == (v.parents[i], j - a, v.times[j]), "observation index")
            flags[j, rule] = u.alert
            if i >= n:
                for k, delta in enumerate(additions[i - n]):
                    new[j - start, k, rule] = at_first(v, j, state, u, delta)

    missed = np.zeros((n, len(search.DAYS)), dtype=np.int64)
    short = np.zeros_like(missed)
    outcomes = np.zeros((*short.shape, len(search.LEVELS), 4), dtype=np.int64)
    fate = categories(new[:, :, 0], new[:, :, 1])
    level = np.arange(len(search.LEVELS))
    for i, (a, b) in enumerate(zip(field.offsets[:-1], field.offsets[1:], strict=True)):
        t = windows.ticks(field.times[a:b])
        for d, days in enumerate(search.DAYS):
            missed[i, d], by_first = lengths(t, days)
            short[i, d] = sum(by_first[:2])
            for j, weight in enumerate(by_first[2:], start=a + 2):
                outcomes[i, d, level, fate[j]] += weight
    total = np.array([windows.span(d) for d in search.DAYS], dtype=np.int64)
    require(
        np.array_equal(
            outcomes.sum(axis=-1),
            np.broadcast_to((total - missed - short)[..., None], outcomes.shape[:-1]),
        ),
        "all eligible starts, including missed injections",
    )
    return Answer(missed, short, outcomes, flags, new)


def dates(v):
    """Join by unique source ID. Read reference dates only after deciding all alerts."""
    path = search.HERE / "observed.csv"
    require(sha(path) == DATE_SHA, "fixed catalog dates")
    with path.open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    lookup = {int(row["source"]): row for row in rows}
    require(len(lookup) == len(rows) == len(v.parents) == 2 * N, "paired dates")
    ordered = [lookup[int(s)] for s in v.parents]
    for i, row in enumerate(ordered):
        require(
            row["sample"] == ("host" if i < N else "field")
            and int(row["parent"]) == v.parents[i % N]
            and row["ref_mjd"] == ordered[i % N]["ref_mjd"]
            and int(row["visits"]) == v.offsets[i + 1] - v.offsets[i],
            "paired source metadata",
        )
    return ordered


def observed(v, flags, ref):
    """Count repeated decisions and date matches for each source in its original order."""
    n = len(v.parents)
    time = np.full((n, 2), np.nan)
    count = np.zeros((n, 2), dtype=np.int64)
    first = np.zeros_like(count, dtype=bool)
    any_hit = np.zeros_like(first)
    disagreement = np.zeros((n, 4), dtype=np.int64)
    pair = categories(flags[:, 0], flags[:, 1])
    for i, (a, b) in enumerate(zip(v.offsets[:-1], v.offsets[1:], strict=True)):
        disagreement[i] = np.bincount(pair[a + 2 : b], minlength=4)
        for rule in range(2):
            hits = v.times[a:b][flags[a:b, rule]]
            count[i, rule] = len(hits)
            if len(hits):
                near = np.abs(hits - ref[i]) <= 90
                time[i, rule] = hits[0]
                first[i, rule] = near[0]
                any_hit[i, rule] = np.any(near)
                if any_hit[i, rule] and not first[i, rule]:
                    require(hits[0] < ref[i] - 90, "earlier alert")
    return dict(
        time=time,
        alerts=count,
        sources=count > 0,
        repeats=np.maximum(0, count - 1),
        first=first,
        any=any_hit,
        earlier=any_hit & ~first,
        decisions=disagreement,
    )


def replicates():
    """The single prespecified draw, shared across population comparisons."""
    draw = np.random.default_rng(8132026).integers(0, N, size=(10000, N))
    return np.stack([np.bincount(ids, minlength=N) for ids in draw])


def interval(numerator, denominator, weights, *, scale=100):
    """Ratio of sums, preserving int64 calendar units until the final division."""
    x = np.asarray(numerator, dtype=np.int64)
    y = np.broadcast_to(np.asarray(denominator, dtype=np.int64), x.shape)
    totals = weights @ y
    require((totals > 0).all(), "nonempty denominators")
    values = (weights @ x) / totals * scale
    low, high = np.percentile(values, (2.5, 97.5), method="linear")
    return (float(x.sum() / y.sum() * scale), float(low), float(high))


def pulses(answer, weights):
    """One record per duration and amplitude, with the same 582 field positions."""
    for d, days in enumerate(search.DAYS):
        span = windows.span(days)
        missed, short = answer.missed[:, d], answer.short[:, d]
        eligible = span - missed - short
        for k, key in enumerate(search.LEVELS):
            amounts = answer.outcomes[:, d, k]
            neither, lost, gained, retained = amounts.T
            plain = retained + lost
            blocks = retained + gained
            change = answer.contrast(d, k)
            require(np.array_equal(change, blocks - plain), "paired difference")
            parts = dict(
                no_visit=missed,
                short=short,
                eligible=eligible,
                neither=neither,
                lost=lost,
                gained=gained,
                retained=retained,
                plain=plain,
                blocks=blocks,
                change=change,
            )
            yield dict(
                days=days,
                level=key,
                ticks=span * len(amounts),
                total={name: int(arr.sum()) for name, arr in parts.items()},
                all={name: interval(arr, span, weights) for name, arr in parts.items()},
                observed={
                    name: interval(parts[name], eligible, weights)
                    for name in ("plain", "blocks", "change")
                },
                different=[int(np.count_nonzero(arr)) for arr in (lost, gained)],
            )
