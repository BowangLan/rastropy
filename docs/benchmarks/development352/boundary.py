"""Compare complete M17 pixel and footprint planes to unscoped strips."""

import argparse
import hashlib
import json
import warnings
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from reproject import _wcs_utils, reproject_interp
from reproject.interpolation import _core, _high_level

import rastropy
from benchmarks import m17
from docs.benchmarks.development275.schedule import require


def digest(a):
    return hashlib.sha256(memoryview(a).cast("B")).hexdigest()


def compare(inputs, side):
    path = inputs / "0.fits.gz"
    m17.check_bytes(path.read_bytes(), m17.manifest()[path.name])
    data, hdr = fits.getdata(path, header=True)
    require(data.shape == (1024, 512) and data.dtype.str == ">f4", "detector")
    camera = WCS(hdr)
    target = WCS(naxis=2)
    target.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    target.wcs.radesys = "FK5"
    target.wcs.equinox = 2000.0
    target.wcs.crval = camera.wcs.crval
    target.wcs.crpix = [side / 2 + 0.5] * 2
    target.wcs.cdelt = np.array([-1.0, 1.0]) / 3600
    target.wcs.set()
    original = (_high_level._reproject_full, _core.map_coordinates)
    before = digest(data)
    data.flags.writeable = False
    shape = (side, side)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        with rastropy.accelerate_pixel_mappings(
            reproject=True, workers=1, max_bytes=2**30, bounded_roundtrip=True
        ) as ctx:
            first = reproject_interp((data, camera), target, shape_out=shape, order=0)
            require(ctx.stores == 1 and ctx.grid_samples == 0, "missing insertion")
            require(ctx.bounded_pixels == side**2, "bounded pixel count")
            first[0].fill(-119)
            first[1].fill(-31)
            del first
            output, footprint = reproject_interp((data, camera), target, shape_out=shape, order=1)
            require(ctx.hits == ctx.grid_samples == 1 and ctx.sampled == 2, "direct grid hit")
        require(
            ctx.restored
            and ctx.retained_bytes == 0
            and original == (_high_level._reproject_full, _core.map_coordinates),
            "bindings",
        )
        require(
            output.flags.owndata
            and footprint.flags.owndata
            and output.dtype == footprint.dtype == np.float64,
            "returned arrays",
        )
        for start in range(0, side, 64):
            # Use the global pixel indices, without modifying CRPIX at the strip edges.
            y, x = np.mgrid[start : start + 64, 0:side].astype(float)
            xx, yy = _wcs_utils.pixel_to_pixel_with_roundtrip(target, camera, x.ravel(), y.ravel())
            check = np.empty(x.size)
            _core.map_coordinates(
                data,
                np.array([yy, xx]),
                order=1,
                mode="constant",
                cval=np.nan,
                max_chunk_size=2**28,
                output=check,
            )
            rows = slice(start, start + 64)
            require(output[rows].tobytes() == check.tobytes(), f"pixel strip {start}")
            require(
                footprint[rows].tobytes() == (~np.isnan(check)).astype(float).tobytes(),
                f"coverage strip {start}",
            )
        require(digest(data) == before and not seen, "mutation or warning")
    return dict(
        shape=shape,
        positions=side**2,
        bounded=ctx.bounded_pixels,
        source=before,
        peak_retained_bytes=ctx.peak_bytes,
        output=digest(output),
        coverage=digest(footprint),
        finite=int(footprint.sum()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--large", action="store_true")
    args = parser.parse_args()
    print(json.dumps(compare(args.inputs, 4096 if args.large else 512), sort_keys=True))
