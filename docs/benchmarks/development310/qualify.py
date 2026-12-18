"""Compare actual public Cartesian operations across unit pairs and supported lengths."""

import argparse
import json
import operator
from itertools import product

import numpy as np
from astropy import units as u
from astropy.coordinates import CartesianRepresentation as C
from astropy.coordinates import Distance

import rastropy as rt
from docs.benchmarks.development275.schedule import require

LENGTHS = (u.mm, u.cm, u.m, u.km, u.au, u.lyr, u.pc, u.kpc, u.Mpc)
CAP = 2**26


def check_pair(a, b, op, workers):
    reference = op(a, b)
    with rt.capture_dispatch() as counts, rt.accelerate_geometry(workers=workers):
        actual = op(a, b)
    require(
        counts["coordinates.CartesianRepresentation." + op.__name__, "rust", "xyz"] == 1,
        "missing native call",
    )
    same(actual, reference)


def same(actual, reference):
    require(type(actual) is C and tuple(vars(actual)) == tuple(vars(reference)), "container")
    for key in "xyz":
        x, y = getattr(actual, key), getattr(reference, key)
        require(
            type(x) is type(y)
            and x.unit is y.unit
            and x.shape == y.shape
            and x.strides == y.strides
            and x.dtype == y.dtype
            and x.flags.num == y.flags.num
            and tuple(vars(x)) == tuple(vars(y))
            and x.base is None
            and y.base is None
            and np.array_equal(np.asarray(x).view("u8"), np.asarray(y).view("u8")),
            "component " + key,
        )


def varied():
    # Include ordinary binary64 values, the subnormal range and both signs of zero.
    rng = np.random.default_rng(310)
    n = 8193
    x = rng.integers(0, (1423 << 52) + 1, size=(n, 3), dtype="u8")
    y = rng.integers(0, (1423 << 52) + 1, size=(n, 3), dtype="u8")
    for values in (x, y):
        values[:1024] &= np.uint64((1 << 52) - 1)
        values |= rng.integers(0, 2, size=values.shape, dtype="u8") << 63
        values[0] = [0, 1, 2**63]
        values[1] = [1423 << 52, 2**63 | (1423 << 52), 0x7FF800000000FEDC]
    total = 0
    for first, second in product(LENGTHS, repeat=2):
        a = C(x.view("f8") * first, xyz_axis=-1, copy=False)
        b = C(*(v * second for v in y.view("f8").T))
        # Test an explicit mixed-unit origin as well as two full catalogues.
        origin = C(0 * u.m, -1.0 * u.cm, Distance(1.125, second))
        for op in (operator.add, operator.sub):
            for left, right in ((a, b), (a, origin), (origin, a)):
                check_pair(left, right, op, 1)
                total += 1
    return dict(calls=total, positions=n * total, unit_pairs=len(LENGTHS) ** 2)


def limit(n):
    # Share input storage only. A full-size result uses three 512 MiB allocations.
    x = u.Quantity(np.arange(n, dtype=np.float64), u.m, copy=False)
    grid = C(x, x, x, copy=False)
    origin = C(0 * u.m, 1 * u.km, Distance(1.0, u.au))
    with rt.capture_dispatch() as counts, rt.accelerate_geometry(workers=2):
        shifted = grid - origin
    require(counts["coordinates.CartesianRepresentation.sub", "rust", "xyz"] == 1, "cap dispatch")
    block = 2**18
    for i in range(0, n, block):
        s = slice(i, i + block)
        require(np.array_equal(x.value[s], np.arange(i, min(i + block, n))), "mutated input")
        truth = grid[s] - origin
        for key in "xyz":
            q = getattr(shifted, key)
            expected = getattr(truth, key)
            require(
                q.flags.owndata
                and q.unit is expected.unit
                and type(q) is type(expected)
                and np.asarray(q[s]).tobytes() == np.asarray(expected).tobytes(),
                "chunk " + key,
            )
    return n


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--large", action="store_true")
    args = parser.parse_args()
    print(json.dumps(dict(pairs=varied(), limit=limit(CAP if args.large else 262145))))
