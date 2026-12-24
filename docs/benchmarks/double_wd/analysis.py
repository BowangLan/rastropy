"""Score the recorded searches with the rules in METHOD.md and TIMING.md."""

import csv
import itertools
import lzma
import math
from collections import Counter

import numpy as np

from docs.benchmarks import phase_coverage
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.double_wd import protocol, verify
from docs.benchmarks.eclipse_grid.study import ARMS
from docs.benchmarks.eclipse_update.analysis import evaluate
from docs.benchmarks.record_checks import qualify
from examples import double_wd_search as app

DESIGNS = ("standard", "extended")
SETTINGS = tuple(itertools.product(protocol.YEARS, DESIGNS))
EPOCH = 2_460_676.0 - 2_450_000.0
DAY = 86_400.0
DIVISOR = 20 * 28
RESAMPLES = 7**7


def targets():
    with (protocol.HERE / "targets.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    require([r["name"] for r in rows] == list(protocol.STARS), "target order")
    return [
        dict(
            name=r["name"],
            period=float(r["period_days"]),
            # Keep the published digits when removing the integer part of the date.
            epoch=float(int(r["epoch_bjd_tdb"].split(".")[0]) - 2_450_000)
            + float("0." + r["epoch_bjd_tdb"].split(".")[1]),
            new=r["keller"] == "no",
        )
        for r in rows
    ]


def band_of(period):
    """The two inner edges are shared. No tested period falls on one."""
    return next((k for k, (lo, hi, _) in app.RANGES.items() if lo <= period <= hi), None)


def step(period, span):
    key = band_of(period)
    return None if key is None else app.STEP / (app.RANGES[key][1] * span)


def near(found, truth, df):
    return df is not None and abs(1 / found - 1 / truth) <= df


def equal_maxima(science, design, power):
    names = list(app.RANGES)[: 3 if design == "extended" else 2]
    for key in names:
        band = science["bands"][key]
        if band["peak"]["power"] == power:
            yield from verify.points(band)[:, 1]


def recovery(target, science, design, base_span):
    """The step is fixed by the shorter data set, so longer data get no looser rule."""
    p0 = target["period"]
    peak = science[design]
    limit = app.RANGES["extension" if design == "extended" else "long"][1]
    inside = 0.004 <= p0 <= limit
    df = step(p0, base_span)
    p = peak["period"]
    harmonic = None
    for name, factor in (("half", 0.5), ("double", 2.0)):
        if near(p, p0 * factor, step(p0 * factor, base_span)):
            harmonic = name
    ties = list(equal_maxima(science, design, peak["power"]))
    return dict(
        in_range=inside,
        steps=abs(1 / p - 1 / p0) / df,
        match=inside and near(p, p0, df),
        strict=inside and near(p, p0, step(p0, science["span"])),
        tied=inside and any(near(x, p0, df) for x in ties),
        maxima=len(ties),
        harmonic=harmonic,
    )


def forecast(target, science, design):
    """Signed distance from the published eclipse near 2025 January 1 to the fitted center."""
    peak = science[design]
    cycle = round((EPOCH - target["epoch"]) / target["period"])
    reference = target["epoch"] + cycle * target["period"]
    center = science["first"] + peak["transit_time"]
    p = peak["period"]
    offset = center + round((reference - center) / p) * p - reference
    return dict(offset=offset * DAY, inside=abs(offset) < peak["duration"] / 2)


def later():
    with lzma.open(app.SAMPLE, "rt", newline="") as f:
        rows = [r for r in csv.DictReader(f) if 60310 <= float(r["mjd"]) < 61041]
    result = {}
    for star in protocol.STARS:
        first, t, flux = app.photometry([r for r in rows if r["name"] == star])
        result[star] = first, t, -flux
    require(sum(len(t) for _, t, _ in result.values()) == 1729, "held-out observations")
    return result


def rotation(science, design, held):
    first, t, mag = held
    peak = science[design]
    times = (first - science["first"]) + t
    fit = dict(days=peak["period"], center=peak["transit_time"], duration=peak["duration"])
    phase = evaluate(times, mag, fit)
    limit = phase_coverage.diagnostic(times, fit, dict(phase, supported=False), divisor=DIVISOR)
    passed = False
    if phase["eligible"] and phase["centered"] > 0:
        area, total = map(int, phase["fraction"])
        passed = area * DIVISOR <= total
    require(limit["possible"] or not passed, "possible phase result")
    return dict(
        later=len(t),
        within=phase["inside"],
        contrast=phase["contrast"] if phase["eligible"] else None,
        tail=phase["tail"] if phase["eligible"] else None,
        limit=limit["reason"],
        minimum=limit["floor"],
        passed=passed,
    )


def score(records):
    held = later()
    rows = []
    for i, target in enumerate(targets()):
        pair = {r["science"]["through"]: r["science"] for r in records[2 * i : 2 * i + 2]}
        span = pair[2019]["span"]
        for year, design in SETTINGS:
            s = pair[year]
            require(s["star"] == target["name"], "source order")
            peak = s[design]
            rows.append(
                dict(
                    name=target["name"],
                    new=target["new"],
                    published=target["period"],
                    through=year,
                    range=design,
                    n=s["n"],
                    period=peak["period"],
                    duration=peak["duration"],
                    center=s["first"] + peak["transit_time"],
                    power=peak["power"],
                    **recovery(target, s, design, span),
                    **forecast(target, s, design),
                    **rotation(s, design, held[target["name"]]),
                )
            )
    require(len(rows) == 28, "every forecast")
    return rows


def counts(rows):
    out = {}
    for year, design in SETTINGS:
        group = [r for r in rows if (r["through"], r["range"]) == (year, design)]
        out[year, design] = dict(
            in_range=sum(r["in_range"] for r in group),
            match=sum(r["match"] for r in group),
            new=sum(r["match"] and r["new"] for r in group),
            tied=sum(r["tied"] for r in group),
            strict=sum(r["strict"] for r in group),
            harmonics=dict(Counter(r["harmonic"] for r in group if r["harmonic"])),
            inside=sum(r["inside"] for r in group),
            passed=sum(r["passed"] for r in group),
            possible=sum(r["limit"] == "possible" for r in group),
        )
    return out


def interval(a, b):
    """All ordered choices of seven stars. Empirical inverse CDF at both ends."""
    a, b = (np.asarray(v, dtype=np.float64) for v in (a, b))
    require(a.shape == b.shape == (7,) and min(a.min(), b.min()) > 0, "seven paired costs")
    sums = []
    for v in (a, b):
        total = v
        for _ in range(6):
            total = np.add.outer(total, v).ravel()
        sums.append(total)
    ratios = np.sort(sums[0] / sums[1])
    require(ratios.size == RESAMPLES, "all resamples")
    ends = [float(ratios[math.ceil(q * RESAMPLES) - 1]) for q in (0.025, 0.975)]
    return (float(a.sum() / b.sum()), *ends)


def timing(records):
    out = {}
    for (year, design), clock in itertools.product(SETTINGS, ("cpu_ns", "wall_ns")):
        parts = ("prepare", "short", "long", "extension")[: 4 if design == "extended" else 3]
        chosen = [r for r in records if r["science"]["through"] == year]
        cost = {
            arm: np.array(
                [sum(r["visits"][arm]["costs"][clock][p] for p in parts) / 1e9 for r in chosen]
            )
            for arm in ARMS
        }
        stock = (cost["stock"] + cost["control"]) / 2
        rust = (cost["rust"] + cost["repeat"]) / 2
        ratio = interval(stock, rust)
        checks = dict(
            stock=interval(cost["stock"], cost["control"]),
            rust=interval(cost["rust"], cost["repeat"]),
        )
        out[year, design, clock.removesuffix("_ns")] = dict(
            stock=float(stock.sum()),
            rust=float(rust.sum()),
            stars=[(float(a), float(b)) for a, b in zip(stock, rust, strict=True)],
            ratio=ratio,
            checks=checks,
            decision=qualify(ratio, checks.values()),
        )
    return out


def memory(records):
    return {
        name: max(r["visits"][a]["rss_kib"] for r in records for a in arms) / 1024
        for name, arms in (("stock", ARMS[:2]), ("rust", ARMS[2:]))
    }
