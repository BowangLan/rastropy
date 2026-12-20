"""Paired elapsed and CPU comparisons and all 823 catalog recovery outcomes."""

import csv
import io

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.infrared_survey import convert, signals, study
from docs.benchmarks.infrared_survey.archive import HERE
from docs.benchmarks.record_checks import paired


def speed(doc):
    rounds = doc["rounds"][1:]
    require(len(rounds) == study.ROUNDS and all(not r["warmup"] for r in rounds), "timed rounds")
    data = [{arm: val["timings"] for arm, val in r["values"].items()} for r in rounds]
    stats = {
        api: {field: paired(data, signals.SEED, arms, field) for field in study.CLOCKS}
        for api, arms in study.PAIRS.items()
    }
    memory = {arm: max(r["values"][arm]["kib"] for r in doc["rounds"]) / 1024 for arm in study.ARM}
    phases = {
        arm: {k: float(np.median([r[arm][k] for r in data])) / 1e6 for k in study.TIMINGS}
        for arm in study.ARM
    }
    return dict(stats=stats, phases=phases, mib=memory, rounds=data)


def metrics(doc):
    calculated = signals.classify(signals.predictions(doc["choices"]), convert.labels(HERE))
    scores = doc["scores"]
    expected = scores["observed"]
    require(signals.totals(calculated) == expected, "observed totals")
    finite = [q["delta"] for q in calculated if q["delta"] is not None]
    require(len(finite) == expected["candidates"], "catalog offsets")
    controls = {}
    for metric in signals.METRICS:
        x = [q[metric] for q in scores["trials"]]
        lo, median, hi = np.percentile(x, [2.5, 50, 97.5], method="linear")
        controls[metric] = dict(
            low=float(lo),
            median=float(median),
            high=float(hi),
            extrema=[min(x), max(x)],
            at_least=sum(n >= expected[metric] for n in x),
            counts=x,
        )
    strata = {}
    for key in signals.BINS:
        rows = [
            h
            for r, h in zip(calculated, scores["by_host"], strict=True)
            if signals.strata([r])[key]["n"]
        ]
        totals = scores["visits"][key]
        require(len(rows) == totals["n"], "visit stratum")
        strata[key] = dict(
            **totals,
            shuffled={k: sum(r[k] for r in rows) / signals.TRIALS for k in signals.METRICS},
        )
    lost = sum(not r["passing"] and r["visits"] >= 2 for r in calculated)
    return dict(
        observed=expected,
        controls=controls,
        strata=strata,
        lost=lost,
        offsets=finite,
        early=sum(x < -90 for x in finite),
        late=sum(x > 90 for x in finite),
        median_abs=float(np.median(np.abs(finite))),
        median=float(np.median(finite)),
        no_run=sum(r["visits"] >= 2 and not r["candidates"] for r in calculated),
        too_short=sum(r["visits"] < 2 for r in calculated),
    )


def host_csv(doc):
    buf = io.StringIO()
    dest = csv.writer(buf, lineterminator="\n")
    dest.writerow(
        [
            "parent",
            "name",
            "ra_deg",
            "dec_deg",
            "visits",
            "passing",
            "reference_mjd",
            "first_mjd",
            "last_mjd",
            "peak_w1",
            "peak_w2",
            "detected_mjd",
            "offset_days",
            "score",
            "within_90d",
            "overlaps_both",
            "status",
            "shuffled_candidates",
            "shuffled_matches",
            "shuffles",
        ]
    )
    choices = signals.predictions(doc["choices"])
    for c, r, h in zip(choices, convert.labels(HERE), doc["scores"]["by_host"], strict=True):
        a = signals.classification(c, r)
        status = "too_short" if c.visits < 2 else "no_run"
        if c.peak:
            status = "match" if a["matched"] else "outside"
            p = c.peak
            fields = [*p[:4], p.date, a["delta"], p.score]
        else:
            fields = [None] * 7
        dest.writerow(
            [
                c.parent,
                r["Name"],
                r["RAJ2000"],
                r["DEJ2000"],
                c.visits,
                int(c.passes),
                r["RefTime"],
                *fields,
                int(a["matched"]),
                int(a["overlap"]),
                status,
                h["candidates"],
                h["matched"],
                h["n"],
            ]
        )
    return buf.getvalue()


def timings_csv(doc):
    buf = io.StringIO()
    dest = csv.writer(buf, lineterminator="\n")
    dest.writerow(
        [
            "round",
            "warmup",
            "order",
            "arm",
            "method",
            "rust_calls",
            "peak_kib",
            *(k + "_ns" for k in study.TIMINGS),
        ]
    )
    for row in doc["rounds"]:
        for position, arm in enumerate(row["order"], 1):
            r = row["values"][arm]
            dest.writerow(
                [
                    row["index"],
                    int(row["warmup"]),
                    position,
                    arm,
                    study.ARM[arm],
                    r["rust"],
                    r["kib"],
                    *(r["timings"][k] for k in study.TIMINGS),
                ]
            )
    return buf.getvalue()
