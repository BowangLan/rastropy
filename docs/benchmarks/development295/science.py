"""Recompute the lens grids and density without Astropy, lenstronomy or scipy.stats."""

import hashlib
import json
import math
import sys
from bisect import bisect_right
from pathlib import Path

import numpy as np
from scipy.integrate import quad
from study import CASES, require, sha

REAL = np.longdouble
SYSTEMS = {"J1206": (0.745, 1.789), "RXJ1131": (0.295, 0.654), "PG1115": (0.311, 1.722)}


def integrate(z):
    # Flat Lambda-CDM with radiation temperature zero.
    return quad(
        lambda t: (0.3 * (1.0 + t) ** 3 + 0.7) ** (-0.5), 0.0, z, epsabs=1e-13, epsrel=1e-13
    )[0]


def read(path, n):
    # Parse numeric tokens independently of the np.loadtxt example.
    with path.open("rb") as f:
        first = f.readline().strip()
        reverse = first == b"ddt,dd"
        require(reverse or first == b"# Dd[Mpc] Ddt[Mpc]", "column order")
        delim = b"," if reverse else None
        data = np.fromiter((float(v) for line in f for v in line.split(delim)), dtype="f8")
    first, second = data.reshape(n, 2).T
    return (second, first) if reverse else (first, second)


def recompute(task, folder):
    name, file, checksum, n = CASES[task]
    path = folder / file
    require(sha(path) == checksum and np.finfo(REAL).nmant >= 63, "data or extended precision")
    x, y = read(path, n)
    hashes = {k: hashlib.sha256(v.tobytes()).hexdigest() for k, v in (("dd", x), ("ddt", y))}
    x, y = x.astype(REAL), y.astype(REAL)
    a, b = x - x.mean(), y - y.mean()
    # Scott bandwidth squared is n^(-1/3) for a two-dimensional unweighted KDE.
    scale = REAL(n) ** (-REAL(1) / 3) / (n - 1)
    xx, xy, yy = (scale * v for v in ((a * a).sum(), (a * b).sum(), (b * b).sum()))
    det = xx * yy - xy * xy
    require(det > 0, "singular matrix")
    denom = 2 * np.arccos(REAL(-1)) * np.sqrt(det) * n
    del a, b
    zd, zs = SYSTEMS[name]
    # Integrate directly from zero at each bracket endpoint. The runtime
    # instead adds up intervals and uses SciPy interp1d on each model.
    axis = np.linspace(0.0, 3.0, 101).tolist()

    def distance(z):
        j = bisect_right(axis, z) - 1
        if axis[j] == z:
            return integrate(z)
        a, b = axis[j : j + 2]
        f = (z - a) / (b - a)
        return (1 - f) * integrate(a) + f * integrate(b)

    u, v, w = map(distance, (zd, zs, 0.1))
    modulus = 5 * math.log10((1 + zs) * v / (1.1 * w))
    grid = []
    for i in range(32):
        rate = 64.0 + i * (16.0 / 31.0)
        length = 299792.458 / rate
        d = length * u / (1.0 + zd)
        delay = length * u * v / (v - u)
        total = REAL(0)
        for start in range(0, n, 65536):
            sl = slice(start, start + 65536)
            dx, dy = x[sl] - d, y[sl] - delay
            # Invert the two-by-two covariance explicitly, without whitening.
            mahal = (yy * dx * dx - 2 * xy * dx * dy + xx * dy * dy) / det
            total += np.exp(-mahal / 2).sum()
        grid.append([rate, d, delay, float(np.log(total / denom)), modulus])
    return dict(**hashes, grid=grid)


if __name__ == "__main__":
    print(
        json.dumps(
            {t: recompute(t, Path(sys.argv[1])) for t in CASES if t != "notebook"},
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
    )
