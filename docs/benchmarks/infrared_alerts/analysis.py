"""Separate changes to the observed lists from calendar-weighted injection recovery."""

import csv
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.infrared_alerts import search as s
from docs.benchmarks.infrared_cadence import windows as w
from docs.benchmarks.infrared_controls import sample, science
from docs.benchmarks.infrared_survey import convert

BASE = Path(__file__).resolve().parent.parent
PAIRS = "6600a4933de374e7a8ade7a9746f92cf54042e54bd40ef3400d3a2931fb9e95b"
NAMES = "1b14acce1815bbb13e0b1e0ae6489ecf12b5bd5ead750c8f661aa09670d81612"
RATES = "8aa70e6ea327bfb35eb31c389a13621498e8c5dff766dbec6eab2a69c48aef7a"
HOSTS = "8e01a6d3a92093945010805ba566dd64996317d92e6f08a8c31a9ea00f613ab8"
DRAWS = 10000
SEED = 7432026
LABELS = ("+25%", "+50%", "+100%", "+4 errors", "+8 errors", "W1 only", "W2 only")


def previous(name, reference):
    p = BASE / name
    require(sha(p) == reference, "comparison " + name)
    with p.open() as src:
        return list(csv.DictReader(src))


def original(v, r):
    """Read the published dates here, separately from all selections and fits."""
    old = previous("infrared_controls/outcomes.csv", PAIRS)
    names = previous("infrared_controls/pairs.csv", NAMES)
    require(sha(sample.LITERATURE / "hosts.csv") == HOSTS, "published dates")
    labels = {int(q["ParentSamp"]): q for q in convert.labels(sample.LITERATURE)}
    n = len(v.parents) // 2
    require(len(old) == len(names) == n == 582, "all pairs")
    entries = []
    for i, prior in enumerate(old):
        p = int(prior["parent"])
        require(
            int(names[i]["parent"]) == p and names[i]["control"] == prior["control"],
            "pair names",
        )
        ref = float(labels[p]["RefTime"])
        require(float(prior["published"]) == ref, "reference date")
        for roster, j in (("host", i), ("field", i + n)):
            q = r.choices[j]
            a = r.alerts[j]
            active = q.peak
            require(
                q.parent == v.parents[j] == int(prior["parent" if j < n else "control"]),
                "pair identities",
            )
            require(q.visits == int(prior[roster + "_visits"]), "visit count")
            require((active is not None) == bool(int(prior[roster + "_flag"])), "prior lead")
            require(
                active is None or (a is None and active.date == float(prior[roster + "_peak"])),
                "original date",
            )
            lead = active if active is not None else a
            date = None if lead is None else lead.date
            shift = None if lead is None else date - ref
            near = shift is not None and abs(shift) <= 90
            require(
                (active is not None and near) == bool(int(prior[roster + "_near"])), "prior matches"
            )
            entries.append(
                dict(
                    sample=roster,
                    parent=p,
                    name=labels[p]["Name"] if roster == "host" else names[i]["name"],
                    source=q.parent,
                    visits=q.visits,
                    fit=int(q.visits >= 2),
                    run=int(active is not None),
                    review=int(a is not None),
                    ref_mjd=ref,
                    alert_mjd=date,
                    offset_days=shift,
                    within_90_days=int(near),
                    score=None if lead is None else lead.score,
                    review_visit=None if a is None else a.visit,
                )
            )
    return entries


def resample(values):
    """Each row of values holds four proportions from one host and field pair."""
    n = len(values)
    require(values.shape == (n, 4) and np.all((values >= 0) & (values <= 1)), "paired outcomes")
    draw = np.random.default_rng(SEED).integers(0, n, (DRAWS, n))
    out = np.empty((DRAWS, 4))
    for i in range(0, DRAWS, 200):
        out[i : i + 200] = values[draw[i : i + 200]].mean(axis=1)
    return np.percentile(out, [2.5, 97.5], axis=0, method="linear").T.tolist()


def counts(group):
    n = len(group)
    extra = sum(p["review"] for p in group)
    fits = sum(p["fit"] for p in group)
    require(0 <= extra <= fits <= n, "eligible alert totals")
    return dict(
        n=n,
        fitted=fits,
        original=sum(p["run"] for p in group),
        original_near=sum(p["run"] * p["within_90_days"] for p in group),
        new=extra,
        new_near=sum(p["review"] * p["within_90_days"] for p in group),
        fraction=extra / n,
        conditional=extra / fits if fits else None,
        per_thousand=1000 * extra / n,
        wilson=science.wilson(extra, n),
    )


def rates(ticks):
    earlier = previous("infrared_cadence/rates.csv", RATES)
    strict = {(int(r["days"]), r["amplitude"]): r for r in earlier if r["group"] == "All sources"}
    n = len(ticks)
    require(
        ticks.shape == (582, 7, 7, 5) and ticks.dtype == np.int64 and np.all(ticks >= 0),
        "calendar totals",
    )
    rows = []
    for j, d in enumerate(s.DAYS):
        span = w.span(d)
        denom = n * span
        require(np.all(ticks[:, j] <= span), "common eligible dates")
        covered = ticks[:, j].sum(axis=-1)
        require(
            np.all(covered == covered[:, [0]]) and np.all(covered <= span), "common eligible dates"
        )
        available = int(covered[:, 0].sum())
        for k, level in enumerate(s.LEVELS):
            r = strict.get((d, level))
            prior = None if r is None else float(r["recovered"])
            if r is not None:
                require(
                    int(r["sources"]) == n and available / denom <= float(r["one"]) + 1e-15,
                    "single visit credit",
                )
                require((available / denom) + float(r["eligible"]) <= 1.0, "disjoint time")
            popul = ticks[:, j, k]
            totals = popul.sum(axis=0).tolist()
            require(sum(totals) == available, "population sum")
            new = totals[s.NEW]
            both = sum(totals[q] for q in (s.NEW, s.OLD))
            rows.append(
                dict(
                    days=d,
                    setting=level,
                    source_count=n,
                    eligible_sources=int(np.sum(covered[:, 0] > 0)),
                    added_sources=int(np.sum(popul[:, s.NEW] > 0)),
                    denominator_ticks=denom,
                    eligible_ticks=available,
                    added_ticks=new,
                    eligible=available / denom,
                    **dict(zip(s.KINDS, [v / denom for v in totals], strict=True)),
                    including_repeats=both / denom,
                    given_eligible=new / available if available else None,
                    two_visit=prior,
                    combined=None if prior is None else prior + new / denom,
                )
            )
    return rows


def summarize(v, r):
    observed = original(v, r)
    groups = [[p for p in observed if p["sample"] == label] for label in ("host", "field")]
    host, field = map(counts, groups)
    rows = rates(r.ticks)
    j, k = s.PRIMARY
    t = r.ticks[:, j, k]
    eligible = t.sum(axis=1) / w.span(s.DAYS[j])
    hit = t[:, s.NEW] / w.span(s.DAYS[j])
    ci = resample(np.column_stack((eligible, hit, *[[q["review"] for q in g] for g in groups])))
    host["interval"], field["interval"] = ci[2:]
    primary = rows[j * len(s.LEVELS) + k]
    require(primary["setting"] == "flux50" and primary["days"] == 90, "primary setting")
    return (
        observed,
        rows,
        dict(
            primary=primary,
            eligibility_interval=ci[0],
            added_interval=ci[1],
            host=host,
            field=field,
            original_fit_count=2 * (host["fitted"] + field["fitted"]),
            injected_fit_count=2 * len(r.calendar.visit) * len(s.LEVELS),
            pairs=len(v.parents) // 2,
        ),
    )
