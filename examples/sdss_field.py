"""Rank existing SkyCoord targets by separation in a field of the DR7 catalog."""

import argparse
import hashlib
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import SkyCoord

import rastropy

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz"
DIGEST = "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db"


def rank(targets, center, reference=False):
    """For a caller that has received individual SkyCoord objects."""
    with nullcontext() if reference else rastropy.accelerate_coordinates():
        merged = SkyCoord(targets)
        distance = merged.separation(center)
        return np.argsort(distance.degree, kind="stable"), distance


def main(reference):
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Expected the original SDSS DR7 quasar table")
    names, ra, dec = np.loadtxt(SOURCE, skiprows=80, usecols=(0, 1, 2), dtype=str, unpack=True)
    coordinates = SkyCoord(ra.astype(float), dec.astype(float), unit="deg")
    center = SkyCoord(180, 30, unit="deg")
    within = coordinates.separation(center) < 10 * u.deg
    # Model incoming target objects. Keep already-vectorized catalogs together
    # in real code when no individual objects are needed.
    targets = list(coordinates[within])
    order, distance = rank(targets, center, reference)
    print(f"{len(targets):,} of {len(names):,} targets within 10 degrees")
    ids = names[within]
    for i in order[:5]:
        print(f"SDSS J{ids[i]}  {distance[i].degree:.6f} deg")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--astropy", action="store_true", help="Use the original constructor")
    main(parser.parse_args().astropy)
