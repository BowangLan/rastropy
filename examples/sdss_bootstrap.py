"""Bootstrap medians of normalized SDSS DR12Q redshift differences by bin."""

import argparse

import numpy as np
from astropy import stats
from astropy.table import Table
from astropy.utils import NumpyRNGContext

if __package__:
    from .sdss_jackknife import CUTS, measurements, samples
else:
    from sdss_jackknife import CUTS, measurements, samples


def analyze(path, output, tier="super", *, estimator=None):
    if estimator is None:
        estimator = stats.bootstrap
    visual, residual = measurements(path, tier)
    rows = []
    for low, high, values in samples(visual, residual, tier):
        estimates = estimator(values, bootnum=1000, bootfunc=np.median)
        left, right = np.percentile(estimates, [16, 84])
        rows.append((low, high, len(values), np.median(values), left, right))
    result = Table(rows=rows, names=("z_min", "z_max", "n", "median", "p16", "p84"))
    result.meta["residual"] = "(Z_PIPE - Z_VI) / (1 + Z_VI)"
    result.write(output, format="ascii.ecsv")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog")
    parser.add_argument("output")
    parser.add_argument("--tier", choices=CUTS, default="super")
    args = parser.parse_args()
    with NumpyRNGContext(3192026):
        # Start at the same cached Gaussian as the archived benchmark.
        np.random.standard_normal()
        analyze(args.catalog, args.output, args.tier)
