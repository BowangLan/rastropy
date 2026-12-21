"""Render both accessible SVGs, the three aligned forecasts and the underlying data."""

import argparse
import json

import numpy as np

from docs.benchmarks import phase_coverage
from docs.benchmarks.bls_resolution import later
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_budget.study import table
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.eclipse_selection.phases import centered_ranks
from docs.benchmarks.eclipse_update import analysis, graphic, report, sample, study, verify


def points(row, records):
    """Keep exact membership and exact exposure IDs even when the plot is rounded."""
    t, y = later.aligned(records, row["origin"])
    data = [
        [
            r["expid"],
            round(float(r["mjd"]) * 100000),
            round(v * 10000),
            round(float(r["magerr"]) * 10000),
            r["filtercode"][1],
            int(r["catflags"]),
        ]
        for r, v in zip(records, y, strict=True)
    ]
    require(len(data) == row["evaluation"], "evaluation size")
    ranks = centered_ranks(y)
    plots = {}
    for key in analysis.METHODS:
        record = row["fits"][key]
        observed = record["phase"]
        c = record["peak"]
        half = 0.5 * c["days"]
        offset = (t - c["center"] + half) % c["days"] - half
        ids = np.abs(offset) < c["duration"] * 0.5
        if observed["inside"] is not None:
            require(
                int(ids.sum()) == observed["inside"] and digest(ids) == observed["mask"],
                "plot mask",
            )
            require(int(ranks[ids].sum()) == observed["centered"], "plotted ranks")
            inside = np.flatnonzero(ids).tolist()
        else:
            inside = None
        plots[key] = dict(
            x=np.rint(1_000_000 * offset / c["days"]).astype(int).tolist(), inside=inside
        )
    return dict(**row, points=data, plots=plots, delta=float(analysis.difference(row, *study.FITS)))


def interactive(results):
    held = sample.observations()[-1]
    rows = [points(row, held[row["name"]]) for row in results["rows"]]
    require(len(rows) == 33 and sum(len(s["points"]) for s in rows) == 9656, "inventory")
    methods = {}
    for clock in analysis.CLOCKS:
        timing = results["costs"][clock]
        methods[clock] = dict(
            times=timing["median"],
            label=graphic.speed(timing),
            checks=timing["checks"],
            status=timing["decision"],
        )
    data = dict(
        rows=rows, counts=results["counts"], costs=methods, comparisons=results["contrasts"]
    )
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    page = (study.HERE / "explorer.html").read_text()
    require(page.count("__DATA__") == 1, "template")
    return page.replace("__DATA__", payload.replace("<", r"\u003c"))


def artifacts(results, doc):
    fits = table(doc["outcome"]["rows"], study.app.OUTPUT)
    require(digest(fits) == doc["outcome"]["file"], "fits CSV")
    labels = {k: k.title() for k in analysis.METHODS}
    return {
        "limits.svg": phase_coverage.chart(results["rows"], labels, "2024–25"),
        "limits-mobile.svg": phase_coverage.chart(results["rows"], labels, "2024–25", True),
        "comparison.svg": graphic.chart(results),
        "comparison-mobile.svg": graphic.chart(results, mobile=True),
        "predictions.csv": analysis.predictions(results["rows"]),
        "visits.csv": analysis.visits(doc),
        "fits.csv": fits.decode("ascii"),
        "REPORT.md": report.render(results, doc),
        "compare.html": interactive(results),
    }


def publish(*, check=False, git=False, full=False):
    doc = verify.read(git=git, full=full)
    results = analysis.summarize(doc)
    for name, s in artifacts(results, doc).items():
        path = study.HERE / name
        if check:
            require(path.read_bytes() == s.encode(), f"stale {path.name}")
        else:
            path.write_bytes(s.encode())
    print(results["contrasts"][0])
    for clock in analysis.CLOCKS:
        print(clock, graphic.speed(results["costs"][clock]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--git", action="store_true")
    p.add_argument("--full", action="store_true")
    publish(**vars(p.parse_args()))
