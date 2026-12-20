"""Fit irregular NEOWISE visits with the point-measure prior of Necker et al. (2025)."""

import csv
import math
from pathlib import Path

import numpy as np
from astropy.stats import bayesian_blocks


def visits(path, band="W1"):
    """One time, relative flux and formal standard error per group of exposures."""
    index = {"W1": 0, "W2": 1}[band]
    key = band.lower()
    groups = []
    with Path(path).open(newline="", encoding="ascii") as f:
        for row in csv.DictReader(f):
            if not (
                int(row["qual_frame"]) > 0
                and float(row["qi_fact"]) > 0
                and row["cc_flags"][index] == "0"
                and row["ph_qual"][index] == "A"
                and row[key + "mpro"]
                and row[key + "sigmpro"]
            ):
                continue
            t = float(row["mjd"])
            # Flux at magnitude 12 defines one relative flux unit.
            y = 10.0 ** (-0.4 * (float(row[key + "mpro"]) - 12.0))
            s = y * (0.4 * math.log(10.0)) * float(row[key + "sigmpro"])
            if not (s > 0 and all(map(math.isfinite, (t, y, s)))):
                raise ValueError("invalid exposure")
            if not groups or t - groups[-1][-1][0] > 60.0:
                groups.append([])
            elif t < groups[-1][-1][0]:
                raise ValueError("exposures must be sorted by time")
            groups[-1].append((t, y, s))
    if len(groups) < 2:
        raise ValueError("need multiple visits")
    time, flux, sigma = (np.empty(len(groups)) for _ in range(3))
    for i, group in enumerate(groups):
        time[i] = math.fsum(t for t, _, _ in group) / len(group)
        weights = [1.0 / (e * e) for _, _, e in group]
        total = math.fsum(weights)
        flux[i] = math.fsum(w * y for w, (_, y, _) in zip(weights, group, strict=True)) / total
        sigma[i] = 1.0 / math.sqrt(total)
    return time, flux, sigma, tuple(map(len, groups))


def prior(n):
    return 1.32 + 0.577 * math.log10(n)


def fit(path, band="W1", *, blocks=bayesian_blocks):
    t, x, s, _ = visits(path, band)
    return blocks(t, x, s, fitness="measures", ncp_prior=prior(t.size))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Exposures in the example CSV format")
    parser.add_argument("--rust", action="store_true")
    args = parser.parse_args()
    if args.rust:
        from rastropy import capture_dispatch
        from rastropy.stats import bayesian_blocks as fast

        with capture_dispatch() as calls:
            for name in ("W1", "W2"):
                print(name, fit(args.path, name, blocks=fast))
        print(calls)
    else:
        for name in ("W1", "W2"):
            print(name, fit(args.path, name))
