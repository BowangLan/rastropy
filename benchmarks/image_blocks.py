"""Detector binning, FITS flux recovery, mask propagation and bad-pixel means."""

import hashlib
import math

BLOCK_CASES = {
    "image_block_flux": "Sum raw detector counts in two-by-two pixels",
    "image_block_restore": "Bin a float image and restore its resolution at fixed total flux",
    "image_block_mask": "Propagate a detector quality mask onto a four-by-four mesh",
    "image_block_missing": "Mean of four-by-four cells after masking damaged pixels with NaN",
}


def routes(case):
    reduce = "nddata.block_reduce"
    if case == "image_block_restore":
        return {(reduce, "rust", "sum"): 1, ("nddata.block_replicate", "rust", "flux"): 1}
    method = {
        "image_block_flux": "sum",
        "image_block_mask": "any",
        "image_block_missing": "nanmean",
    }[case]
    return {(reduce, "rust", method): 1}


def estimate(shape):
    pixels = math.prod(shape)
    return 384 + pixels * 64 / 2**20, pixels > 32_000_000


def direct(image, case):
    import numpy as np

    k = 2 if case == "image_block_flux" else 4
    y, x = (s // k for s in image.shape)
    box = image[: y * k, : x * k].reshape(y, k, x, k)
    if case == "image_block_mask":
        return box.any(axis=3).any(axis=1)
    if case == "image_block_flux":
        # A separate four-slice integer implementation with no intermediate
        # per-pixel promotion of the entire image.
        dtype = np.int64 if image.dtype.kind == "i" else np.uint64
        result = np.add(box[:, 0, :, 0], box[:, 0, :, 1], dtype=dtype)
        for side in (0, 1):
            np.add(result, box[:, 1, :, side], out=result, dtype=dtype)
        return result
    if case == "image_block_missing":
        valid = ~np.isnan(box)
        count = valid.sum(axis=3).sum(axis=1)
        total = np.where(valid, box, np.float32(0)).sum(axis=3).sum(axis=1)
        np.divide(total, count, out=total, casting="unsafe")
        return total
    total = box.sum(axis=3).sum(axis=1)
    result = np.empty((y * k, x * k), dtype=total.dtype)
    result.reshape(y, k, x, k)[:] = (total / (k * k))[:, None, :, None]
    return result


def build_blocks(case, tier, seed, side, path):
    import numpy as np
    from astropy import nddata as ref
    from astropy.io import fits

    from rastropy import nddata as fast

    from .workloads import Workload

    if path is not None:
        if case not in ("image_block_flux", "image_block_restore"):
            raise ValueError("supply FITS for flux or restore only, mask fixtures are simulated")
        image = fits.getdata(path, 0, memmap=False)
        if image.ndim != 2 or image.dtype.kind not in "iu" or image.dtype.itemsize > 4:
            raise ValueError("expected a two-dimensional integer primary image of at most 32 bits")
    else:
        if not 4 <= side <= 16384:
            raise ValueError("image sides must be between 4 and 16384")
        rng = np.random.default_rng(seed)
        image = rng.integers(0, 65536, size=(side, side), dtype=np.uint16)
        if case == "image_block_mask":
            image = image > 65000
        if case == "image_block_missing":
            bad = image > 64000
            bad[::4, ::4] = False
            image = image.astype("f4")
            image[bad] = np.nan
    if case == "image_block_restore":
        image = image.astype("f4")
    if min(image.shape) < 4 or image.size > 2**28:
        raise ValueError("unsupported detector dimensions")
    image.flags.writeable = False

    def apply(api):
        if case == "image_block_flux":
            return api.block_reduce(image, 2)
        if case == "image_block_mask":
            return api.block_reduce(image, 4, np.any)
        if case == "image_block_missing":
            return api.block_reduce(image, 4, np.nanmean)
        return api.block_replicate(api.block_reduce(image, 4), 4)

    return Workload(
        case,
        lambda: apply(ref),
        lambda: apply(fast),
        image.size,
        rtol=0,
        atol=0,
        description=BLOCK_CASES[case],
        category="nddata",
        controls={"numpy": lambda: direct(image, case)},
        fixture_metadata=dict(
            shape=list(image.shape),
            dtype=image.dtype.str,
            side=2 if case == "image_block_flux" else 4,
            sha256=hashlib.sha256(image).hexdigest(),
            seed=seed,
            observed=path is not None,
            io_in_clock=False,
            project_votes=0,
        ),
    )
