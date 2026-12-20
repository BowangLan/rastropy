"""Search both short-period grids on an ordered CSV of ZTF detections.

Run with --plan first to count the trial periods without fitting. Inputs should
already have the desired quality, time and positional cuts. A lead is a fit
passing the post-search tests. It still requires independent validation.
"""

import argparse
import csv
import lzma
from contextlib import nullcontext
from pathlib import Path

import numpy as np

from benchmarks.keller_bls import BANDS
from examples import keller_population as bls

FIELDS = ("Source", "expid", "hjd", "mag", "magerr", "filtercode")
SUMMARY = (
    "Source",
    "epochs",
    "origin_hjd",
    "variance_ratio",
    "skew",
    "faint",
    "preselected",
    "status",
    "periods",
    "band",
    "days",
    "center_days",
    "duration_days",
    "depth_mag",
    "power",
    "in_transit",
    "maxima",
    "no_fit",
    "exposure_ids",
)


def read(path, sources=None):
    """Keep IDs as strings. Take time-ordered rows in the supplied observation window."""
    names = set(sources or ())
    result = {}
    opener = lzma.open if Path(path).suffix == ".xz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or not set(FIELDS) <= set(reader.fieldnames):
            raise ValueError(f"expected columns {FIELDS}")
        for row in reader:
            source = row["Source"]
            if not source or not source.isascii() or not source.isdecimal():
                raise ValueError("expected a decimal Gaia Source")
            if not names or source in names:
                result.setdefault(source, []).append(row)
    if not result or names - result.keys():
        raise ValueError("missing source or empty file")
    return result


def series(rows):
    hjd, mag, error = (
        np.array([float(r[k]) for r in rows], dtype=np.float64) for k in ("hjd", "mag", "magerr")
    )
    filters = np.array([r["filtercode"] for r in rows])
    ids = [int(r["expid"]) for r in rows]
    if not (
        len(rows) >= 100
        and len(set(ids)) == len(rows)
        and np.all(np.diff(hjd) > 0)
        and np.isfinite([hjd, mag, error]).all()
        and np.all(error > 0)
        and "zr" in filters
        and set(filters) <= {"zg", "zr", "zi"}
    ):
        raise ValueError("need 100 ordered unique detections with valid g/r/i data and some r")
    ref = np.median(mag[filters == "zr"])
    for band in np.unique(filters):
        sub = filters == band
        mag[sub] += ref - np.median(mag[sub])
    return hjd - hjd[0], -mag, error


def trials(t):
    """Count each grid without allocating it."""
    span = float(t[-1] - t[0])
    return sum(int(np.floor((hi / lo - 1) / 0.0005 * span)) + 1 for lo, hi, *_ in BANDS.values())


def fit_one(name, t, flux, band, api, audit):
    """Only the scope changes between the two public calls."""
    model, periods, widths, _ = bls.prepare(t, flux, band)
    args = model, t, flux, periods, widths
    if audit is not None:
        audit.before(*args)
    scope = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with scope:
        result = bls.peak(model, t, periods, widths)
    r, k, mask = result
    if not np.isfinite(r.power[k]):
        raise ValueError(f"{name} {band} has no finite peak")
    fit = bls.candidate(result)
    fit["maxima"] = int(np.count_nonzero(r.power == r.power[k]))
    fit["no_fit"] = int(np.count_nonzero(np.isneginf(r.power)))
    if audit is not None:
        audit.after(name, band, args, result, scope if api else None)
    return fit, mask


def search(source, rows, *, screen, plan, api, audit):
    t, flux, error = series(rows)
    gates = bls.cuts(flux, error)
    summary = dict(
        Source=source,
        epochs=len(rows),
        origin_hjd=float(rows[0]["hjd"]),
        variance_ratio=gates["variance_ratio"],
        skew=gates["skew"],
        faint=gates["faint"],
        preselected=gates["accepted"],
    )
    if screen and not gates["accepted"]:
        return dict(**summary, status="skipped", periods=0)
    summary["periods"] = trials(t)
    if plan:
        return dict(**summary, status="planned")
    fits = {b: fit_one(source, t, flux, b, api, audit) for b in bls.BANDS}
    band = max(bls.BANDS, key=lambda b: fits[b][0]["power"])
    best, mask = fits[band]
    return dict(
        **summary,
        status="lead" if best["accepted"] else "rejected",
        band=band,
        days=best["days"],
        center_days=best["center"],
        duration_days=best["duration"],
        depth_mag=best["depth"],
        power=best["power"],
        in_transit=best["in_transit"],
        maxima=sum(x["maxima"] for x, _ in fits.values() if x["power"] == best["power"]),
        no_fit=sum(x["no_fit"] for x, _ in fits.values()),
        exposure_ids=" ".join(rows[i]["expid"] for i in np.flatnonzero(mask)),
    )


def run(path, output, *, screen=False, rust=False, sources=None, plan=False, audit=None):
    """Return and write one row per input star, including rejections and skips."""
    if plan and rust:
        raise ValueError("a planning pass does not run either solver")
    api = None
    if rust:
        import rastropy as api
    targets = read(path, sources)
    if Path(output).exists():
        raise FileExistsError(output)
    results = [
        search(source, rows, screen=screen, plan=plan, api=api, audit=audit)
        for source, rows in targets.items()
    ]
    with Path(output).open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, SUMMARY, lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path", type=Path, help="CSV or CSV.xz")
    cli.add_argument("output", type=Path, help="new CSV path")
    cli.add_argument("--source", dest="sources", action="append", help="Gaia ID, repeatable")
    cli.add_argument("--screen", action="store_true", help="apply variability cuts before BLS")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="count periods only")
    mode.add_argument("--rust", action="store_true", help="enable the Rastropy scope")
    args = cli.parse_args()
    result = run(**vars(args))
    selected = sum(r["status"] != "skipped" for r in result)
    print(
        f"{selected}/{len(result)} sources selected, {sum(r['periods'] for r in result):,} periods"
    )
