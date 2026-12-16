"""Full input and output comparisons at the upper pixel limit in the pinned environment."""

import hashlib
import json
import warnings
from contextlib import nullcontext

import ccdproc
import numpy as np

import rastropy
from rastropy import _native


def require(ok, what):
    if not ok:
        raise AssertionError(what)


def sha(a):
    return hashlib.sha256(memoryview(a)).hexdigest()


def trial(shape, size, rng):
    data = rng.integers(1000, 1121, size=shape, dtype="uint16")
    data.flags.writeable = False
    fingerprint = sha(data)
    original = ccdproc.median_filter

    def measure(scoped):
        ctx = rastropy.accelerate_ccdproc() if scoped else nullcontext()
        with warnings.catch_warnings(record=True) as seen, ctx as route:
            warnings.simplefilter("always")
            out = ccdproc.median_filter(data, size=size)
        require(not seen and ccdproc.median_filter is original, "warning or leaked binding")
        require(sha(data) == fingerprint and not data.flags.writeable, "input edit")
        require(
            type(out) is np.ndarray
            and out.shape == shape
            and out.dtype == data.dtype
            and out.flags.owndata
            and out.flags.writeable
            and out.flags.c_contiguous
            and not np.shares_memory(out, data),
            "output state",
        )
        if scoped:
            admitted = int(data.size <= 2**24)
            require(
                route.restored and route.spatial_medians == route.palette_medians == admitted,
                (shape, route.spatial_medians, route.palette_medians),
            )
            require(route.resolved_windows == 0, "unexpected unrepresented level")
        return (sha(out), out.strides, out.flags.num)

    stock = measure(False)
    accelerated = measure(True)
    require(stock == accelerated, "reference differs")
    return dict(
        positions=data.size,
        shape=list(shape),
        side=size,
        source=fingerprint,
        output=stock[0],
        strides=stock[1],
        flags=stock[2],
        palette=data.size <= 2**24,
    )


if __name__ == "__main__":
    require(_native.build_info()["profile"] == "release", "use a release build")
    rng = np.random.default_rng(287211)
    cases = [
        trial(shape, side, rng)
        for shape, side in [((4095, 4097), 11), ((4096, 4096), 15), ((97, 172961), 3)]
    ]
    require([c["positions"] for c in cases] == [2**24 - 1, 2**24, 2**24 + 1], "sizes")
    print(json.dumps(cases, indent=2, sort_keys=True))
