"""Reproducible differential screen for geodetic positions and array views."""

import hashlib
import pickle
import warnings
from itertools import product

import numpy as np
from astropy import units as u
from astropy.coordinates import EarthLocation

import rastropy as rt
from docs.benchmarks.development275.schedule import require

NATIVE = ("coordinates.EarthLocation.from_geodetic", "rust", "ellipsoid")


def evaluate(fn, args):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = fn(*args)
    state = []
    view = result
    while isinstance(view, np.ndarray):
        state.append(
            (
                type(view),
                view.shape,
                view.dtype,
                view.strides,
                view.flags.num,
                getattr(view, "__dict__", None),
            )
        )
        view = view.base
    return result, state, [(w.category, str(w.message)) for w in caught]


def check(original, args, digest):
    ref, state, notes = evaluate(original, args)
    with rt.capture_dispatch() as calls:
        trial, current, warnings = evaluate(EarthLocation.from_geodetic, args)
    require(calls == {NATIVE: 1}, f"unexpected dispatch {calls}")
    require(notes == warnings and state == current, "warning or storage mismatch")
    x, y = np.asarray(ref), np.asarray(trial)
    if x.tobytes() != y.tobytes():
        different = np.flatnonzero(x.view("u8") != y.view("u8"))
        i, k = divmod(int(different[0]), 3)
        raise AssertionError(f"row {i}, component {k}: {x[i]!r} vs {y[i]!r}")
    if len(x) < 30:
        require(pickle.dumps(ref, 5) == pickle.dumps(trial, 5), "pickle differs")
    digest.update(x.tobytes())


def main():
    rng = np.random.default_rng(3632026)
    n = 200000
    original = EarthLocation.from_geodetic
    digest = hashlib.sha256()
    with rt.accelerate_geodetic():
        cases = product(("WGS84", "WGS72", "GRS80"), (u.deg, u.rad), (u.deg, u.rad), (u.m, u.km))
        for model, lon, lat, height in cases:
            args = (
                (rng.uniform(-360, 360, n) * u.deg).to(lon),
                (rng.uniform(-89.9, 89.9, n) * u.deg).to(lat),
                (rng.uniform(-1e4, 9e7, n) * u.m).to(height),
                model,
            )
            check(original, args, digest)
        v = np.array(
            [
                -360.0,
                -359.0,
                -270.0,
                -180.0,
                -90.0,
                -2e-17,
                -0.0,
                0.0,
                2e-17,
                90.0,
                180.0,
                270.0,
                359.0,
                360.0,
            ]
        )
        vals = np.concatenate([v, np.nextafter(v, -np.inf), np.nextafter(v, np.inf)])
        vals = vals[(np.abs(vals) <= 360) & ((np.abs(vals) >= 1e-120) | (vals == 0))]
        for a, b in product(vals, repeat=2):
            check(original, (np.array([a, b]), np.array([-0.0, -90.0]), 1.0), digest)
    print(
        f"All {24 * n:,} positions and {len(vals) ** 2:,} boundary pairs matched. "
        f"SHA-256 {digest.hexdigest()}"
    )


if __name__ == "__main__":
    main()
