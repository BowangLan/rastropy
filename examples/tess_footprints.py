"""Write the sky corners of the science and error images in TESS FFIs."""

from astropy.io import fits
from astropy.table import Table
from astropy.wcs import WCS


def export(paths, output):
    rows = []
    for path in paths:
        with fits.open(path, memmap=True) as hdus:
            for ext in (1, 2):
                header = hdus[ext].header
                wcs = WCS(header, fobj=hdus)
                for i, (ra, dec) in enumerate(wcs.calc_footprint(center=False)):
                    rows.append((path.name, ext, header["DATE-OBS"], i, ra, dec))
    table = Table(rows=rows, names=["file", "hdu", "observed", "corner", "ra", "dec"])
    table["ra"].unit = table["dec"].unit = "deg"
    table.write(output, format="ascii.ecsv")
    return table


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    from rastropy import accelerate_wcs_headers

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args()
    with accelerate_wcs_headers():
        export(args.images, args.output)
