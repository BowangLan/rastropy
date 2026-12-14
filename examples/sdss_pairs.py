"""Count quasar pairs in the bundled SDSS DR7 catalog. Requires no network."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/benchmarks/development210/inputs/sdss-dr7qso.dat.gz"
DIGEST = "7e6215ff20a8a6d366e4f495d135f2283aaf459dd611d9a936f19a542fdee1db"


def pairs(reference=False):
    if reference:
        from astropy import units as u
        from astropy.coordinates import SkyCoord, search_around_sky
        from astropy.cosmology import Planck18
        from astropy.table import Table
    else:
        from rastropy import units as u
        from rastropy.coordinates import SkyCoord, search_around_sky
        from rastropy.cosmology import Planck18
        from rastropy.table import Table

    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("The bundled table has changed. Check its field definitions first.")
    # Only three fields are needed. The file header describes inclusive
    # positions 19–29, 30–40 and 41–47, counting from one.
    catalog = Table.read(
        SOURCE,
        format="ascii.fixed_width_no_header",
        data_start=78,
        col_starts=[18, 29, 40],
        col_ends=[28, 39, 46],
        names=["ra", "dec", "z"],
        guess=False,
    )
    z = np.asarray(catalog["z"])
    sky = SkyCoord(catalog["ra"], catalog["dec"], unit="deg")
    aperture = (1 * u.Mpc * Planck18.arcsec_per_kpc_proper(z)).to(u.arcsec)
    first, second, angle, _ = search_around_sky(sky, sky, aperture)
    behind = z[second] > z[first] + 0.2
    return Table(
        {"foreground": first[behind], "background": second[behind], "angle": angle[behind]}
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--astropy", action="store_true", help="Use the original Astropy imports")
    selected = pairs(parser.parse_args().astropy)
    print(f"{len(selected):,} ordered foreground and background pairs")
    print(selected[:5])
