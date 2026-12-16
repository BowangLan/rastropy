"""Freeze actual sky coordinates once, then sample each original exposure."""

import json
import resource
import warnings
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from unittest.mock import patch

from benchmarks import m17 as m
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development285.run import timer
from docs.benchmarks.development286 import run as serial
from docs.benchmarks.development290 import run as grid


def reference(tier):
    return json.loads((grid.HERE / f"{tier}.json").read_bytes())["reference"]


def prepare_planes(directory, tier, planes):
    import numpy as np
    from astropy.coordinates import SkyCoord
    from astropy.io import fits
    from astropy.wcs import WCS, utils
    from reproject.mosaicking import find_optimal_celestial_wcs

    planes.mkdir()
    hdus = [fits.open(directory / f"{i}.fits.gz", memmap=False)[0] for i in range(m.TIERS[tier])]
    try:
        wcs, shape = find_optimal_celestial_wcs(
            hdus, reference=SkyCoord(275.19583333, -16.17166667, unit="deg")
        )
        y, x = np.indices(shape, dtype=np.float64)
        historical = reference(tier)["detectors"]
        for i, hdu in enumerate(hdus):
            xx, yy = utils.pixel_to_pixel(wcs, WCS(hdu.header), x, y)
            require(xx.base is yy.base and m.digest(xx.base) == historical[i], "detector map")
            coords = np.array([yy.ravel(), xx.ravel()])
            require(np.isfinite(coords).all(), "nonfinite input coordinates")
            np.save(planes / f"{i}.npy", coords, allow_pickle=False)
    finally:
        for hdu in hdus:
            hdu._file.close()


def scope(arm):
    if arm in ("stock", "control"):
        return nullcontext()
    import rastropy

    return rastropy.accelerate_pixel_mappings(
        reproject=True, max_bytes=256 * 2**20, interpolate=arm == "sample"
    )


def mosaic(directory, tier, arm):
    contexts = []

    def create(*_):
        context = scope(arm)
        contexts.append(context)
        return context

    role = "current" if arm in ("mapping", "sample") else arm
    with patch.object(serial, "scope", create):
        observed, clocks = serial.measure(serial.prior.mosaic, directory, tier, role, m.TIERS[tier])
    if role == "current":
        (context,) = contexts
        clocks["route"].update(
            sampled=context.sampled,
            sample_fallbacks=context.sample_fallbacks,
            parallel=context.parallel,
            max_partitions=context.max_partitions,
        )
    return observed, clocks


def samples(directory, tier, arm, planes):
    import numpy as np
    from astropy.io import fits
    from reproject.interpolation import _core

    clocks = {"nearest": [], "bilinear": []}
    evidence = []
    with scope(arm) as ctx, warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        for i in range(m.TIERS[tier]):
            image = fits.getdata(directory / f"{i}.fits.gz")
            coords = np.load(Path(planes) / f"{i}.npy", allow_pickle=False)
            n = coords.shape[1]
            require(image.dtype.str == ">f4" and coords.shape == (2, n), "plane")
            row = dict(image=m.digest(image), coords=m.digest(coords), count=n)
            for order, name in enumerate(("nearest", "bilinear")):
                output = np.full(n, -1e90)

                apply = partial(
                    _core.map_coordinates,
                    image,
                    coords,
                    order=order,
                    cval=np.nan,
                    mode="constant",
                    max_chunk_size=256 * 1024**2,
                    output=output,
                )

                answer, clock = timer(apply)
                clocks[name].append(clock)
                require(answer is output and not (output == -1e90).any(), "incomplete write")
                row[name] = m.digest(output)
                del answer, output, apply
            require(
                m.digest(image) == row["image"] and m.digest(coords) == row["coords"], "mutation"
            )
            evidence.append(row)
            del image, coords
    require(not seen, "warnings")
    clocks["rss_kib"] = resource.getrusage(0).ru_maxrss
    clocks["route"] = (
        None
        if ctx is None
        else dict(
            sampled=ctx.sampled,
            sample_fallbacks=ctx.sample_fallbacks,
            restored=ctx.restored,
            cache=ctx.peak_bytes,
            projected=ctx.projected,
        )
    )
    return evidence, clocks
