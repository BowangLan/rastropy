"""Plot sky coordinates from a FITS, ECSV or Parquet table using standard Astropy."""

import argparse
from pathlib import Path

from astropy import units as u
from astropy.coordinates import SkyCoord, UnitSphericalRepresentation
from astropy.table import Table
from astropy.wcs import WCS
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--table", type=Path, help="input with right ascension and declination")
    parser.add_argument("--ra", default="objra")
    parser.add_argument("--dec", default="objdec")
    args = parser.parse_args()
    if args.table:
        table = Table.read(args.table)
        sky = SkyCoord(table[args.ra], table[args.dec], unit=u.deg, frame="icrs")
    else:
        # The built-in sample is for trying the drawing code without a download.
        import numpy as np

        rng = np.random.default_rng(353)
        ra, dec = rng.multivariate_normal([17.0, -28.0], [[1.4, 0.55], [0.55, 0.75]], size=65536).T
        sky = SkyCoord(ra, dec, unit=u.deg)
    center = sky.cartesian.mean().represent_as(UnitSphericalRepresentation)
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crpix = [600.5, 400.5]
    w.wcs.crval = [center.lon.deg, center.lat.deg]
    w.wcs.cdelt = [-0.01, 0.01]
    fig = Figure(figsize=(9, 6), dpi=110)
    canvas = FigureCanvasAgg(fig)
    axes = fig.add_subplot(projection=w)
    axes.scatter_coord(
        sky, s=0.5, color="#31578e", linewidth=0, alpha=0.45, label=f"{len(sky):,} positions"
    )
    axes.set_xlabel("Right ascension")
    axes.set_ylabel("Declination")
    axes.legend(loc="best", markerscale=10)
    canvas.print_png(args.output)


if __name__ == "__main__":
    main()
