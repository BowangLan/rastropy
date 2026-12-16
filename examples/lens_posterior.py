"""Scan a Hubble-constant grid with the published two-distance lens samples.

This diagnostic uses an unweighted SciPy Gaussian KDE. It does not reproduce
the H0LiCOW inference, priors or published confidence intervals.
"""

import argparse
from pathlib import Path

import numpy as np
from astropy.cosmology import FlatLambdaCDM
from lenstronomy.Cosmo.kde_likelihood import KDELikelihood

# Lens and source redshifts from the public H0LiCOW likelihood.
REDSHIFTS = {"J1206": (0.745, 1.789), "RXJ1131": (0.295, 0.654), "PG1115": (0.311, 1.722)}


def load(lens, path):
    with Path(path).open("rb") as f:
        header = f.readline().strip()
        if lens == "J1206":
            if header != b"ddt,dd":
                raise ValueError("expected time-delay distance first")
            ddt, dd = np.loadtxt(f, delimiter=",", unpack=True)
        else:
            if header != b"# Dd[Mpc] Ddt[Mpc]":
                raise ValueError("expected deflector distance first")
            dd, ddt = np.loadtxt(f, unpack=True)
    return dd, ddt


def scan(lens, dd, ddt):
    zd, zs = REDSHIFTS[lens]
    likelihood = KDELikelihood(dd, ddt)
    values = []
    for h0 in np.linspace(64.0, 80.0, 32):
        model = FlatLambdaCDM(H0=h0, Om0=0.3)
        d = model.angular_diameter_distance(zd)
        s = model.angular_diameter_distance(zs)
        ds = model.angular_diameter_distance_z1z2(zd, zs)
        delay = (1 + zd) * d * s / ds
        logp = likelihood.logLikelihood(d.value, delay.value)[0]
        values.append((h0, d.value, delay.value, logp))
    return np.array(values)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lens", choices=REDSHIFTS)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = scan(args.lens, *load(args.lens, args.data))
    with args.output.open("xb") as target:
        np.savetxt(target, result, header="H0_km_s_Mpc Dd_Mpc Ddt_Mpc log_density")
