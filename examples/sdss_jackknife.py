"""Summarize SDSS DR12Q normalized redshift differences by visual redshift.

Run with Superset_DR12Q.fits from SDSS and an unused ECSV output path.
Each bin estimates uncertainty from individual spectra. Spatial dependence
and shared calibration errors require a different resampling design.
"""

import argparse

import numpy as np
from astropy import stats
from astropy.io import fits
from astropy.table import Table

CUTS = {"medium": (90, 91), "large": (88, 96), "super": (0, 200)}


def measurements(path, tier):
    low, high = CUTS[tier]
    with fits.open(path, memmap=True) as hdus:
        catalog = hdus[1].data
        z, pipe = catalog["Z_VI"], catalog["Z_PIPE"]
        keep = (
            np.isin(catalog["CLASS_PERSON"], [3, 30])
            & (catalog["Z_CONF_PERSON"] == 3)
            & (catalog["ZWARNING"] == 0)
            & (z >= low / 40)
            & (z < high / 40)
            & np.isfinite(pipe)
            & (pipe > 0)
        )
        visual = z[keep]
        residual = (pipe[keep] - visual) / (1 + visual)
    return visual, residual


def samples(visual, residual, tier):
    low, high = CUTS[tier]
    edges = np.arange(low, high + 1) / 40
    labels = np.searchsorted(edges, visual, side="right") - 1
    for k, lower in enumerate(edges[:-1]):
        data = residual[labels == k]
        if len(data) >= 2:
            yield lower, edges[k + 1], data


def analyze(path, output, tier="super", *, estimator=None):
    if estimator is None:
        estimator = stats.jackknife_stats
    visual, residual = measurements(path, tier)
    rows = []
    for low, high, values in samples(visual, residual, tier):
        for statistic in (np.mean, np.median, np.std):
            estimate, bias, stderr, (left, right) = estimator(values, statistic)
            rows.append(
                (low, high, len(values), statistic.__name__, estimate, bias, stderr, left, right)
            )
    result = Table(
        rows=rows,
        names=(
            "z_min",
            "z_max",
            "n",
            "statistic",
            "estimate",
            "bias",
            "stderr",
            "lower95",
            "upper95",
        ),
    )
    result.meta["residual"] = "(Z_PIPE - Z_VI) / (1 + Z_VI)"
    result.write(output, format="ascii.ecsv")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog")
    parser.add_argument("output")
    parser.add_argument("--tier", choices=CUTS, default="super")
    args = parser.parse_args()
    analyze(args.catalog, args.output, args.tier)
