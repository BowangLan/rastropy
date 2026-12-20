"""Find ZTF objects within two degrees of an ICRS position and save a FITS catalog."""

import argparse
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.table import QTable

COLUMNS = ("objectid", "objra", "objdec")
SIZES = {"medium": 16_384, "large": 131_072, "super": 899_259}


def read_columns(path, rows, *, array=False):
    import pyarrow.parquet as pq

    with pq.ParquetFile(path) as source:
        if not 1 <= rows <= source.metadata.num_rows:
            raise ValueError("requested row count is outside the catalog")
        batch = next(source.iter_batches(batch_size=rows, columns=list(COLUMNS), use_threads=False))
    if batch.num_rows != rows:
        raise ValueError("incomplete Parquet batch")
    ids, ra, dec = (batch.column(name) for name in COLUMNS)
    if array:
        # Arrow stores float32. to_pylist() makes Python float values, so
        # request the same precision explicitly when keeping arrays.
        return ids.to_numpy(), ra.to_numpy().astype(np.float64), dec.to_numpy().astype(np.float64)
    return ids.to_numpy(), ra.to_pylist(), dec.to_pylist()


def positions(ra, dec):
    return SkyCoord(ra, dec, unit="deg", frame="icrs")


def cone_search(path, destination, rows, *, array=False, build=positions):
    ids, ra, dec = read_columns(path, rows, array=array)
    sky = build(ra, dec)
    center = SkyCoord(17.0, -28.0, unit="deg", frame="icrs")
    radius = sky.separation(center)
    keep = radius <= 2 * u.deg
    matches = QTable(
        dict(objectid=ids[keep], ra=sky.ra[keep], dec=sky.dec[keep], radius=radius[keep])
    )
    matches.write(destination, format="fits")
    return matches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path, help="ZTF DR24 Npix 558 Parquet file")
    parser.add_argument("output", type=Path, help="new FITS file for the matching objects")
    parser.add_argument("--size", choices=SIZES, default="medium")
    parser.add_argument("--array", action="store_true", help="keep positions in NumPy arrays")
    opts = parser.parse_args()
    rows = SIZES[opts.size]
    matches = cone_search(opts.catalog, opts.output, rows, array=opts.array)
    print(f"{len(matches):,} of {rows:,} objects within 2 degrees")


if __name__ == "__main__":
    main()
