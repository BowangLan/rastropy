"""Write one primary FITS sky map per redshift bin from an SDSS quasar catalog.

Run with ordinary Python or with rastropy --scope fits-header-edits.
Use the DR12Q superset, DR16Q superset or DR16Q main catalog. All maps
count catalog rows. No quality cuts, completeness weights or deduplication.
"""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits

BINS = 20


def sky_counts(rows):
    """One degree CAR cells. Longitudes decrease from left to right."""
    ra, dec, z = (rows[name] for name in ("RA", "DEC", "Z_PIPE"))
    valid = (ra >= 0) & (ra < 360) & (dec >= -90) & (dec <= 90) & (z >= 0) & (z < 5)
    x = 359 - ra[valid].astype(np.int64)
    y = np.minimum(np.floor(dec[valid]).astype(np.int64) + 90, 179)
    b = (z[valid].astype(np.float64) * 4).astype(np.int64)
    return (
        np.bincount((b * 180 + y) * 360 + x, minlength=BINS * 180 * 360)
        .reshape(BINS, 180, 360)
        .astype(np.int32)
    )


def product(image, template, index):
    # Let Astropy replace the table structure with the actual image dimensions.
    hdu = fits.PrimaryHDU(image, header=template)
    hdu.header.update(
        EXTNAME="COUNTS",
        BUNIT="count",
        ZMIN=index / 4,
        ZMAX=(index + 1) / 4,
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
    return hdu


def write_maps(path, directory):
    """Read the catalog once. Refuse to overwrite a previous result."""
    directory.mkdir()
    with fits.open(path, memmap=True) as hdus:
        table = hdus[1]
        maps = sky_counts(table.data)
        for i, image in enumerate(maps):
            hdu = product(image, table.header, i)
            hdu.writeto(directory / f"z{i:02}.fits")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write_maps(args.catalog, args.output)
