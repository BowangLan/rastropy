"""Deterministic binary64 cases against the installed Astropy day_frac."""

import hashlib
import json
import warnings

import numpy as np
from astropy.time import utils

import rastropy
from docs.benchmarks.development275.schedule import require

SEED = 2822026


def cases():
    rng = np.random.default_rng(SEED)

    def words(n, low, high):
        bits = rng.integers(0, 1 << 64, n, dtype="uint64")
        bits &= np.uint64(0x800FFFFFFFFFFFFF)
        bits |= rng.integers(low + 1023, high + 1023, n, dtype="uint64") << np.uint64(52)
        return bits.view("<f8")

    # Independent signs and all supported exponents. Limit the input
    # exponents for non-unit scales to keep the rounded day in range.
    n = 1 << 19
    a, b = words(n, -200, 2), words(n, -200, 2)
    scales = words(n, -40, 40)
    yield "multiply", (a, b, scales, None)
    yield "divide", (a, b, None, scales)
    yield "cancellation", (a, -a, None, scales)
    yield "zero", (a, b, np.copysign(np.zeros_like(a), scales), None)
    yield "wide", (words(1024, -200, 43)[:, None], words(512, -200, 43), None, None)
    centers = np.arange(-2048, 2048)[:, None] + 0.5
    residual = np.array([0.0, -0.0, *(sign * 2.0**-i for i in range(40, 72) for sign in (-1, 1))])
    for direction in (-np.inf, 0.0, np.inf):
        x = centers if direction == 0.0 else np.nextafter(centers, direction)
        yield "near-half", (x, residual, None, None)
        yield "half-division", (x * 2, residual, None, 2.0)
        yield "half-product", (x / 2, residual, 2.0, None)


def run():
    records = []
    split = utils.day_frac
    for name, args in cases():
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            expected = split(*args)
            with rastropy.capture_dispatch() as log, rastropy.accelerate_time_scales():
                got = utils.day_frac(*args)
        require(utils.day_frac is split, "restoration")
        mode = "multiply" if args[2] is not None else "divide" if args[3] is not None else "add"
        require(log == {("time.day_array", "rust", mode): 1}, "delegation")
        h = hashlib.sha256()
        for x, y in zip(expected, got, strict=True):
            require(x.dtype == y.dtype == np.float64 and x.shape == y.shape, "shape or dtype")
            require(x.strides == y.strides and x.flags.num == y.flags.num, "layout")
            require(x.tobytes() == y.tobytes(), "day word mismatch")
            h.update(memoryview(y).cast("B"))
        records.append([name, mode, got[0].size, h.hexdigest()])
    return dict(seed=SEED, pairs=sum(v[2] for v in records), records=records)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
