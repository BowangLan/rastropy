"""Segment four Kepler stars or galaxies, two 47 Tuc apertures and a NEOWISE source."""

from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.stats import bayesian_blocks

from examples.kepler_blocks import read_flux
from examples.neowise_blocks import prior, visits

KICS = dict(low=8692861, flare=9726699, binary=9832227, agn=9650712)
ACIS = "acisf00953N005_evt2.fits.gz"
APERTURES = ((4011.0, 4026.1), (4034.9, 4023.6))


def filename(kic):
    return f"kplr{kic:09d}-2011271113734_llc.fits"


def photon_times(path):
    """Apply the CXC example apertures and the CCD 3 good time interval."""
    with fits.open(path, memmap=False) as f:
        gti = f["GTI", 3]
        if gti.header["CCD_ID"] != 3 or len(gti.data) != 1:
            raise ValueError("expected a single good time interval for CCD 3")
        start, stop = gti.data[0]
        events = f["EVENTS"].data
        t, x, y = (np.array(events[k], float) for k in ("TIME", "X", "Y"))
        mask = (events["CCD_ID"] == 3) & np.isfinite(t) & (t >= start) & (t < stop)
        return [
            (np.sort(t[mask & (((x - cx) ** 2 + (y - cy) ** 2) <= 8.0**2)]), None, None)
            for cx, cy in APERTURES
        ]


def synthetic(case):
    """Compare three variability patterns with identical noise realizations."""
    result = []
    for seed in range(10):
        t = np.arange(5000, dtype="f8")
        x = np.random.default_rng(3822026 + seed).normal(size=len(t))
        if case == "excursion":
            x[2400:2600] += 8.0
        elif case == "frequent":
            x += np.repeat(np.arange(100) % 2, 50) * 8.0
        elif case != "noise":
            raise ValueError("unknown simulation")
        result.append((t, x, np.ones_like(t)))
    return result


def load(case, folder):
    folder = Path(folder)
    if case in KICS:
        return [read_flux([folder / filename(KICS[case])])]
    if case == "xray":
        return photon_times(folder / ACIS)
    if case == "wise":
        return [visits(folder / "neowise.csv", band)[:3] for band in ("W1", "W2")]
    return synthetic(case)


def fit(case, series, *, blocks=bayesian_blocks):
    if case == "xray":
        return [blocks(t, fitness="events", p0=0.05) for t, _, _ in series]
    if case == "wise":
        return [blocks(t, x, s, fitness="measures", ncp_prior=prior(len(t))) for t, x, s in series]
    return [blocks(t, x, s, fitness="measures", p0=0.05) for t, x, s in series]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("case", choices=(*KICS, "wise", "xray", "noise", "excursion", "frequent"))
    parser.add_argument("--rust", action="store_true")
    opts = parser.parse_args()
    series = load(opts.case, opts.folder)
    if opts.rust:
        from rastropy import capture_dispatch
        from rastropy.stats import bayesian_blocks as fast

        with capture_dispatch() as calls:
            result = fit(opts.case, series, blocks=fast)
        print(calls)
    else:
        result = fit(opts.case, series)
    for (times, _, _), edges in zip(series, result, strict=True):
        print(f"{len(times):,} samples, {len(edges) - 1:,} blocks")
