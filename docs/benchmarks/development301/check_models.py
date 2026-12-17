"""Differentially exercise scalar callbacks, batch edges and 2-D catalog clipping."""

import argparse
import warnings
from collections import Counter
from contextlib import nullcontext

import numpy as np
from astropy.convolution import discretize_model, utils
from astropy.modeling.models import Gaussian1D, Gaussian2D

import rastropy as rt
from rastropy import _quadrature


def snapshot(a):
    return (type(a), a.shape, a.strides, a.dtype.str, a.flags.num, a.tobytes())


def invoke(model, bounds, active):
    original = (utils.discretize_integrate_1D, utils.discretize_integrate_2D)
    state = (set(vars(model)), snapshot(model.parameters))
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() as calls,
        rt.accelerate_gaussian_integration() if active else nullcontext(),
    ):
        warnings.simplefilter("always")
        values = discretize_model(model, *bounds, mode="integrate")
    assert not seen and sum(calls.values()) == int(active)
    assert original == (utils.discretize_integrate_1D, utils.discretize_integrate_2D)
    assert state == (set(vars(model)), snapshot(model.parameters))
    return values, next(iter(calls))[1] if active else "original"


def isolated():
    rng = np.random.default_rng(3012026)
    counts = Counter()
    for dimensions, count in ((1, 512), (2, 64)):
        for _ in range(count):
            x, y = rng.integers(-999999, 999999, size=2) * 0.5
            a = 10.0 ** rng.uniform(-19, 19)
            if dimensions == 1:
                m = Gaussian1D(a, x + rng.uniform(-0.5, 0.5), 10.0 ** rng.uniform(-1.4, 3.9))
                bounds = ((x, x + 1),)
            else:
                m = Gaussian2D(
                    a,
                    x + rng.uniform(-0.5, 0.5),
                    y + rng.uniform(-0.5, 0.5),
                    *10.0 ** rng.uniform(-0.55, 2.5, size=2),
                    rng.uniform(-30, 30),
                )
                bounds = ((x, x + 1), (y, y + 1))
            v, _ = invoke(m, bounds, False)
            w, backend = invoke(m, bounds, True)
            assert snapshot(v) == snapshot(w), (m, bounds)
            counts[dimensions, backend] += 1
    assert counts[1, "rust"] > 300 and counts[1, "astropy"] and counts[2, "rust"] > 40
    print("Seeded one-bin comparisons", sorted(counts.items()))


def maximum():
    # Each grid has the maximum supported area. Check scalar SciPy
    # references on both sides of chunk boundaries and at the corners.
    for model, bounds, step in (
        (Gaussian1D(1.2, 32767.55, 9700), ((0, 65536),), 4096),
        (Gaussian2D(0.83, 127.25, 126.75, 50, 36, -0.37), ((0, 256), (0, 256)), 256),
    ):
        v, backend = invoke(model, bounds, True)
        assert backend == "rust" and v.size == 65536
        indices = [0, 1, step - 1, step, step + 1, 2 * step - 1, 2 * step, 65534, 65535]
        for i in indices:
            ix = np.unravel_index(i, v.shape)
            probe = tuple((int(p), int(p) + 1) for p in ix[::-1])
            ref, _ = invoke(model, probe, False)
            assert v[ix].tobytes() == ref.tobytes(), (probe, v[ix], ref)
        print("Maximum area", v.shape, len(indices), "scalar comparisons")
    # A late tail rejection must throw away every accepted earlier panel.
    m = Gaussian1D(3.0, 0.0, 136.0)
    assert _quadrature._batch(m, (0, 4096)) is not None
    assert _quadrature._batch(m, (0, 4800)) is None


def photometry():
    from astropy.table import Table
    from photutils.datasets import make_model_image
    from photutils.segmentation import make_2dgaussian_kernel

    sources = Table(
        {
            "x_mean": [-0.45, 0.37, 11.0, 19.3],
            "y_mean": [0.3, 0.5, 12.2, 40.4],
            "x_stddev": [0.97, 1.15, 0.93, 1.12],
            "y_stddev": [0.86, 0.91, 1.2, 1.33],
            "theta": [0.14, 0.78, 0.199, 0.0],
            "local_bkg": [1.0, 0.1, 0.2, 0.0],
        }
    )
    before = snapshot(sources.as_array())

    def run(active):
        with (
            rt.capture_dispatch() as calls,
            rt.accelerate_gaussian_integration() if active else nullcontext(),
            warnings.catch_warnings(record=True) as seen,
        ):
            warnings.simplefilter("always")
            image = make_model_image(
                (13, 12),
                Gaussian2D(),
                sources,
                model_shape=(5, 5),
                x_name="x_mean",
                y_name="y_mean",
                discretize_method="integrate",
            )
            kernel = make_2dgaussian_kernel(2.4, size=(3, 5), mode="integrate")
        assert snapshot(sources.as_array()) == before
        assert not seen
        assert sum(n for (_, b, _), n in calls.items() if b == "rust") == (4 if active else 0)
        return snapshot(image), snapshot(kernel.array)

    assert run(False) == run(True)
    print("Photutils clipping, overlap, background, skipped source and kernel passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--photutils", action="store_true")
    args = parser.parse_args()
    if not __debug__ or not _quadrature._SUPPORTED:
        raise RuntimeError("Requires the study runtime with assertions enabled")
    if args.photutils:
        photometry()
    else:
        isolated()
        maximum()
