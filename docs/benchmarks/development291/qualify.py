"""Whole-output differential cases with FITS edge values and real public bindings."""

import argparse
import hashlib
import json
import platform
import warnings
from collections import Counter
from importlib.metadata import version

import numpy as np
from reproject.interpolation import _core

import rastropy
from docs.benchmarks.development275.schedule import require

SEED = 2912026


def digest(a):
    return hashlib.sha256(a).hexdigest()


def check(image, coords, order, eligible=True):
    saved = digest(image), digest(coords)
    target = _core.map_coordinates

    def visit():
        out = np.full(coords.shape[1], -1.0e200)
        with warnings.catch_warnings(record=True) as notices:
            warnings.simplefilter("always")
            result = _core.map_coordinates(
                image,
                coords,
                order=order,
                cval=np.nan,
                mode="constant",
                max_chunk_size=2**28,
                output=out,
            )
        require(not notices and result is out and not np.any(out == -1e200), "contract")
        require((digest(image), digest(coords)) == saved, "input mutation")
        return digest(out)

    reference = visit()
    with rastropy.accelerate_pixel_mappings(reproject=True) as scope:
        require(visit() == reference, "bytes")
        require(scope.sampled == int(eligible), f"sampled {image.dtype} {image.shape} {order}")
        require(scope.sample_fallbacks == int(not eligible), "fallback")
    require(scope.restored and _core.map_coordinates is target, "binding")
    return reference


def run(limits):
    rng = np.random.default_rng(SEED)
    totals = Counter()
    outputs = hashlib.sha256()
    for i in range(96):
        shape = ((2, 2), (2, 615), (491, 2), (37, 57), (97, 23), (263, 241))[(i // 8) % 6]
        dtype = np.dtype((">f4", "f4", ">f8", "f8")[i % 4])
        order = (i // 4) % 2
        n = (4096, 4097, 8193, 16384, 65537, 131071)[(i // 8 + i // 48) % 6]
        image = rng.normal(size=shape).astype(dtype)
        if i >= 48:
            if image.size > 4:
                image.ravel()[::47] = np.nan
            image.ravel()[1:3] = (-0.0, np.finfo(dtype).smallest_subnormal)
            image.ravel()[-1] = -min(float(np.finfo(dtype).max), 1e100)
        coords = rng.random((2, n))
        for axis, length in enumerate(shape):
            coords[axis] *= length + 2
            coords[axis] -= 1
            stops = np.array([-0.5, 0.0, 0.5, 1.0, length - 1.5, length - 1, length - 0.5])
            values = np.concatenate(
                [np.nextafter(stops, -np.inf), stops, np.nextafter(stops, np.inf)]
            )
            coords[axis, :441] = np.tile(values, 21) if axis else np.repeat(values, 21)
        coords[0, 441:445] = [-0.0, 2.0**-55, -1e300, 1e300]
        image.flags.writeable = coords.flags.writeable = False
        outputs.update(bytes.fromhex(check(image, coords, order)))
        totals["nearest" if order == 0 else "bilinear"] += 1
        totals["positions"] += n
    if limits:
        for n in (2**24 - 1, 2**24, 2**24 + 1):
            image = np.arange(4096, dtype="f4").reshape(64, 64)
            coords = np.empty((2, n), dtype="f8")
            for start in range(0, n, 65536):
                stop = min(n, start + 65536)
                x = np.arange(start, stop)
                coords[0, start:stop] = x % 64 + 0.5
                coords[1, start:stop] = x % 65 - 0.25
            check(image, coords, 1, n <= 2**24)
            totals["upper_checks"] += 1
            del coords
    print(
        json.dumps(
            dict(
                seed=SEED,
                counts=dict(totals),
                digest=outputs.hexdigest(),
                python=platform.python_version(),
                libraries={
                    k: rastropy.__version__ if k == "rastropy" else version(k)
                    for k in ("numpy", "astropy", "reproject", "scipy", "rastropy")
                },
            ),
            sort_keys=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limits", action="store_true")
    run(parser.parse_args().limits)
