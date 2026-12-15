"""Bounded differential sweep or an installed upstream Photutils test run."""

import argparse
import itertools
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.modeling.models import Gaussian2D
from astropy.table import Table

import rastropy as r


def observation(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        image = fn()
    return (
        type(image),
        image.dtype.str,
        image.shape,
        image.strides,
        image.flags.owndata,
        image.flags.writeable,
        image.tobytes(),
        [(w.category, str(w.message)) for w in seen],
    )


def sweep(grid_only):
    y, x = np.indices((16, 17), dtype=np.float64)
    x -= 8
    y -= 8
    angles = (-100.0, -np.pi / 2, -0.125, -0.0, 0.0, np.pi / 4, np.pi / 2, 100.0)
    sigmas = (1e-4, 0.01, 1.0, 1024.0, 1e8)
    centers = (-1e8, -0.0, 0.5, 1e8)
    count = 0
    for theta, sx, sy, xc in itertools.product(angles, sigmas, sigmas, centers):
        params = (-0.0 if count % 5 == 0 else -1.25, xc, -xc, sx, sy, theta)

        def evaluate(p=params):
            return Gaussian2D.evaluate(x, y, *p)

        reference = observation(evaluate)
        with r.accelerate_gaussians() as ctx:
            scoped = observation(evaluate)
        if ctx.grids != 1 or not ctx.restored or reference != scoped:
            raise ValueError(("grid mismatch", params, ctx.snapshot(), reference[-1], scoped[-1]))
        count += 1

    if grid_only:
        print(f"Matched {count} grids")
        return
    from photutils import datasets

    # Densely overlap clipped sources while visiting adjacent representable centers.
    edges = np.array([-1e6, -9.5, -1.0, -0.0, 0.5, 3.5, 8.0, 9.5, 1e6])
    positions = np.stack([np.nextafter(edges, -np.inf), edges, np.nextafter(edges, np.inf)])
    positions = np.clip(positions, -1e6, 1e6).ravel()
    model = Gaussian2D()
    rendered = 0
    for angle, footprint, factor in itertools.product(
        angles, (None, (1, 1), (6, 7), (9, 8)), (0.125, 5.5, 16)
    ):
        table = Table(
            dict(
                x_mean=positions,
                y_mean=np.roll(positions, 4),
                x_stddev=np.resize([0.01, 1.0, 1024.0], positions.size),
                y_stddev=np.resize([1.5, 0.01, 1024.0, 0.5], positions.size),
                theta=np.full(positions.size, angle),
                amplitude=np.resize([-1e20, 1.0, 1e20, -0.0], positions.size),
                local_bkg=np.resize([-3.25, -0.0, 2.125], positions.size),
            )
        )

        def render(t=table, shape=footprint, scale=factor):
            return datasets.make_model_image(
                (8, 9),
                model,
                t,
                x_name="x_mean",
                y_name="y_mean",
                bbox_factor=scale,
                model_shape=shape,
            )

        reference = observation(render)
        with r.accelerate_gaussians(photutils=True) as ctx:
            scoped = observation(render)
        if ctx.images != 1 or not ctx.restored or reference != scoped:
            raise ValueError(("image mismatch", angle, footprint, factor, ctx.snapshot()))
        rendered += 1
    print(f"Matched {count} grids and {rendered} catalogs of {positions.size} sources each")


def upstream(scoped):
    import photutils
    import pytest

    tests = Path(photutils.__file__).parent / "datasets/tests"
    modules = (
        "images",
        "examples",
        "model_params",
        "noise",
        "thread_safety",
        "positional_kwargs",
        "wcs",
    )
    paths = [str(tests / f"test_{k}.py") for k in modules]
    with r.accelerate_gaussians(photutils=True) if scoped else nullcontext() as ctx:
        result = pytest.main(["-q", "--tb=short", "-ra", *paths])
    if ctx is not None:
        print(ctx.snapshot())
        if not ctx.restored or not ctx.images:
            raise ValueError("Expected native rendering and binding restoration")
    raise SystemExit(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["stock", "scope", "sweep", "grid"])
    mode = parser.parse_args().mode
    if mode in ("sweep", "grid"):
        sweep(mode == "grid")
    else:
        upstream(mode == "scope")
