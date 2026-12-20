"""Combine matching Legacy Surveys DR9 photometry and redshift tables by row."""

import argparse
from pathlib import Path

import numpy as np
from astropy.table import Table, hstack

KEYS = ("RELEASE", "BRICKID", "OBJID")
PHOTO = (
    *KEYS,
    "RA",
    "DEC",
    "FLUX_G",
    "FLUX_R",
    "FLUX_Z",
    "FLUX_W1",
    "FLUX_W2",
    "MW_TRANSMISSION_R",
)
REDSHIFT = (*KEYS, "Z_PHOT_MEAN", "Z_PHOT_MEDIAN", "Z_PHOT_STD", "Z_PHOT_L68", "Z_PHOT_U68")
OUTPUT = (*PHOTO, *REDSHIFT[len(KEYS) :])


def read_catalog(path):
    # Retain DR9's nonstandard FITS units, including nanomaggy, as written.
    return Table.read(
        path, format="fits", memmap=True, character_as_bytes=True, unit_parse_strict="silent"
    )


def columns(table, names):
    return Table([table[name] for name in names], copy=False, meta=table.meta)


def prepare(photo, redshift, *, project):
    """A horizontal stack aligns positions, so check all three ID components first."""
    if len(photo) != len(redshift):
        raise ValueError("different row counts in photometry and photo-z tables")
    for key in KEYS:
        if not np.array_equal(photo[key], redshift[key]):
            raise ValueError(f"catalogs are not row matched on {key}")
    if project:
        return columns(photo, PHOTO), columns(redshift, REDSHIFT)
    return photo, redshift


def combine(tables):
    return hstack(tables, join_type="exact", table_names=["photo", "z"])


def select(joined):
    """Illustrative quality cut. Keep the validated object ID once in the output."""
    keep = (joined["Z_PHOT_MEDIAN"] > 0) & (joined["Z_PHOT_STD"] < 0.1) & (joined["FLUX_R"] > 0)
    labels = [f"{key}_photo" if key in KEYS else key for key in OUTPUT]
    return Table([joined[key][keep] for key in labels], names=OUTPUT, meta=joined.meta, copy=False)


def catalog(photo_path, redshift_path, destination, *, project=False, stack=combine):
    tables = prepare(read_catalog(photo_path), read_catalog(redshift_path), project=project)
    matches = select(stack(tables))
    matches.write(destination, format="fits")
    return matches


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("photo", type=Path, help="DR9 sweep FITS file")
    p.add_argument("redshift", type=Path, help="corresponding 9.1-photo-z FITS file")
    p.add_argument("output", type=Path, help="new FITS file with the selected rows")
    p.add_argument("--project", action="store_true", help="stack only the required 19 fields")
    args = p.parse_args()
    matches = catalog(args.photo, args.redshift, args.output, project=args.project)
    print(f"{len(matches):,} selected objects in {len(matches.columns)} columns")


if __name__ == "__main__":
    main()
