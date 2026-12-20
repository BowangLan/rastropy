"""Stress the rounded projection with wrap edges, rate extremes and aliases."""

import pickle
import warnings
from hashlib import sha256
from itertools import product

import numpy as np
from astropy import units as u
from astropy.coordinates import (
    SphericalDifferential,
    SphericalRepresentation,
    UnitSphericalCosLatDifferential,
    UnitSphericalRepresentation,
)

import rastropy as rt
from docs.benchmarks.development275.schedule import require

EVENT = ("coordinates.UnitSphericalRepresentation.represent_as", "rust", "position and rates")


def columns(n, unit, mode, rng):
    a = rng.uniform(0, 360, n)
    b = rng.uniform(-89.99, 89.99, n)
    p, q = rng.uniform(-1e6, 1e6, (2, n))
    if mode == "edges":
        # Sample all pairings of signs, poles just inside admission and
        # representable neighbours of quadrants.
        small = 2.0**-48
        sky = [-0.0, 0.0, small, np.nextafter(360.0, 0.0)]
        for x in [90.0, 180.0, 270.0]:
            sky.extend((np.nextafter(x, 0.0), x, np.nextafter(x, 360.0)))
        lat = [-89.99, -45.0, -small, -0.0, 0.0, small, 45.0, 89.99]
        rates = [-1e6, -small, -0.0, 0.0, small, 1e6]
        grid = np.array(list(product(sky, lat, rates, rates)))
        a, b, p, q = (np.resize(v, n) for v in grid.T)
    if mode == "exponents":
        p, q = np.exp2(rng.uniform(-48, 19, (2, n))) * rng.choice([-1.0, 1.0], size=(2, n))
    if unit is u.rad:
        for v in (a, b):
            np.deg2rad(v, out=v)
            mask = (np.abs(v) < 2.0**-48) & (v != 0.0)
            v[mask] = np.copysign(2.0**-48, v[mask])
    if mode == "alias":
        p, q = a, b
    if mode == "readonly":
        for v in (a, b, p, q):
            v.flags.writeable = False
    vel = UnitSphericalCosLatDifferential(p << (u.mas / u.yr), q << (u.mas / u.yr), copy=False)
    return UnitSphericalRepresentation(a << unit, b << unit, differentials=vel, copy=False)


def values(obj):
    for row in (obj, obj.differentials["s"]):
        for key in row.components:
            yield getattr(row, key)


def compare(original, obj, hasher):
    before = [np.asarray(v).tobytes() for v in values(obj)]
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        ref = original(obj, SphericalRepresentation, SphericalDifferential)
        with rt.capture_dispatch() as calls:
            out = obj.represent_as(SphericalRepresentation, SphericalDifferential)
    require(not notes and calls == {EVENT: 1}, f"warnings or dispatch {calls} {notes}")
    require(before == [np.asarray(v).tobytes() for v in values(obj)], "input changed")
    require(
        type(ref) is type(out) and type(ref.differentials["s"]) is type(out.differentials["s"]),
        "classes",
    )
    for a, b in zip(values(ref), values(out), strict=True):
        require(type(a) is type(b) and a.unit == b.unit and a.shape == b.shape, "quantity")
        require(
            a.dtype == b.dtype and a.strides == b.strides and a.flags.num == b.flags.num, "layout"
        )
        if np.asarray(a).tobytes() != np.asarray(b).tobytes():
            k = int(np.flatnonzero(np.asarray(a).view("u8") != np.asarray(b).view("u8"))[0])
            raise AssertionError(f"difference at row {k}: {a[k]!r} vs {b[k]!r}")
        hasher.update(np.asarray(a).tobytes())
    if len(obj) <= 4096:
        require(pickle.dumps(ref, 5) == pickle.dumps(out, 5), "protocol 5 pickle")


def main():
    rng = np.random.default_rng(3652026)
    original = UnitSphericalRepresentation.represent_as
    digest = sha256()
    rows = 0
    with rt.accelerate_space_motion():
        for n, unit, mode in product(
            (1024, 1025, 2047, 65537, 131072),
            (u.deg, u.rad),
            ("edges", "uniform", "exponents", "alias", "readonly"),
        ):
            obj = columns(n, unit, mode, rng)
            compare(original, obj, digest)
            rows += n
    require(UnitSphericalRepresentation.represent_as is original, "restore")
    print(f"{rows:,} directions, {6 * rows:,} binary64 components, SHA256 {digest.hexdigest()}")


if __name__ == "__main__":
    main()
