"""Compare every full-frame detector coordinate and stock inverse for M17."""

import hashlib
import json
import sys
import warnings
from contextlib import ExitStack
from pathlib import Path

import numpy as np
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.wcs import WCS, utils
from reproject import _wcs_utils as helpers
from reproject.mosaicking import find_optimal_celestial_wcs

import rastropy as rt
from benchmarks import m17
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development291.observe import reference
from rastropy import _native


def compare(target, camera, shape, expected):
    forward, inverse = hashlib.sha256(), hashlib.sha256()
    count = 0
    maximum = np.zeros(2)
    original = helpers.pixel_to_pixel_with_roundtrip
    for strip in np.array_split(np.arange(shape[0]), 11):
        y, x = np.indices((strip.size, shape[1]), dtype=np.float64)
        y += strip[0]
        before = (x.tobytes(), y.tobytes())
        raw = utils.pixel_to_pixel(target, camera, x, y)
        back = utils.pixel_to_pixel(camera, target, *raw)
        for axis, (want, actual) in enumerate(zip((x, y), back, strict=True)):
            delta = np.abs(want - actual)
            require(np.isfinite(delta).all() and np.max(delta) <= 1, "stock return mask")
            maximum[axis] = max(maximum[axis], float(np.max(delta)))
        require(raw[0].base is raw[1].base and raw[0].base.shape == (x.size, 2), "layout")
        forward.update(raw[0].base.tobytes())
        inverse.update(back[0].base.tobytes())
        with rt.accelerate_pixel_mappings(reproject=True, bounded_roundtrip=True, workers=1) as ctx:
            observed = helpers.pixel_to_pixel_with_roundtrip(target, camera, x, y)
        require(ctx.bounded_pixels == x.size and ctx.projected == 1, "full Rust coverage")
        require(ctx.restored and helpers.pixel_to_pixel_with_roundtrip is original, "binding")
        require(before == (x.tobytes(), y.tobytes()), "mutation")
        require(type(raw) is type(observed) and observed[0].base is observed[1].base, "sharing")
        for ref, got in zip([*raw, raw[0].base], [*observed, observed[0].base], strict=True):
            require(
                type(ref) is type(got)
                and ref.shape == got.shape
                and ref.strides == got.strides
                and ref.dtype == got.dtype
                and ref.flags.num == got.flags.num
                and ref.tobytes() == got.tobytes(),
                "coordinate disagreement",
            )
        count += ctx.bounded_pixels
    require(forward.hexdigest() == expected, "historical coordinate digest")
    return dict(
        positions=count,
        max_abs_error=maximum.tolist(),
        forward=expected,
        inverse=inverse.hexdigest(),
    )


def run(folder):
    m17.prepare(folder, False)
    records = []
    with ExitStack() as stack, warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        hdus = [
            stack.enter_context(fits.open(folder / f"{i}.fits.gz", memmap=False))[0]
            for i in range(8)
        ]
        target, shape = find_optimal_celestial_wcs(
            hdus, reference=SkyCoord(275.19583333, -16.17166667, unit="deg")
        )
        require(tuple(shape) == (2201, 1800), "full output")
        for i, hdu in enumerate(hdus):
            record = compare(target, WCS(hdu.header), shape, reference("super")["detectors"][i])
            print(i, record["positions"], record["max_abs_error"], file=sys.stderr, flush=True)
            records.append(record)
        require(not log, "unexpected warnings")
    return dict(
        shape=list(map(int, shape)),
        rows=records,
        native=sha(Path(_native.__file__)),
        observer=sha(Path(__file__)),
        warnings=[],
    )


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), sort_keys=True, indent=2))
