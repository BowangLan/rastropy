"""Fractions of the entire calendar and of the time eligible for this specific rule."""

import csv
import io

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_cadence import search as s
from docs.benchmarks.infrared_cadence import windows as w

SEED = 4282026
DRAWS = 10_000
LABELS = ("+25% flux", "+50% flux", "+100% flux", "+4 median errors", "+8 median errors")
CATEGORIES = ("none", "one", "all_inside", "eligible")
CALLS = ("no_run", "other", "recovered")


def bootstrap(eligible, recovery):
    """One paired integer draw per source, shared by all settings and contrasts."""
    n = len(eligible)
    require(0 < n <= 582, "source count")
    require(
        eligible.shape == (n, len(w.DAYS)) and recovery.shape == (*eligible.shape, len(LABELS)),
        "shapes",
    )
    scales = np.array(list(map(w.span, w.DAYS)), dtype=np.int64)
    require(
        np.all((eligible >= 0) & (eligible <= scales))
        and np.all((recovery >= 0) & (recovery <= eligible[:, :, None])),
        "subset",
    )
    rng = np.random.default_rng(SEED)
    samples = np.empty((DRAWS, len(scales), 1 + len(LABELS)))
    ticks = np.concatenate((eligible[:, :, None], recovery), axis=-1).reshape(n, -1)
    for start in range(0, DRAWS, 250):
        part = samples[start : start + 250]
        draw = rng.integers(n, size=(len(part), n))
        weights = np.stack([np.bincount(r, minlength=n) for r in draw])
        totals = (weights @ ticks).reshape(part.shape)
        part[:] = totals / (n * scales[:, None])
    effect = samples[:, s.DURATION, s.PRIMARY + 1] - samples[:, s.SHORT, s.PRIMARY + 1]

    def limits(values):
        return np.percentile(values, [2.5, 97.5], axis=0, method="linear")

    return limits(samples), limits(effect)


def strata(v):
    """Classify each original source only once, before accounting for any injection."""
    n = np.diff(v.offsets)
    can_fit = n >= 3
    levels = s.amounts(v)
    error = np.full(len(n), np.nan)
    error[can_fit] = np.max(levels[can_fit, 3] / 4 / levels[can_fit, 2], axis=1)
    require(np.any(can_fit) and np.all(np.isfinite(error[can_fit])), "measured noise")
    cut = float(np.median(error[can_fit]))
    masks = {
        "All sources": np.ones(len(n), dtype=bool),
        "0–3 visits": n <= 3,
        "4–8 visits": (n >= 4) & (n <= 8),
        "9–15 visits": (n >= 9) & (n <= 15),
        "16+ visits": n >= 16,
        "Lower errors": can_fit & (error <= cut),
        "Higher errors": can_fit & (error > cut),
    }
    require(np.all(np.sum(list(masks.values())[1:5], axis=0) == 1), "visit groups")
    require(np.array_equal(masks["Lower errors"] | masks["Higher errors"], can_fit), "noise groups")
    return masks, error, cut


def fractions(c, results, mask, n, label):
    indices = np.flatnonzero(mask)
    size = len(indices)
    require(size > 0, "nonempty group")
    data = c.coverage[indices]
    counts = results[indices]
    total = data.sum(axis=0)
    decisions = counts.sum(axis=0)
    rows = []
    for j, d in enumerate(w.DAYS):
        scale = w.span(d) * size
        eligible = int(total[j, 3])
        require(sum(int(x) for x in total[j]) == scale, "calendar")
        require(np.all(decisions[j].sum(axis=-1) == eligible), "classified start dates")
        row = dict(
            days=d,
            sources=size,
            visits=float(np.median(n[indices])),
            no_dates=int(np.count_nonzero(data[:, j, 3] == 0)),
            **{k: int(x) / scale for k, x in zip(CATEGORIES, total[j], strict=True)},
        )
        row["effects"] = []
        for k, level in enumerate(s.LEVELS):
            recover = int(decisions[j, k, 2])
            row["effects"].append(
                dict(
                    level=level,
                    sources_recovered=int(np.count_nonzero(counts[:, j, k, 2])),
                    conditional=recover / eligible if eligible else None,
                    **{
                        name: int(x) / scale for name, x in zip(CALLS, decisions[j, k], strict=True)
                    },
                )
            )
        rows.append(row)
    return dict(name=label, rows=rows)


def summarize(v, c, results):
    n = np.diff(v.offsets)
    masks, _, cut = strata(v)
    groups = [fractions(c, results, m, n, label) for label, m in masks.items()]
    all_rows = groups[0]["rows"]
    intervals, effect = bootstrap(c.coverage[:, :, 3], results[:, :, :, 2])
    for j, row in enumerate(all_rows):
        row["interval"] = intervals[:, j, 0].tolist()
        for k, item in enumerate(row["effects"]):
            item["interval"] = intervals[:, j, k + 1].tolist()

    def selected(j):
        return all_rows[j]["effects"][s.PRIMARY]["recovered"]

    return dict(
        sources=len(n),
        visits=int(n.sum()),
        no_fit=int((n < 2).sum()),
        too_short=int((n < 3).sum()),
        no_visits=int((n == 0).sum()),
        max_visits=int(n.max()),
        patterns=len(c.patterns),
        fits=len(c.patterns) * 2 * len(s.LEVELS),
        cut=cut,
        groups=groups,
        noise_visits={
            label: [int((m & other).sum()) for other in list(masks.values())[1:5]]
            for label, m in list(masks.items())[5:]
        },
        contrast=selected(s.DURATION) - selected(s.SHORT),
        contrast_interval=effect.tolist(),
    )


def csv_text(rows):
    f = io.StringIO()
    out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    return f.getvalue()


def summary_csv(summary):
    data = []
    for group in summary["groups"]:
        for row in group["rows"]:
            for item in row["effects"]:
                values = dict(
                    group=group["name"],
                    days=row["days"],
                    amplitude=item["level"],
                    sources=row["sources"],
                    median_visits=row["visits"],
                    sources_without_eligible_date=row["no_dates"],
                    sources_with_recovery=item["sources_recovered"],
                )
                for k in CATEGORIES:
                    values[k] = row[k]
                for k in (*CALLS, "conditional"):
                    values[k] = item[k]
                for source, key in ((row, "eligible"), (item, "recovered")):
                    values[key + "_low"], values[key + "_high"] = source.get(
                        "interval", (None, None)
                    )
                data.append(values)
    return csv_text(data)


def table(v, c, results):
    """Integer numerators support exact comparisons without rounding percentages."""
    rows = []
    masks, noise, _ = strata(v)
    for i, parent in enumerate(v.parents.tolist()):
        for j, d in enumerate(w.DAYS):
            row = dict(
                field=parent,
                visits=int(v.offsets[i + 1] - v.offsets[i]),
                relative_error=float(noise[i]) if np.isfinite(noise[i]) else None,
                error_group=next(
                    (k for k in ("Lower errors", "Higher errors") if masks[k][i]), None
                ),
                days=d,
                calendar_ticks=w.span(d),
            )
            row.update(
                {k + "_ticks": int(x) for k, x in zip(CATEGORIES, c.coverage[i, j], strict=True)}
            )
            for k, label in enumerate(s.LEVELS):
                for outcome, x in zip(CALLS, results[i, j, k], strict=True):
                    row[label + "_" + outcome + "_ticks"] = int(x)
            rows.append(row)
    return csv_text(rows)
