"""Rebuild the resolution comparison, CSV files and offline folded light curves."""

import argparse
import json

import numpy as np
from astropy.timeseries import BoxLeastSquares

from docs.benchmarks import phase_coverage
from docs.benchmarks.bls_resolution import analysis, graphic, later, report, study, verify
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import digest
from docs.benchmarks.eclipse_selection.phases import centered_ranks


def observations(rows, origin):
    if not rows or not any(r["filtercode"] == "zr" for r in rows):
        return None, None, []
    t, y = later.aligned(rows, origin)
    points = [
        [
            int(r["expid"]),
            round(float(r["mjd"]) * 100000),
            round(m * 10000),
            round(float(r["magerr"]) * 10000),
            r["filtercode"][1],
            int(r["catflags"]),
        ]
        for r, m in zip(rows, y, strict=True)
    ]
    return t, y, points


def fold(t, y, r, early):
    """Coordinates are rounded for display only. Determine membership at full precision."""
    c = r["peak"]
    p, h, c0 = c["days"], 0.5 * c["duration"], c["center"]
    if t is None or (not early and r["phase"]["inside"] is None):
        return None
    dt = (t - c0 + p * 0.5) % p - p * 0.5
    mask = np.abs(dt) < h
    if early:
        exact = BoxLeastSquares(t, -y).transit_mask(t, p, 2 * h, c0)
        require(digest(mask) == digest(exact) == r["first"]["mask"], "plotted mask")
        require(int(mask.sum()) == c["in_transit"], "membership count")
    else:
        require(int(mask.sum()) == r["phase"]["inside"], "later membership count")
        require(int(centered_ranks(y)[mask].sum()) == r["phase"]["centered"], "rank sum")
    return dict(
        x=np.rint(dt / p * 1_000_000).astype(int).tolist(), inside=np.flatnonzero(mask).tolist()
    )


def data(result):
    early, late, meta = later.observations()
    stars = []
    for row in result["rows"]:
        name = row["name"]
        origin = row["origin"]
        star = {k: v for k, v in row.items() if k != "methods"}
        for key, sample in (("early", early), ("later", late)):
            rows = sample[name]
            t, y, points = observations(rows, origin)
            if key == "early" or meta[name]["status"] == "eligible":
                require(len(points) == row["n" if key == "early" else "n_later"], "plotted points")
            star[key] = dict(
                points=points,
                folds={q: fold(t, y, r, key == "early") for q, r in row["fits"].items()},
            )
        stars.append(star)
    return dict(
        rows=stars, budget=result["budget"], science=result["science"], minute=analysis.MINUTE
    )


def interactive(result):
    template = (study.HERE / "explorer.html").read_text()
    require(template.count("__DATA__") == 1, "interactive template")
    payload = json.dumps(data(result), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return template.replace("__DATA__", payload.replace("<", r"\u003c"))


def artifacts(result, docs):
    labels = {q: f"{q}× grid" for q in analysis.DENSITIES}
    return {
        "limits.svg": phase_coverage.chart(result["rows"], labels, "2020–23"),
        "limits-mobile.svg": phase_coverage.chart(result["rows"], labels, "2020–23", True),
        "comparison.svg": graphic.chart(result),
        "comparison-mobile.svg": graphic.chart(result, mobile=True),
        "predictions.csv": analysis.predictions(result["rows"]),
        "visits.csv": analysis.visits(result["rows"]),
        "REPORT.md": report.render(result, docs),
        "compare.html": interactive(result),
    }


def publish(*, git=False, refit=False, grids=False, check=False):
    docs = verify.all_records(git=git, refit=refit, grids=grids)
    result = analysis.summarize(docs)
    for name, content in artifacts(result, docs).items():
        path = study.HERE / name
        if check:
            require(path.read_bytes() == content.encode(), f"stale {path.name}")
        else:
            path.write_bytes(content.encode())
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--git", action="store_true", help="verify measurement sources")
    p.add_argument(
        "--refit", action="store_true", help="refit every recorded maximum and undefined fit"
    )
    p.add_argument(
        "--grids", action="store_true", help="also reconstruct every trial and model hash"
    )
    p.add_argument("--check", action="store_true", help="fail on any stale artifact")
    record = publish(**vars(p.parse_args()))
    print(json.dumps({k: v for k, v in record.items() if k != "rows"}, indent=2))
