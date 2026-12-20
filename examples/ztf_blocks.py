"""Save Bayesian Blocks edges for each star and filter in the public ZTF sample.

Use the HJD-ordered epochs.csv in docs/benchmarks/keller_sample. Model
magnitude errors as independent Gaussian uncertainties, separately in
each filter. A boundary need not be an eclipse or other physical event.
"""

import argparse
import csv
from collections import defaultdict
from pathlib import Path

import numpy as np
from astropy.stats import bayesian_blocks


def segment(path):
    groups = defaultdict(list)
    with path.open(newline="") as source:
        for row in csv.DictReader(source):
            point = float(row["hjd"]), float(row["mag"]), float(row["magerr"])
            groups[row["name"], row["filtercode"]].append(point)

    for (name, band), points in sorted(groups.items()):
        t, mag, error = np.array(points, dtype=float).T.copy()
        if not (
            np.isfinite([t, mag, error]).all() and np.all(error > 0) and np.all(np.diff(t) > 0)
        ):
            raise ValueError(f"Invalid or unordered observations for {name} {band}")
        edges = bayesian_blocks(t, mag, error, fitness="measures", p0=0.05)
        yield name, band, len(t), edges


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("epochs", type=Path)
    parser.add_argument("output", type=Path, help="New CSV file")
    args = parser.parse_args()
    groups = visits = total = 0
    with args.output.open("x", newline="") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(["name", "filtercode", "edge_hjd"])
        for name, band, n, edges in segment(args.epochs):
            writer.writerows((name, band, float(edge)) for edge in edges)
            groups += 1
            visits += n
            total += len(edges)
    print(f"{visits:,} observations in {groups} light curves, {total:,} boundaries")


if __name__ == "__main__":
    main()
