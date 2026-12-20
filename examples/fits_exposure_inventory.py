"""Read FITS metadata with original Astropy calls or one open per file.

The COS example takes local association files and expects each segment-A
raw exposure beside its association file. It preserves membership order,
including exposures with zero integration time. No FITS data are modified.
"""

import argparse
from pathlib import Path

from astropy.io import fits
from astropy.table import Table


def header_pairs(paths, *, open_once=False):
    """Return independent, editable primary and first-extension headers."""
    result = []
    for path in paths:
        if open_once:
            with fits.open(path) as hdus:
                result.append((hdus[0].header, hdus[1].header))
        else:
            result.append((fits.getheader(path), fits.getheader(path, ext=1)))
    return result


def cos_inventory(associations, *, open_once=False):
    """List COS association, member, integration time, wavelength and FP position."""
    result = []
    for path in associations:
        table = Table.read(path)
        for name, kind in zip(table["MEMNAME"], table["MEMTYPE"], strict=True):
            if kind != "EXP-FP":
                continue
            stem = str(name).lower()
            source = Path(path).with_name(stem + "_rawtag_a.fits")
            if open_once:
                with fits.open(source) as hdus:
                    primary, events = hdus[0].header, hdus[1].header
                    association = primary["ASN_ID"]
                    time = events["EXPTIME"]
                    wavelength = primary["CENWAVE"]
                    position = primary["FPPOS"]
            else:
                association = fits.getheader(source)["ASN_ID"]
                time = fits.getheader(source, ext=1)["EXPTIME"]
                wavelength = fits.getheader(source, ext=0)["CENWAVE"]
                position = fits.getheader(source, ext=0)["FPPOS"]
            result.append((association, stem.upper(), time, wavelength, position))
    return result


def _schema(header):
    columns = [(header[f"TTYPE{i}"], header[f"TFORM{i}"]) for i in range(1, header["TFIELDS"] + 1)]
    return header["NAXIS2"], header["NAXIS1"], columns


def catalog_schemas(paths, *, open_once=False):
    """Get rows, row width and ordered column names and formats without loading rows."""
    result = []
    for path in paths:
        if open_once:
            with fits.open(path) as hdus:
                result.append(_schema(hdus[1].header))
        else:
            result.append(_schema(fits.getheader(path, ext=1)))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("cos", "schema", "pairs"))
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--open-once", action="store_true", help="use fits.open for each file")
    args = parser.parse_args()
    fn = {"cos": cos_inventory, "schema": catalog_schemas, "pairs": header_pairs}[args.task]
    for row in fn(args.files, open_once=args.open_once):
        if args.task == "pairs":
            print(*(len(h) for h in row))
        else:
            print(*row)
