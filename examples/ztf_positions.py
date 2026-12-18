"""Collect observed ZTF angle pairs, transform to Galactic and print value hashes."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from astropy import units as u
from astropy.coordinates import SkyCoord


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="ZTF DR24 Npix 558 Parquet file")
    parser.add_argument("--rows", type=int, default=16_384)
    parser.add_argument("--array", action="store_true", help="keep the input columns together")
    args = parser.parse_args()
    with pq.ParquetFile(args.path) as source:
        if not 1 <= args.rows <= source.metadata.num_rows:
            parser.error("requested row count is outside the catalog")
        batch = next(
            source.iter_batches(
                batch_size=args.rows, columns=["objra", "objdec"], use_threads=False
            )
        )
    data = np.column_stack([field.to_numpy() for field in batch.columns])
    degrees = u.Quantity(data, u.deg)
    if args.array:
        radians = degrees.to(u.rad)
    else:
        points = list(degrees)
        radians = u.Quantity(points, unit=u.rad)
    sky = SkyCoord(radians[:, 0], radians[:, 1], frame="icrs").galactic
    print(len(sky), "positions")
    for name, column in (("radians", radians.value), ("l", sky.l.deg), ("b", sky.b.deg)):
        print(name, hashlib.sha256(column.tobytes()).hexdigest())


if __name__ == "__main__":
    main()
