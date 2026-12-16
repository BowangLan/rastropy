"""Rebuild catalog columns without Rastropy, the benchmark loaders or lenstronomy."""

import bisect
import gzip
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from astropy import constants as const
from astropy import units as u
from astropy.cosmology import FlatLambdaCDM
from protocol import CASES, COMPRESSED, Z, prior, require, sha
from scipy.integrate import quad


def describe(data, outputs, count):
    def digest(v):
        return hashlib.sha256(v[:count].astype("<f8", copy=False).tobytes()).hexdigest()

    return dict(inputs=digest(data), columns=[digest(a) for a in outputs])


def desi(path):
    require(sha(path) == prior.DESI, "chain file")
    with path.open("rb") as f:
        fields = f.readline().split()[1:]
        require([fields[i] for i in (0, 4, 26)] == [b"weight", b"H0", b"omegam"], "chain fields")
        triples = []
        for line in f:
            tokens = line.split()
            triples.append([float(tokens[i]) for i in (0, 4, 26)])
    data = np.array(triples)
    require(hashlib.sha256(data.tobytes()).hexdigest() == prior.DRAWS, "chain projection")
    rates = data[:, 1] * FlatLambdaCDM.H0.unit
    scales = (
        rates.to_value("km/(s Mpc)") / 100.0,
        (const.c / rates).to_value(u.Mpc),
        (1 / rates).to_value(u.Gyr),
    )
    return {
        key: {k: describe(data, scales, n) for k, n in CASES[key].items()}
        for key in ("desi", "all")
    }


def sdss(path):
    require(sha(path) == COMPRESSED, "SDSS file")
    with gzip.open(path, "rb") as f:
        for _ in range(80):
            next(f)
        z = np.fromiter((float(line.split()[3]) for line in f if line.strip()), "<f4").astype("<f8")
    require(hashlib.sha256(z.tobytes()).hexdigest() == Z, "quasar projection")
    model = FlatLambdaCDM(70.0, 0.3)
    knots = [i * 6.0 / 1024 for i in range(1025)]
    y = [0.0]
    for a, b in zip(knots, knots[1:]):
        area = quad(model._inv_efunc_scalar, a, b, args=model._inv_efunc_scalar_args)[0]
        y.append(y[-1] + area * float(model.hubble_distance.value))

    def lookup(q):
        j = bisect.bisect_right(knots, q) - 1
        if q == knots[j]:
            return y[j]
        slope = (y[j + 1] - y[j]) / (knots[j + 1] - knots[j])
        return y[j] + slope * (q - knots[j])

    foreground = lookup(0.05)
    rows = []
    for q in z.tolist():
        d = lookup(q)
        rows.append((d / (1 + q), (d - foreground) / (1 + q)))
    columns = np.array(rows).T
    direct = (
        model.angular_diameter_distance(z).value,
        model.angular_diameter_distance_z1z2(0.05, z).value,
    )
    relative = np.abs(columns - direct) / direct
    return dict(
        sdss={k: describe(z, columns, n) for k, n in CASES["sdss"].items()},
        max_relative_error_vs_direct=relative.max(axis=1).tolist(),
        max_absolute_error_mpc=np.abs(columns - direct).max(axis=1).tolist(),
    )


if __name__ == "__main__":
    result = dict(**desi(Path(sys.argv[1])), **sdss(Path(sys.argv[2])))
    require("rastropy" not in sys.modules and "lenstronomy" not in sys.modules, "isolation")
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
