"""Advance a FITS catalog of Gaia directions to a new Julian year in TCB."""

import argparse
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.time import Time

BLOCK = 131072
COLUMNS = {
    "SOURCE_ID": ("K", None),
    "RA": ("D", "deg"),
    "DEC": ("D", "deg"),
    "PMRA": ("D", "mas yr-1"),
    "PMDEC": ("D", "mas yr-1"),
}


def julian_year(year):
    return Time(year, format="jyear", scale="tcb")


def catalog(ra, dec, pmra, pmdec, epoch):
    return SkyCoord(ra, dec, pm_ra_cosdec=pmra, pm_dec=pmdec, frame="icrs", obstime=epoch)


def propagate(ra, dec, pmra, pmdec, epoch, target):
    stars = catalog(ra, dec, pmra, pmdec, epoch)
    result = stars.apply_space_motion(new_obstime=target)
    return result.ra, result.dec, True


def validate(hdu):
    """Read the small, explicit schema used by this example."""
    if hdu.header.get("RADESYS") != "ICRS" or hdu.header.get("TIMESYS") != "TCB":
        raise ValueError("expected ICRS coordinates and a TCB reference epoch")
    year = hdu.header.get("REFEPOCH")
    if type(year) not in (int, float) or not np.isfinite(year):
        raise ValueError("expected a Julian year in REFEPOCH")
    for key, (fmt, unit) in COLUMNS.items():
        if key not in hdu.columns.names:
            raise ValueError(f"missing {key}")
        col = hdu.columns[key]
        if (
            col.format != fmt
            or col.unit != unit
            or col.dim
            or col.null is not None
            or col.bscale is not None
            or col.bzero is not None
        ):
            raise ValueError(f"expected an unscaled scalar {fmt} column {key} with unit {unit}")
    if not hdu.header["NAXIS2"]:
        raise ValueError("empty input catalog")
    return julian_year(year)


def chunks(rows):
    for start in range(0, rows, BLOCK):
        yield slice(start, min(start + BLOCK, rows))


def inputs(data, part):
    """Gaia pmra already includes cos(dec). Keep it unchanged."""
    ra, dec, pmra, pmdec = (
        data[key][part].astype(float, copy=True) for key in ("RA", "DEC", "PMRA", "PMDEC")
    )
    if not all(np.isfinite(v).all() for v in (ra, dec, pmra, pmdec)):
        raise ValueError("expected finite coordinates and proper motions")
    return ra << u.deg, dec << u.deg, pmra << (u.mas / u.yr), pmdec << (u.mas / u.yr)


def positions(dest, ids, ra, dec, year):
    cols = [
        fits.Column(name=key, format=fmt, unit=unit, array=values)
        for (key, (fmt, unit)), values in zip(
            list(COLUMNS.items())[:3], (ids, ra, dec), strict=True
        )
    ]
    result = fits.BinTableHDU.from_columns(cols, name="POSITIONS")
    result.header.update(RADESYS="ICRS", TIMESYS="TCB", REFEPOCH=float(year))
    result.writeto(dest)


def advance(path, dest, year=2025.0, correct=propagate):
    """Preserve input order and IDs. The output contains positions only."""
    target = julian_year(year)
    with fits.open(path, memmap=True) as hdus:
        hdu = hdus["GAIA"]
        epoch = validate(hdu)
        ids = hdu.data["SOURCE_ID"].astype(np.int64, copy=True)
        ra, dec = np.empty(len(ids)), np.empty(len(ids))
        for part in chunks(len(ids)):
            a, b, _ = correct(*inputs(hdu.data, part), epoch, target)
            ra[part] = a.to_value(u.deg)
            dec[part] = b.to_value(u.deg)
    positions(dest, ids, ra, dec, year)
    return len(ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--year", type=float, default=2025.0, help="target Julian year in TCB")
    parser.add_argument(
        "--lightkurve",
        action="store_true",
        help="use Lightkurve 2.6.0's no-distance correction for sky overlays",
    )
    args = parser.parse_args()
    correct = propagate
    if args.lightkurve:
        from lightkurve.interact import _correct_with_proper_motion

        correct = _correct_with_proper_motion
    rows = advance(args.input, args.output, args.year, correct)
    print(f"{rows:,} ICRS positions at J{args.year} TCB")


if __name__ == "__main__":
    main()
