"""Segment Kepler-69 differential flux and save the block edges in BKJD days."""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.stats import bayesian_blocks
from astropy.table import Table


def read_flux(paths):
    """Return increasing times and per-quarter differential flux with errors in ppm."""
    parts = []
    for path in paths:
        with fits.open(path, memmap=False) as hdus:
            data = hdus[1].data
            t, x, s = (np.array(data[k], float) for k in ("TIME", "PDCSAP_FLUX", "PDCSAP_FLUX_ERR"))
            good = np.isfinite(t) & np.isfinite(x) & np.isfinite(s) & (s > 0)
            good &= data["SAP_QUALITY"] == 0
            median = np.median(x[good])
            if not median > 0:
                raise ValueError(f"Expected positive median flux in {path}")
            parts.append((t[good], (x[good] / median - 1) * 1e6, s[good] / median * 1e6))
    t, x, s = np.concatenate(parts, axis=1)
    if not np.all(np.diff(t) > 0):
        raise ValueError("Expected chronological quarters without duplicate times")
    return t, x, s


def segment(series):
    return bayesian_blocks(*series, fitness="measures", p0=0.05)


def save(edges, path):
    table = Table({"start_bkjd": edges[:-1], "stop_bkjd": edges[1:]})
    table["start_bkjd"].unit = table["stop_bkjd"].unit = "d"
    table.write(path, format="ascii.ecsv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Directory of long-cadence Kepler-69 FITS files")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    files = sorted(args.folder.glob("kplr008692861-*_llc.fits"))
    if not files:
        parser.error("No Kepler-69 light curves found")
    save(segment(read_flux(files)), args.output)
