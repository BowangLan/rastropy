"""Resample 2D exposures on a common grid using Astropy WCS and SciPy.

Usage: register_images.py grid.fits aligned.fits exposure1.fits exposure2.fits ...
The grid file can be one of the exposures. For unmasked images in common
surface-brightness units. This example neither matches PSFs nor conserves
integrated flux per input pixel.
"""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS, utils
from scipy.ndimage import map_coordinates


def register(grid, output, exposures):
    target = fits.getheader(grid)
    projection = WCS(target)
    if projection.pixel_n_dim != 2:
        raise ValueError("expected a two-dimensional reference grid")
    y, x = np.indices((target["NAXIS2"], target["NAXIS1"]), dtype=float)
    with fits.HDUList([fits.PrimaryHDU()]) as stack:
        for index, path in enumerate(exposures, 1):
            data, header = fits.getdata(path, header=True)
            if data.ndim != 2:
                raise ValueError(f"expected a two-dimensional exposure in {path}")
            detector = WCS(header)
            col, row = utils.pixel_to_pixel(projection, detector, x, y)
            aligned = map_coordinates(
                data, [row, col], order=1, output=np.float64, mode="constant", cval=np.nan
            )
            ext = fits.ImageHDU(aligned, header=projection.to_header(), name="SCI")
            ext.header["EXTVER"] = index
            if "BUNIT" in header:
                ext.header["BUNIT"] = header["BUNIT"]
            stack.append(ext)
        stack.writeto(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("grid", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("exposures", type=Path, nargs="+")
    args = parser.parse_args()
    register(args.grid, args.output, args.exposures)
