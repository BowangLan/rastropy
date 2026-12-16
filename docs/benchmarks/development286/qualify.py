"""Exact seeded differential exercise through both public mapping APIs."""

import argparse
import hashlib
import json
import platform
import warnings
from collections import Counter
from contextlib import nullcontext
from importlib.metadata import version

import numpy as np
from astropy.wcs import WCS, utils

import rastropy
from rastropy.wcs import WCS as Local
from rastropy.wcs import utils as local


def require(ok, why):
    if not ok:
        raise AssertionError(why)


def digest(a):
    return hashlib.sha256(memoryview(a)).hexdigest()


def models(i, local_types):
    rng = np.random.default_rng(286000 + i)
    coord = (rng.uniform(-360, 360), rng.uniform(-80, 80))
    frame = ("FK5", "ICRS")[i % 2]
    projection = []
    for j, typ in enumerate(local_types):
        w = typ(naxis=2)
        p = w.wcs
        code = ("TAN", "SIN")[(i >> (j + 1)) & 1]
        p.ctype = [f"RA---{code}", f"DEC--{code}"]
        p.radesys = frame
        if frame == "FK5":
            p.equinox = 2000.0
        p.crval = np.asarray(coord) + rng.uniform(-0.15, 0.15, size=2)
        p.crpix = rng.uniform(-250, 250, size=2)
        angle = rng.uniform(-np.pi, np.pi)
        c, s = np.cos(angle), np.sin(angle)
        scale = 10 ** rng.uniform(-5, -2)
        rot = np.array([[c, -s], [s, c]])
        if i & (8 << j):
            p.cd = rot * np.array([[-scale], [scale]])
        else:
            p.pc = rot
            p.cdelt = [-scale, scale]
        p.set()
        projection.append(w)
    return projection


def state(w):
    return sorted(vars(w)), w.to_header_string(), w.wcs.crval.tobytes(), w.wcs.crpix.tobytes()


def observe(f, pair, x, y):
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        result = f(*pair, x, y)
    require(not messages and type(result) is list and len(result) == 2, "result")
    base = result[0].base
    require(type(base) is np.ndarray and result[1].base is base and base.flags.owndata, "storage")
    require(
        base.flags.writeable and base.shape == (x.size, 2) and np.isfinite(base).all(), "finite"
    )
    for i, v in enumerate(result):
        require(v.ctypes.data == base.ctypes.data + 8 * i, "pointer")
        require(not np.shares_memory(v, x) and not np.shares_memory(v, y), "aliases")
    meta = [(type(v), v.shape, v.strides, v.dtype.str, v.flags.num) for v in [*result, base]]
    answer = (base.tobytes(), meta, [state(w) for w in pair])
    base.fill(np.nan)
    return answer


def run(large):
    rng = np.random.default_rng(2862026)
    counts = Counter()
    checksum = hashlib.sha256()
    shapes = [(65536,), (65537,), (257, 257), (98303,), (98304,), (98305,), (201, 509), (289, 377)]
    for i in range(128):
        shape = shapes[(i // 16 + i) % len(shapes)]
        x, y = rng.uniform(-256, 256, (2, *shape))
        x.flat[:3] = [-0.0, 0.0, np.nextafter(0.0, 1.0)]
        x.flags.writeable = False
        saved = (digest(x), digest(y))
        expected = observe(utils.pixel_to_pixel, models(i, [WCS, WCS]), x, y)
        checksum.update(expected[0])
        classes = [Local if (i >> (j + 4)) & 1 else WCS for j in range(2)]
        for name, mod, types in (
            ("direct", local, classes),
            ("scoped", utils, [WCS, WCS]),
        ):
            with (
                rastropy.capture_dispatch() as dispatch,
                (
                    nullcontext() if name == "direct" else rastropy.accelerate_pixel_mappings()
                ) as scope,
            ):
                actual = observe(mod.pixel_to_pixel, models(i, types), x, y)
                require(actual == expected, (i, name, "state or output"))
                require((digest(x), digest(y)) == saved, (i, name, "input mutation"))
                require(
                    dispatch["wcs.pixel_to_pixel", "rust", "tiled mapping"] == 1,
                    (i, name, dispatch),
                )
            require(scope is None or (scope.restored and scope.peak_bytes == 0), "exit")
            counts[name] += 1
        counts["positions"] += x.size
    if large:
        for n in (2**24 - 1, 2**24, 2**24 + 1):
            boundary(n)
            counts["upper_checks"] += 1
    info = dict(
        seed=2862026,
        counts=dict(counts),
        digest=checksum.hexdigest(),
        python=platform.python_version(),
        packages={p: version(p) for p in ("astropy", "numpy", "pyerfa", "rastropy")},
    )
    print(json.dumps(info, indent=2, sort_keys=True))


def boundary(n):
    # Hash without materializing a second copy of a full-size output.
    shape = (4096, 4096) if n == 2**24 else (n,)
    x = np.arange(n, dtype="f8").reshape(shape)
    y = x // 4096
    x %= 4096

    def bitcheck(fn):
        a, b = models(8, [WCS, WCS])
        # Shrink both plate scales to keep the test inside the small-angle projection domain.
        a.wcs.cd = np.array([[-1e-5, 0], [0, 1e-5]])
        b.wcs.cdelt = [-1e-5, 1e-5]
        out = fn(a, b, x, y)
        require(out[0].shape == shape and out[0].base is out[1].base, "layout")
        return digest(out[0].base)

    expected = bitcheck(utils.pixel_to_pixel)
    with rastropy.accelerate_pixel_mappings() as scope:
        actual = bitcheck(utils.pixel_to_pixel)
    require(actual == expected and scope.restored and scope.peak_bytes == 0, "boundary bits")
    require(scope.projected == int(n <= 2**24), "limit")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--large", action="store_true")
    run(parser.parse_args().large)
