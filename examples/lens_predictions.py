"""Evaluate an unweighted hierArc distance likelihood over a Hubble grid."""

import argparse
from pathlib import Path

import numpy as np
from astropy.cosmology import FlatLambdaCDM
from hierarc.Likelihood.hierarchy_likelihood import LensLikelihood
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp

if __package__:
    from .lens_posterior import REDSHIFTS, load
else:
    from lens_posterior import REDSHIFTS, load


def scan(name, dd, ddt):
    zd, zs = REDSHIFTS[name]
    lens = LensLikelihood(zd, zs, likelihood_type="DdtDdKDE", dd_samples=dd, ddt_samples=ddt)
    result = []
    for h in np.linspace(64.0, 80.0, 32):
        model = FlatLambdaCDM(H0=float(h), Om0=0.3)
        grid = CosmoInterp(model, z_stop=3.0, num_interp=100)
        result.append((h, lens.lens_log_likelihood(grid)))
    return np.asarray(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lens", choices=REDSHIFTS)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = scan(args.lens, *load(args.lens, args.data))
    with args.output.open("xb") as handle:
        np.save(handle, result, allow_pickle=False)
