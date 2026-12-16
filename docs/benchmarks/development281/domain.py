"""Seeded differential checks for the compiled arithmetic, outside the timings."""

import hashlib
import json

import astropy
import numpy as np
from astropy import constants as const
from astropy import units as u
from astropy.cosmology import FLRW
from scipy.interpolate import interp1d

from rastropy import _native


def match(digest, actual, expected):
    a = np.asarray(actual)
    b = np.asarray(expected)
    if a.shape != b.shape or a.dtype != b.dtype or a.tobytes() != b.tobytes():
        raise AssertionError("byte mismatch")
    digest.update(a.astype("<f8", copy=False).tobytes())


def scales(rng):
    digest = hashlib.sha256()
    count = 0
    altered = [0, 0]
    # Cover exponent transitions and lower/upper bounds explicitly along
    # with pairs spanning every 16-bit prefix of the fractional field.
    prefix = np.arange(65536, dtype=np.uint64) << 36
    knots = np.array([1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 64.0, 128.0, 200.0])
    edges = np.concatenate((knots, np.nextafter(knots[1:], 0.0), np.nextafter(knots[:-1], 201.0)))
    for i in range(9):
        if i == 8:
            h = edges
        else:
            bits = prefix | ((i + 1023) << 52) | rng.integers(1 << 36, size=len(prefix), dtype="u8")
            h = bits.view(np.float64)
            h = h[h <= 200.0]
        q = h * FLRW.H0.unit
        ref = (
            q.to_value("km/(s Mpc)") / 100.0,
            (const.c / q).to_value(u.Mpc),
            (1 / q).to_value(u.Gyr),
        )
        native = np.asarray([_native.hubble_scales(v) for v in h]).T
        for a, b in zip(native, ref, strict=True):
            match(digest, a, b)
        # Count counterexamples to moving the unit conversion before division.
        altered[0] += int(np.count_nonzero(ref[1] != 299792.458 / h))
        altered[1] += int(np.count_nonzero(ref[2] != 977.7922216807891 / h))
        count += len(h)
    if min(altered) == 0:
        raise AssertionError("missing rounding witnesses")
    return dict(hubble=count, changed_if_reordered=altered, hubble_sha256=digest.hexdigest())


def distances(rng):
    digest = hashlib.sha256()
    count = 0
    for n in (2, 3, 4, 5, 16, 101, 1025, 4096):
        x = np.cumsum(rng.uniform(0.2, 1.0, n))
        x -= x[0]
        x *= 9.0 / x[-1]
        for y in (rng.uniform(0.0, 1.0e5, n), np.linspace(0.0, 1.0e9, n), np.zeros(n)):
            y[0] = -0.0
            f = interp1d(x, y, assume_sorted=True)
            b = np.concatenate(
                (
                    x,
                    np.nextafter(x[:-1], x[-1]),
                    np.nextafter(x[1:], 0),
                    rng.uniform(0, x[-1], 2048),
                )
            )
            a = rng.permutation(b)
            a[::4] = 0
            a[1::7] = b[1::7]
            ref = f(b)
            positive = a != 0
            ref[positive] -= f(a[positive])
            ref /= 1.0 + b
            result = np.fromiter(
                (_native.lensing_distance(x, y, p, q) for p, q in zip(a, b, strict=True)),
                dtype="f8",
                count=len(a),
            )
            match(digest, result, ref)
            count += len(a)
    return dict(angular=count, angular_sha256=digest.hexdigest())


if __name__ == "__main__":
    rng = np.random.default_rng(281)
    print(
        json.dumps(
            dict(
                astropy=astropy.__version__, numpy=np.__version__, **scales(rng), **distances(rng)
            ),
            sort_keys=True,
        )
    )
