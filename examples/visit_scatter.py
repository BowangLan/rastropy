"""Compute per-object scatter from a FITS binary table with objectid and mag."""

import argparse
from pathlib import Path

import numpy as np
from astropy.stats import mad_std, sigma_clipped_stats
from astropy.table import Table


def scatter(visits):
    """Keep each band's object ID and all visit slots, including flagged magnitudes."""
    groups = visits[["objectid", "mag"]].group_by("objectid").groups
    catalog = groups.aggregate(np.std)
    catalog.rename_column("mag", "std")
    catalog["mad_std"] = groups.aggregate(mad_std)["mag"]
    clipped = groups.aggregate(sigma_clipped_stats)["mag"]
    for i, name in enumerate(("mean", "median", "clipped_std")):
        catalog[name] = clipped[:, i]
        catalog[name].unit = clipped.unit
    return catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("visits", type=Path, help="FITS file with one binary table")
    parser.add_argument("--output", type=Path, help="store all groups in a new ECSV file")
    args = parser.parse_args()
    catalog = scatter(Table.read(args.visits, format="fits", memmap=False))
    print(len(catalog), "objects")
    print(catalog[:5])
    if args.output:
        catalog.write(args.output, format="ascii.ecsv", overwrite=False)


if __name__ == "__main__":
    main()
