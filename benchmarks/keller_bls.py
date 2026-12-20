"""Injection and known-binary tests of the two Keller et al. (2022) BLS grids."""

import argparse
import csv
import hashlib
import json
import platform
import resource
import sys
import time
from contextlib import nullcontext

import astropy
import numpy as np
from astropy.timeseries import BoxLeastSquares

# P_min, P_max, duration ceiling, injected orbital period (days).
BANDS = {"short": (0.004, 0.01, 0.003, 0.00617), "long": (0.01, 0.1, 0.008, 0.03457)}


def grid(band, baseline):
    """Equation 1, increasing frequency, both limits included when on grid."""
    lo, hi, ceiling, _ = BANDS[band]
    df = 0.0005 / (hi * baseline)
    last = int(np.floor((hi / lo - 1) / 0.0005 * baseline))
    frequencies = 1 / hi + np.arange(last + 1) * df
    frequencies[-1] = min(frequencies[-1], 1 / lo)
    widths = 0.0005 * 10 ** (0.1 * np.arange(1 + int(np.floor(np.log10(ceiling / 0.0005) / 0.1))))
    return 1 / frequencies, widths, df


def inject(band, baseline, seed):
    rng = np.random.default_rng(seed)
    t = np.r_[0.0, np.sort(rng.uniform(0, baseline, 298)), baseline]
    period = BANDS[band][3]
    eclipse = (t + 0.0005 - 0.002) % period < 0.001
    flux = rng.normal(1.0, 0.01, len(t)) - 0.4 * eclipse
    return t, flux, eclipse


def j1637_curve(path):
    """First year of unflagged IRSA ZTF observations at the Table 1 position."""
    with open(path, newline="") as source:
        rows = [row for row in csv.DictReader(source) if int(row["catflags"]) == 0]
    rows.sort(key=lambda row: float(row["hjd"]))
    start = float(rows[0]["hjd"])
    rows = [row for row in rows if float(row["hjd"]) - start <= 365]
    if len({row["expid"] for row in rows}) != len(rows):
        raise ValueError("Ambiguous matches within an exposure")
    t = np.array([float(row["hjd"]) - start for row in rows])
    mag = np.array([float(row["mag"]) for row in rows])
    filters = np.array([row["filtercode"] for row in rows])
    r_median = np.median(mag[filters == "zr"])
    for band in np.unique(filters):
        subset = filters == band
        mag[subset] += r_median - np.median(mag[subset])
    return t, -mag


def run(backend, band, baseline, seed, j1637=None):
    if backend == "rust":
        import rastropy

    if j1637:
        t, flux = j1637_curve(j1637)
        model = BoxLeastSquares(t, flux)
        truth = 0.04270769
        details = dict(source="ZTF J1637+4917", published_days=truth)
    else:
        t, flux, eclipse = inject(band, baseline, seed)
        model = BoxLeastSquares(t, flux, dy=0.01)
        truth = BANDS[band][3]
        details = dict(seed=seed, injected_days=truth, injected_points=int(eclipse.sum()))
    periods, durations, df = grid(band, np.ptp(t))
    scope = rastropy.accelerate_transit_search(workers=1) if backend == "rust" else None
    start_cpu = time.process_time()
    start = time.perf_counter()
    with scope or nullcontext():
        result = model.power(
            periods, durations, objective="likelihood", method="fast", oversample=10
        )
        k = int(np.argmax(result.power))
        mask = model.transit_mask(t, result.period[k], result.duration[k], result.transit_time[k])
    wall = time.perf_counter() - start
    cpu = time.process_time() - start_cpu
    if scope and (scope.accepted, scope.declined, scope.restored) != (1, 0, True):
        raise RuntimeError("Expected one accelerated call and successful restoration")
    if not j1637:
        details["true_in_window"] = int((mask & eclipse).sum())
    offset = abs(1 / result.period[k] - 1 / truth) / df
    return dict(
        backend=backend,
        band=band,
        baseline_days=np.ptp(t),
        **details,
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        platform=platform.platform(),
        observations=len(t),
        periods=len(periods),
        spacing_per_day=df,
        durations_days=durations.tolist(),
        input_sha256=hashlib.sha256(np.stack([t, flux])).hexdigest(),
        objective=result.objective,
        sha256={
            key: hashlib.sha256(arr).hexdigest()
            for key, arr in result.items()
            if key != "objective"
        }
        | {"mask": hashlib.sha256(mask).hexdigest()},
        best_index=k,
        best_days=result.period[k],
        best_duration_days=result.duration[k],
        in_window=int(mask.sum()),
        frequency_error_steps=offset,
        recovered=bool(offset <= 1),
        accepted=scope.accepted if scope else 0,
        workers=scope.last_workers if scope else None,
        wall_seconds=wall,
        cpu_seconds=cpu,
        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=("astropy", "rust"))
    parser.add_argument("band", choices=BANDS)
    parser.add_argument("--baseline", type=float, default=365.0)
    parser.add_argument("--seed", type=int, default=421)
    parser.add_argument("--j1637", help="Use the IRSA CSV for J1637+4917 instead of an injection")
    args = parser.parse_args()
    if args.j1637 and (args.seed != 421 or args.baseline != 365 or args.band != "long"):
        parser.error("J1637 uses the long band and the first year of data without injection")
    if not np.isfinite(args.baseline) or args.baseline <= 0:
        parser.error("baseline must be finite and positive")
    json.dump(
        run(args.backend, args.band, args.baseline, args.seed, args.j1637), sys.stdout, indent=2
    )
    print()


if __name__ == "__main__":
    main()
