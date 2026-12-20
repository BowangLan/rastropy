"""Write Earth-fixed positions from the geographic fields of Fermi LAT FT2 files."""

import argparse
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import EarthLocation
from astropy.io import fits
from astropy.table import Table

FIELDS = {"START": "s", "STOP": "s", "LON_GEO": "deg", "LAT_GEO": "deg", "RAD_GEO": "m"}
LABELS = (
    "TELESCOP",
    "INSTRUME",
    "TIMESYS",
    "TIMEUNIT",
    "MJDREFI",
    "MJDREFF",
    "TIMEREF",
    "TIMEZERO",
    "TASSIGN",
)


def read_tracks(paths):
    """Keep every interval, including gaps between observing periods."""
    meta = None
    parts = {key: [] for key in FIELDS}
    last = -np.inf
    for path in paths:
        with fits.open(path, memmap=True) as hdus:
            hdu = hdus["SC_DATA"]
            info = {key: hdu.header[key] for key in LABELS}
            if meta is not None and meta != info:
                raise ValueError("inconsistent mission or time reference")
            meta = info
            if info["TIMEUNIT"] != "s" or info["INSTRUME"] != "LAT":
                raise ValueError("expected Fermi LAT spacecraft times in seconds")
            for key, unit in FIELDS.items():
                if hdu.columns[key].unit != unit:
                    raise ValueError(f"expected {key} in {unit}")
                # Promote the stored angular float32 values to native float64
                # for both implementations. Own the data after closing the file.
                values = hdu.data[key].astype(np.float64, copy=True)
                if values.ndim != 1 or not values.size or not np.isfinite(values).all():
                    raise ValueError(f"empty, nonfinite or nonscalar {key}")
                parts[key].append(values)
            start = parts["START"][-1]
            stop = parts["STOP"][-1]
            if start[0] < last or (start >= stop).any() or (start[1:] < stop[:-1]).any():
                raise ValueError("intervals must be positive, ordered and disjoint")
            last = stop[-1]
    if meta is None:
        raise ValueError("at least one spacecraft file is required")
    columns = [v[0] if len(v) == 1 else np.concatenate(v) for v in parts.values()]
    return meta, columns


def locate(lon, lat, height):
    """Interpret degrees and metres on the WGS84 ellipsoid."""
    return EarthLocation.from_geodetic(lon, lat, height, ellipsoid="WGS84")


def track(paths, destination, *, convert=locate):
    """Convert the fields at each START. SC_POSITION has a different frame."""
    info, (start, stop, lon, lat, height) = read_tracks(paths)
    locations = convert(lon, lat, height)
    info.update(FRAME="ECEF", DATUM="WGS84", SAMPLE="START")
    out = Table(
        [start << u.s, stop << u.s, locations.x, locations.y, locations.z],
        names=["START", "STOP", "X", "Y", "Z"],
        meta=info,
        copy=False,
    )
    out.write(destination, format="fits")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", nargs="+", type=Path, help="Fermi LAT spacecraft FITS files in order")
    p.add_argument("-o", "--output", required=True, type=Path, help="new FITS table")
    args = p.parse_args()
    result = track(args.inputs, args.output)
    print(f"{len(result):,} WGS84 positions in metres")


if __name__ == "__main__":
    main()
