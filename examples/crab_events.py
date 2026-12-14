"""Select events near the Crab Nebula from four public H.E.S.S. FITS files."""

import argparse
import hashlib
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import SkyCoord
from astropy.table import Table

import rastropy

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "docs/data-discovery/gammapy-input146/data/hess-dl3-dr1/data"


def select(events, target, radius, reference=False):
    """Work directly on the FITS columns, preserving their units and names."""
    with nullcontext() if reference else rastropy.accelerate_coordinates():
        sky = SkyCoord.guess_from_table(events, frame="icrs")
        return sky.separation(target) < radius


def main(reference):
    paths = sorted(FILES.glob("hess_dl3_dr1_obs_id_*.fits.gz"))
    if len(paths) != 4:
        raise FileNotFoundError(f"Expected the four Crab observations under {FILES}")
    target = SkyCoord(83.63, 22.01, unit="deg")
    radius = 0.2 * u.deg
    total = hits = 0
    digest = hashlib.sha256()
    with rastropy.capture_dispatch() as dispatched:
        for path in paths:
            events = Table.read(path, hdu="EVENTS")
            mask = select(events, target, radius, reference)
            digest.update(mask.tobytes())
            count = np.count_nonzero(mask)
            print(f"Observation {events.meta['OBS_ID']}  {count:,} of {len(mask):,}")
            total += len(mask)
            hits += count
    print(f"{hits:,} of {total:,} events within {radius}")
    print("Mask SHA-256", digest.hexdigest())
    print("Rust column calls", dispatched[("coordinates.SkyCoord.table", "rust", "degree columns")])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--astropy", action="store_true", help="Run the reference constructor")
    main(parser.parse_args().astropy)
