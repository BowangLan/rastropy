"""Palomar LFC detector crops with default Photutils clipping and interpolated maps."""

import hashlib
from contextlib import nullcontext
from time import perf_counter_ns as tick

import numpy as np
from astropy.io import fits
from photutils.background import (
    Background2D,
    BiweightLocationBackground,
    BiweightScaleBackgroundRMS,
)

SIZES = {"medium": (512, 512), "large": (2048, 1024), "super": (4096, 2048)}


def read(path, tier):
    h, w = SIZES[tier]
    image = fits.getdata(path)
    assert image.shape == (4128, 2080)
    bias = image[:h, 2056:2072].astype("f4").mean(axis=1)
    return image[:h, :w].astype("f4") - bias[:, None]


def stamp(x):
    assert type(x) is np.ndarray and np.isfinite(x).all()
    return dict(
        shape=list(x.shape),
        strides=list(x.strides),
        dtype=x.dtype.str,
        flags=x.flags.num,
        sha256=hashlib.sha256(x.tobytes()).hexdigest(),
    )


def tiles(path, tier, role, r, gate):
    start = tick()
    with r.accelerate_biweight() if role == "C" else nullcontext():
        image = read(path, tier)
        h, w = image.shape
        grid = image.reshape(h // 32, 32, w // 32, 32).transpose(0, 2, 1, 3)
        blocks = grid.copy().reshape(-1, 1024)
        loaded = tick()
        center = BiweightLocationBackground()(blocks, axis=-1)
        middle = tick()
        scale = BiweightScaleBackgroundRMS()(blocks, axis=-1)
    end = tick()
    assert np.array_equal(image, read(path, tier))
    assert np.array_equal(blocks.reshape(grid.shape), grid)
    assert center.shape == scale.shape == (image.size // 1024,) and (scale >= 0).all()
    assert all(not np.shares_memory(x, blocks) for x in (center, scale))
    return dict(
        total=end - start,
        read=loaded - start,
        location=middle - loaded,
        scale=end - middle,
        callbacks=end - loaded,
    ), dict(image=stamp(image), out=[stamp(a) for a in (center, scale)])


def map(path, tier, role, r, gate):
    start = tick()
    with r.accelerate_biweight() if role == "C" else nullcontext():
        image = read(path, tier)
        loaded = tick()
        fit = Background2D(
            image,
            32,
            bkg_estimator=BiweightLocationBackground(),
            bkg_rms_estimator=BiweightScaleBackgroundRMS(),
        )
        solved = tick()
        bkg, rms, center, scale = (
            fit.background,
            fit.background_rms,
            fit.background_mesh,
            fit.background_rms_mesh,
        )
    end = tick()
    assert fit._box_stats_spec is not None
    assert np.array_equal(image, read(path, tier))
    assert bkg.shape == rms.shape == image.shape and (rms >= 0).all()
    assert center.shape == scale.shape == tuple(i // 32 for i in image.shape)
    return dict(
        total=end - start, read=loaded - start, fit=solved - loaded, render=end - solved
    ), dict(
        image=stamp(image),
        out=[stamp(a) for a in (bkg, rms, center, scale)],
        fused=True,
        pixels=stamp(fit.n_pixels_mesh),
    )
