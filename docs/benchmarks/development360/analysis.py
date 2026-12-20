"""Per-call wall times and paired intervals for WCS and BASS file jobs."""

import json
from statistics import median

import numpy as np

from docs.benchmarks.development275.schedule import orders, require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development359.analysis import interval, ratios, verdict
from docs.benchmarks.development360.study import (
    BATCH,
    HERE,
    TASKS,
    arms,
    blocks,
    cases,
    expected,
)
from examples.legacy_pixel_scales import SIZES

REVISIONS = {
    "primary": "83350c8515f56a2bde62a45b3cfb39240321be2e",
    "first": "c81383b324a98839e98f6eb3a3b46e5162aae050",
}
RUNS = {"primary": 50571513030, "first": 50570984228}
LABELS = {
    "select": "w.celestial",
    "scales": "utils.proj_plane_pixel_scales(w)",
    "area": "utils.proj_plane_pixel_area(w)",
    "units": "w.proj_plane_pixel_scales()",
    "sky_scales": "utils.proj_plane_pixel_scales(w.celestial)",
    "cached": "tiles[0].celestial",
    "mosaic": "find_optimal_celestial_wcs(prepared)",
    "catalog": "FITS → projected sizes → FITS",
}
PROJECT = "https://github.com/BowangLan/rastropy"


def path(task, campaign="primary"):
    require(campaign in REVISIONS and task in TASKS, "unknown record")
    return HERE / ("" if campaign == "primary" else campaign) / f"{task}.json"


def read(task, campaign="primary"):
    return json.loads(path(task, campaign).read_bytes())


def results(doc):
    task = doc["task"]
    sequence = arms(task)
    alt = sequence[2]
    sample = doc["samples"]
    schedule = orders(sequence, blocks(task))
    require([s["order"] for s in sample] == schedule, "order")
    visits = [doc["warmup"], *(s["arms"] for s in sample)]
    n = len(schedule)
    indexes = np.random.default_rng(3602026).integers(n, size=(10000, n))
    estimates = {}
    for case in cases(task):
        times = {}
        wanted = digest(canonical(doc["gate"][case]))
        for arm in sequence:
            ns = []
            for i, visit in enumerate(visits):
                row = visit[arm][case]
                require(row["output"] == wanted, "output")
                require(row["calls"] == ({} if i else expected(task, case, arm)), "dispatch")
                require(row["count"] == (BATCH[case] if i else 1), "count")
                require(type(row["wall"]) is int and row["wall"] > 0, "clock")
                if i:
                    ns.append(row["wall"] / row["count"])
            times[arm] = np.array(ns)
        control = ratios(times["stock"] / times["control"], indexes)
        stable = control[1] >= 0.95 and control[2] <= 1.05
        stock = ratios(times["stock"] / times["current"], indexes)
        alternative = ratios(times["stock"] / times[alt], indexes)
        estimates[case] = dict(
            times={key: float(median(t)) / 1e6 for key, t in times.items()},
            stock=stock,
            alternative=alternative,
            control=control,
            stable=stable,
            decision=verdict(stock, stable),
            other_decision=verdict(alternative, stable),
        )
    return estimates


def for_chart(m):
    score, low, high = m["stock"]
    times = m["times"]
    return dict(
        stock=times["stock"],
        scoped=times["current"],
        ratio=score if m["stable"] else None,
        low=low,
        high=high,
        stable=m["stable"],
        note={
            "Faster": "",
            "Inconclusive": "No clear gain",
            "Slower": "Slower",
            "Unstable": "Noisy repeat",
        }[m["decision"]],
    )


def comparison(m, key):
    return interval(m[key]) if m["stable"] else "Withheld"


def report():
    print("""# Astropy and Rastropy on image metadata and BASS detectors

[Charts and example](README.md) · [Design and inputs](METHOD.md) · [Parity limits](PROOF.md)

The first two tables report the corrected version. Speedups are medians
of paired wall-time ratios with 95% bootstrap intervals. Each row has an
independent stock process as a noise check. The copies scope and NumPy
formula are separate comparisons to stock. Neither contributes to
Rastropy's speedup. Do not compare absolute times across different hosts.

Prepared calls include one scope entry per batch, normalized by the
number of calls. Projected sizes refer to the plane at the reference
pixel. The M17 planner uses all eight WCS inputs and returns a shape
and projection, with no image resampling. The catalog jobs include
opening a compressed table, cutting rows, measuring and writing FITS.
Imports, network transfer and interpreter startup are outside the clock.""")
    data = {}
    for campaign, revision in REVISIONS.items():
        current = campaign == "primary"
        name = "Corrected import behavior" if current else "Earlier build before the import fix"
        print(f"""
## {name}

[Source]({PROJECT}/commit/{revision}) · [Actions run]({PROJECT}/actions/runs/{RUNS[campaign]})

### Image calls in microseconds

`copies` uses `accelerate_wcs_copies()`. `axes` uses `accelerate_wcs_axes()`.
The two are timed independently. HI4PI includes a velocity axis, so
the scale vector for the full cube combines different physical units.
`w.celestial` selects just the sky axes.

| Data | Call | Astropy | axes | Speedup | Decision | Stock / repeat | copies | Astropy / copies |
|---|---|---:|---:|---:|---|---:|---:|---:|""")
        for task in TASKS:
            if task == "medium":
                print("""
### DR9 BASS file jobs in milliseconds

The array alternative uses NumPy directly on normalized CD matrices.
It omits WCS construction and validation and requires a code change.

| Records | Astropy | axes | Astropy / axes | Decision | Stock / repeat | NumPy | Astropy / NumPy |
|---:|---:|---:|---:|---|---:|---:|---:|""")
            doc = data[campaign, task] = read(task, campaign)
            link = path(task, campaign).relative_to(HERE)
            factor = 1 if task in SIZES else 1000
            for case, m in results(doc).items():
                t = m["times"]
                if task in SIZES:
                    label = f"[{SIZES[task]:,}]({link})"
                else:
                    key = (
                        "2MASS"
                        if case in ("cached", "mosaic")
                        else {"sky": "HI4PI", "map": "HHLI"}[task]
                    )
                    label = f"[{key}]({link}) | `{LABELS[case]}`"
                print(
                    f"| {label} | {t['stock'] * factor:,.3f} | {t['current'] * factor:,.3f} | "
                    f"{comparison(m, 'stock')} | {m['decision']} | {interval(m['control'])} | "
                    f"{t[arms(task)[2]] * factor:,.3f} | {comparison(m, 'alternative')} |"
                )
    print("""
## Cumulative peak RSS in MiB

Peak process memory includes setup, retained outputs and validation.
The alternative uses the copy scope for images and direct NumPy for
tables. An individual method cannot be assigned the full process peak.

| Campaign | Input | CPU | Astropy | Repeat | Alternative | axes |
|---|---|---|---:|---:|---:|---:|""")
    for (campaign, task), doc in data.items():
        visits = [doc["warmup"], *(s["arms"] for s in doc["samples"])]
        values = [
            max(row["rss"] for v in visits for row in v[arm].values()) / 1024 for arm in arms(task)
        ]
        print(
            f"| {campaign} | {task} | {doc['host']['model']} | "
            + " | ".join(f"{v:.1f}" for v in values)
            + " |"
        )
    print("""
All image rows use 24 measured rounds, all file rows 12, after one
unscored warm-up. Each job uses one logical CPU. The 10,000 resamples
keep paired measurements together. A gain needs a median above 1.05×
and an interval wholly above 1×. A loss needs a median below 0.95× and
an interval wholly below 1×. Other differences are inconclusive. If the
entire repeat interval does not fit inside 0.95–1.05× we mark the
comparison unstable and withhold the ratio. These are within-run
intervals and do not measure performance variation across computers.

All arms matched the recorded Astropy outputs across both revisions
and the [separate local run](reference.json). These checks are empirical.
No case here adds a project to the [workflow comparison](../../workflow-timings.md).""")


if __name__ == "__main__":
    report()
