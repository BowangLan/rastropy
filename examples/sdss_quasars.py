"""Select and rank high-redshift DR7 quasars directly from a compressed table.

Run with uv run --locked --no-sync python -m examples.sdss_quasars.
"""

import argparse
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.table import Table as Reference

import rastropy
from benchmarks.fixed_width import sdss_options
from rastropy.table import Table

DR7 = (
    Path(__file__).resolve().parents[1] / "docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz"
)


def sample(reference=False):
    """Return catalog row indices sorted by angular distance, and the measured columns."""
    reader = Reference if reference else Table
    table = reader.read(DR7, **sdss_options(DR7))
    # The DR7 schema supplies degree units. Only plain numeric columns are needed here.
    ra, dec, z = (np.asarray(table[name]) for name in ("ra", "dec", "z"))
    with nullcontext() if reference else rastropy.accelerate_coordinates():
        sky = SkyCoord(ra=ra, dec=dec, unit="deg")
        center = SkyCoord(180.0, 30.0, unit="deg")
        distance = sky.separation(center)
    in_field = distance < 10 * u.deg
    chosen = np.flatnonzero(in_field & (z > 2))
    rows = chosen[np.argsort(distance[chosen].degree, kind="stable")]
    return rows, distance, ra, dec, z


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--astropy", action="store_true", help="Use the original Astropy code")
    rows, distance, ra, dec, z = sample(parser.parse_args().astropy)
    print(f"{len(rows):,} of {len(ra):,} quasars within 10 degrees and above redshift 2")
    print("RA (deg)    Dec (deg)    z       Separation (deg)")
    for idx in rows[:5]:
        print(f"{ra[idx]:10.6f}  {dec[idx]:10.6f}   {z[idx]:.4f}  {distance[idx].degree:.6f}")


if __name__ == "__main__":
    main()
