"""Compare each predicted triple to the original interpolation and to direct distances."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from astropy.cosmology import FlatLambdaCDM
from hierarc.Likelihood.hierarchy_likelihood import LensLikelihood
from lenstronomy.Cosmo.cosmo_interp import CosmoInterp
from study import CASES, require

import rastropy
from examples.lens_posterior import REDSHIFTS


def direct(model, zd, zs):
    d, s, p = (model.angular_diameter_distance(z).value for z in (zd, zs, 0.1))
    ds = model.angular_diameter_distance_z1z2(zd, zs).value
    return [(1 + zd) * d * s / ds, d, 5 * np.log10((1 + zs) ** 2 * s) - 5 * np.log10(1.1**2 * p)]


def sample(task, folder):
    name = CASES[task][0]
    zd, zs = REDSHIFTS[name]
    lens = LensLikelihood(zd, zs, likelihood_type="DdtGaussian", ddt_mean=10.0, ddt_sigma=1.0)

    def probe(*args, **kwargs):
        require(len(args) == 3 and all(type(v) is np.float64 for v in args), "type")
        return args

    # The target is the argument tuple just before the hyperparameter
    # likelihood. The Gaussian model is never invoked by the probe.
    lens.hyper_param_likelihood = probe
    values, background, arguments, logs = [], [], [], []
    grids = hashlib.sha256()
    with rastropy.capture_dispatch() as counts:
        for h0 in np.linspace(64.0, 80.0, 32):
            model = FlatLambdaCDM(H0=float(h0), Om0=0.3)
            background.append(direct(model, zd, zs))
            grid = CosmoInterp(model, z_stop=3.0, num_interp=100)
            for axis in ("x", "y"):
                grid_axis = getattr(grid._comoving_distance_interpolation_func, axis)
                grids.update(grid_axis.tobytes())
            args = [
                (1.0 + z)
                * (1.0 + z)
                * np.maximum(np.nan_to_num(grid.angular_diameter_distance(z).value), 0.00001)
                for z in (zs, 0.1)
            ]
            arguments.append(args)
            logs.append([np.log10(arg) for arg in args])
            expected = lens.lens_log_likelihood(grid)
            require(5 * logs[-1][0] - 5 * logs[-1][1] == expected[2], "logarithm inputs")
            with rastropy.accelerate_lens_predictions():
                observed = lens.lens_log_likelihood(grid)
            require(
                np.asarray(expected).tobytes() == np.asarray(observed).tobytes(), "distance drift"
            )
            values.append(observed)
    require(
        counts["hierarc.LensLikelihood.lens_log_likelihood", "rust", "flat distance grid"] == 32,
        "calls",
    )
    digest = hashlib.sha256(np.asarray(values, dtype="<f8").tobytes()).hexdigest()
    job = json.loads((folder / f"{task}.json").read_bytes())
    recorded = job["rounds"][0]["entries"]["stock"]["trace"]["predictions"]["sha256"]
    return dict(
        interpolated=values,
        direct=background,
        sha256=digest,
        matches_job=digest == recorded,
        arguments=arguments,
        logs=logs,
        grids=grids.hexdigest(),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            {k: sample(k, Path(sys.argv[1])) for k in CASES if k != "notebook"},
            allow_nan=False,
            indent=1,
            sort_keys=True,
        )
    )
