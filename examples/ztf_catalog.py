"""Compute a per-object variability catalog from a local ZTF DR24 HATS Parquet file."""

import argparse
from pathlib import Path

from rastropy import accelerate_tables
from rastropy.table.lightcurve import read_lightcurves

if __package__:
    from .visit_scatter import scatter
else:
    from visit_scatter import scatter


def catalog(curves):
    """Use the same Astropy reductions as the FITS example on the complete visit table."""
    if not len(curves.ids):
        raise ValueError("no light curves have enough good visits")
    visits = curves.to_table(unit="mag")
    with accelerate_tables(aggregate=True):
        return scatter(visits)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tile", type=Path, help="local HATS Parquet file")
    parser.add_argument("--limit", type=int, help="maximum number of input records before the cut")
    parser.add_argument("--output", type=Path, help="write a new ECSV catalog")
    args = parser.parse_args(argv)
    curves = read_lightcurves(args.tile, limit=args.limit, minimum=20, masked=True)
    if not len(curves.ids):
        parser.error("no light curves have enough good visits")
    result = catalog(curves)
    print(len(result), "objects from", curves.raw_visits, "visits")
    print(len(curves.values), "retained visits including", curves.values.mask.sum(), "masked")
    print(result[:5])
    if args.output:
        result.write(args.output, format="ascii.ecsv", overwrite=False)


if __name__ == "__main__":
    main()
