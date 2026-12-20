"""Read a FITS table and write a one-degree map of rows with valid sky positions.

Every retained row counts once. Do no calibration, source identification,
exposure correction, completeness weighting or date filtering.
"""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.table import Table


def counts(table, ra="RA", dec="DEC"):
    """Count unmasked finite positions in [0, 360) by [-90, 90] degrees."""
    x, y = table[ra], table[dec]
    if x.ndim != 1 or y.ndim != 1 or x.dtype.kind != "f" or y.dtype.kind != "f":
        raise ValueError("Use scalar floating-point longitudes and latitudes in degrees")
    lon = np.asarray(x)
    lat = np.asarray(y)
    good = (
        ~np.ma.getmaskarray(x)
        & ~np.ma.getmaskarray(y)
        & (lon >= 0)
        & (lon < 360)
        & (lat >= -90)
        & (lat <= 90)
    )
    i = 359 - lon[good].astype(np.int64)
    j = np.minimum(np.floor(lat[good]).astype(np.int64) + 90, 179)
    return np.bincount(j * 360 + i, minlength=180 * 360).reshape(180, 360)


def write_map(table, path, ra="RA", dec="DEC"):
    """Keep north up and east to the left. Refuse to overwrite a file."""
    image = counts(table, ra, dec)
    hdu = fits.PrimaryHDU(image.astype(np.int64, copy=False))
    hdu.header.update(
        EXTNAME="COUNTS",
        BUNIT="count",
        CTYPE1="RA---CAR",
        CTYPE2="DEC--CAR",
        CUNIT1="deg",
        CUNIT2="deg",
        CRPIX1=180.5,
        CRPIX2=90.5,
        CRVAL1=180.0,
        CRVAL2=0.0,
        CDELT1=-1.0,
        CDELT2=1.0,
    )
    hdu.writeto(path)
    return int(image.sum())


def read_table(path, hdu=None):
    """Leave format detection and the default missing-value policy enabled."""
    if hdu is None:
        return Table.read(path)
    return Table.read(path, hdu=hdu)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--hdu", help="name or positive table extension number")
    parser.add_argument("--ra", default="RA", help="longitude column in degrees")
    parser.add_argument("--dec", default="DEC", help="latitude column in degrees")
    args = parser.parse_args()
    key = args.hdu
    if key is not None and key.isdecimal():
        key = int(key)
    table = read_table(args.catalog, key)
    used = write_map(table, args.output, args.ra, args.dec)
    print(f"{used:,} of {len(table):,} rows mapped")
