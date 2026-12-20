"""Write projection-plane scales and areas for DR9 BASS detector records.

Input is survey-ccds-90prime-dr9.fits.gz. The table provides linear
astrometric coefficients. This example constructs two-axis TAN models,
not full optical solutions. Use actual image headers for distorted skies.
"""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.table import Table
from astropy.wcs import WCS, utils

SIZES = {"medium": 1024, "large": 16384, "super": 132312}
CATALOG = "survey-ccds-90prime-dr9.fits.gz"


def records(source, tier):
    """Use nested prefixes of the rows with no survey quality bits set."""
    with fits.open(source, character_as_bytes=True) as images:
        data = images[1].data
        rows = np.flatnonzero(data["ccd_cuts"] == 0)[: SIZES[tier]]
        if len(rows) != SIZES[tier]:
            raise ValueError(f"expected {SIZES[tier]} usable detector records")
        identifiers = Table({k: data[k][rows] for k in ("expnum", "ccdname", "filter")})

        def columns(*names):
            return np.column_stack([data[k][rows] for k in names]).astype(np.float64)

        pixels = columns("crpix1", "crpix2")
        sky = columns("crval1", "crval2")
        cd = columns("cd1_1", "cd1_2", "cd2_1", "cd2_2").reshape(-1, 2, 2)
    return identifiers, pixels, sky, cd


def measure(pixels, sky, cd):
    """Use Astropy's public interfaces and the CD matrix in degrees per pixel."""
    scales = np.empty((len(cd), 2))
    areas = np.empty(len(cd))
    for i in range(len(cd)):
        w = WCS(naxis=2)
        w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        w.wcs.crpix = pixels[i]
        w.wcs.crval = sky[i]
        w.wcs.cd = cd[i]
        scales[i] = utils.proj_plane_pixel_scales(w)
        areas[i] = utils.proj_plane_pixel_area(w)
    return scales, areas


def analyze(source, target, tier, *, method=measure):
    result, pixels, sky, cd = records(source, tier)
    scales, areas = method(pixels, sky, cd)
    for name, values, unit in (
        ("scale_x", scales[:, 0] * 3600, "arcsec"),
        ("scale_y", scales[:, 1] * 3600, "arcsec"),
        ("area", areas * 3600**2, "arcsec2"),
    ):
        result[name] = values
        result[name].unit = unit
    result.write(target, format="fits")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--tier", choices=SIZES, default="medium")
    args = parser.parse_args()
    analyze(args.source, args.target, args.tier)
