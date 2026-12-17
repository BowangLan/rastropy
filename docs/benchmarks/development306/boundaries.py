"""Compare supported and adjacent detector sizes with bounded observer memory."""

import argparse
from contextlib import nullcontext

import ccdproc
import numpy as np
from astropy import units as u
from astropy.nddata import CCDData

import rastropy
from docs.benchmarks.development287.boundaries import require, sha


def check(n):
    # Adjacent sizes can be prime, so use a single row for those.
    size = int(n**0.5)
    shape = (size, size) if size * size == n else (1, n)
    pixels = np.random.default_rng(n).uniform(-5.0, 65535.0, shape)
    pixels.flags.writeable = False
    source = CCDData(pixels, unit=u.adu)
    original = sha(pixels)
    function = ccdproc.create_deviation

    def call(enabled):
        with rastropy.accelerate_ccdproc() if enabled else nullcontext() as scope:
            out = ccdproc.create_deviation(
                source, 1.1 * u.electron / u.adu, readnoise=5 * u.electron, disregard_nan=True
            )
        require(ccdproc.create_deviation is function, "restoration")
        if enabled:
            require(scope.restored and scope.deviations == int(4096 <= n <= 2**24), "route")
        require(sha(pixels) == sha(out.data) == original and not pixels.flags.writeable, "source")
        require(source.uncertainty is None and not source.meta, "state")
        require(out.uncertainty.parent_nddata is out, "parent")
        sigma = out.uncertainty.array
        for a in (out.data, sigma):
            require(a.shape == shape and a.dtype == np.float64 and a.flags.writeable, "storage")
            require(not np.shares_memory(a, pixels), "alias")
        return (
            sha(sigma),
            tuple(out.meta.items()),
            sigma.strides,
            out.data.strides,
            sigma.flags.num,
            out.data.flags.num,
            out.unit,
            out.uncertainty.unit,
        )

    ref = call(False)
    require(ref == call(True), "output")
    print(n, ref[0], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--include-large", action="store_true")
    args = p.parse_args()
    for bound in [4096, 2**24] if args.include_large else [4096]:
        for delta in (-1, 0, 1):
            check(bound + delta)
