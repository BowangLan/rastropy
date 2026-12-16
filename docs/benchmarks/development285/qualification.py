"""Exercise real arrays at both limits with the installed native extension."""

import argparse
import gc
import hashlib
import resource
import warnings

import numpy as np
from astropy.wcs import WCS, utils

import rastropy


def require(ok, detail):
    if not ok:
        raise AssertionError(detail)


def digest(a):
    return hashlib.sha256(memoryview(a)).hexdigest()


def observe(a, b, x, y):
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        result = utils.pixel_to_pixel(a, b, x, y)
    require(type(result) is list and len(result) == 2, "result")
    base = result[0].base
    require(result[1].base is base and type(base) is np.ndarray, "base")
    require(base.flags.owndata and base.shape == (x.size, 2), "ownership")
    for j, v in enumerate(result):
        require(v.ctypes.data == base.ctypes.data + 8 * j and v.shape == x.shape, "view")
    state = [(z.shape, z.strides, z.dtype.str, z.flags.num) for z in (*result, base)]
    state.extend((w.category, str(w.message)) for w in notices)
    bits = digest(base)
    base[:] = 0
    return bits, state


def check(n):
    lower, upper = 8192, 2**24
    shape = (4096, 4096) if n == upper else (n,)
    x = np.arange(n, dtype="f8").reshape(shape)
    y = np.floor_divide(x, 4096.0)
    x %= 4096
    x.flags.writeable = False
    before = digest(x), digest(y)
    a = WCS(naxis=2)
    a.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    a.wcs.crval = [275.19583333, -16.17166667]
    a.wcs.crpix = [2048.5, 2048.5]
    a.wcs.cdelt = [-1 / 3600, 1 / 3600]
    a.wcs.set()
    b = a.deepcopy()
    b.wcs.crpix[0] += 3.75
    reference = observe(a, b, x, y)
    accepted = int(lower <= n <= upper)
    with rastropy.reuse_pixel_mappings(max_bytes=640 * 2**20) as scope:
        for _ in range(2):
            require(observe(a, b, x, y) == reference, ("mapping", n))
            require((digest(x), digest(y)) == before, "input mutation")
        require(scope.hits == scope.stores == scope.misses == accepted, ("dispatch", n))
        require(scope.fallbacks == 2 * (1 - accepted), "fallback")
        if accepted:
            require(32 * n < scope.retained_bytes == scope.peak_bytes <= 640 * 2**20, "payload")
        else:
            require(scope.peak_bytes == 0, "unadmitted payload")
    require(scope.restored and scope.retained_bytes == 0, "exit")
    print(n, reference[0], "hits", scope.hits, "peak bytes", scope.peak_bytes, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--large", action="store_true", help="include arrays near 16M positions")
    args = parser.parse_args()
    for limit in [8192, 2**24] if args.large else [8192]:
        for offset in [-1, 0, 1]:
            check(limit + offset)
            gc.collect()
    print("Maximum process RSS (KiB on Linux)", resource.getrusage(0).ru_maxrss)
