"""Score independent cosmologies on published two-distance lens samples."""

import argparse
from pathlib import Path

import emcee
import numpy as np
from hierarc.Likelihood.cosmo_likelihood import CosmoLikelihood

if __package__:
    from .lens_posterior import REDSHIFTS, load
else:
    from lens_posterior import REDSHIFTS, load


def scan(name, dd, ddt):
    """Unweighted Hubble grid, not a reconstruction of the H0LiCOW analysis."""
    zd, zs = REDSHIFTS[name]
    settings = [
        dict(
            z_lens=zd,
            z_source=zs,
            likelihood_type="DdtDdKDE",
            dd_samples=dd,
            ddt_samples=ddt,
        )
    ]
    bounds = dict(
        kwargs_lower_cosmo=dict(h0=1, om=0),
        kwargs_upper_cosmo=dict(h0=200, om=1),
        kwargs_lower_lens={},
        kwargs_upper_lens={},
        kwargs_fixed_lens={},
        kwargs_lower_kin={},
        kwargs_upper_kin={},
        kwargs_fixed_kin={},
        kwargs_fixed_cosmo={},
    )
    likelihood = CosmoLikelihood(settings, "FLCDM", bounds)
    grid = np.column_stack((np.linspace(64.0, 80.0, 32), np.full(32, 0.3)))
    sampler = emcee.EnsembleSampler(len(grid), 2, likelihood.likelihood)
    scores, _ = sampler.compute_log_prob(grid)
    return np.column_stack((grid, scores))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lens", choices=REDSHIFTS)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("xb") as stream:
        np.save(stream, scan(args.lens, *load(args.lens, args.data)), allow_pickle=False)
