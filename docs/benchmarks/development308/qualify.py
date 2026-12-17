"""Finite tie enumeration and public calls on both sides of size limits."""

import argparse
import itertools
import json
import subprocess
import sys
import warnings
from contextlib import nullcontext

from run import canonical, digest, require


def exhaustive():
    import numpy as np

    from rastropy import _native

    def lattice(values):
        return np.array(list(itertools.product(values, repeat=3)), dtype=np.float64)

    grid = lattice([-1, 0, 1])
    query = lattice([-1, -0.5, 0, 0.5, 1])
    permutations = [np.array(p, "i8") for p in itertools.permutations(range(3))]
    rows = ties = 0
    for triple in itertools.combinations(grid, 3):
        points = np.array(triple)
        squared = ((query[:, None] - points) ** 2).sum(2)
        winners = squared.argmin(1)
        best = squared.min(1)
        tied = (squared == best[:, None]).sum(1) > 1
        winners[tied] = -1
        for order in permutations:
            d, i = _native.nearest_rows(query, points, order, 1)
            require(i[:, 0].tobytes() == winners.tobytes(), "lattice tie handling")
            require(d[:, 0].tobytes() == np.sqrt(best).tobytes(), "lattice distances")
            rows += len(i)
            ties += int(tied.sum())
    return dict(rows=rows, ties=ties)


def worker(n, active):
    import numpy as np
    from astropy.coordinates import SkyCoord
    from scipy.spatial import KDTree

    sky = SkyCoord(np.arange(n, dtype=float) * (360 / n), np.zeros(n), unit="deg")
    original = SkyCoord.match_to_catalog_sky
    if active:
        import rastropy as rt

    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() if active else nullcontext({}) as events,
    ):
        warnings.simplefilter("always")
        with rt.accelerate_geometry(workers=2) if active else nullcontext():
            hit = sky.match_to_catalog_sky(sky)

    require(not seen and original is SkyCoord.match_to_catalog_sky, "method or warning")
    require(active == ("rastropy" in sys.modules), "reference isolation")
    require(
        np.array_equal(hit[0], np.arange(n))
        and not np.any(hit[1].value)
        and not np.any(hit[2].value),
        "self-match",
    )
    require(
        events.get(("coordinates.match_coordinates_sky", "rust", "fresh nearest"), 0)
        == int(active and 8192 <= n <= 5000000),
        "routing",
    )
    tree = sky.cache["_kdtree_sky"]
    require(type(tree) is KDTree and tree.n == n and tree.m == 3, "public tree")

    def record(v):
        return (
            type(v).__name__,
            v.dtype.str,
            v.shape,
            v.strides,
            v.flags.num,
            str(getattr(v, "unit", None)),
            digest(np.ascontiguousarray(v)),
        )

    chain = hit[0].base.base
    require(type(chain) is memoryview and np.shares_memory(chain.obj.base, hit[0]), "view")
    return dict(
        size=n,
        products=list(map(record, hit)),
        tree=list(map(record, [tree.data, tree.indices, tree.mins, tree.maxes])),
        nodes=tree.size,
        keys=list(sky.cache),
        owner=record(chain.obj.base),
        buffer=chain.format,
        holder=type(chain.obj).__name__,
    )


def check(large):
    report = dict(lattice=exhaustive(), calls=[])
    for n in (8191, 8192, 8193, *((5_000_000, 5_000_001) if large else ())):

        def run(role):
            raw = subprocess.check_output(
                [sys.executable, "-B", __file__, "--worker", role, "--size", str(n)]
            )
            return json.loads(raw)

        stock = run("stock")
        require(run("new") == stock, "different public observations")
        report["calls"].append(
            dict(size=n, nodes=stock["nodes"], fingerprint=digest(canonical(stock)))
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=("stock", "new"))
    parser.add_argument("--size", type=int)
    parser.add_argument("--large", action="store_true")
    args = parser.parse_args()
    response = worker(args.size, args.worker == "new") if args.worker else check(args.large)
    print(json.dumps(response, indent=2, sort_keys=True))
