"""Pixel and state parity for the Reproject image plane accelerator."""

import warnings
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from astropy.wcs import WCS

import rastropy as r

reproject = pytest.importorskip("reproject")
from reproject.interpolation import _core as core  # noqa: E402

TYPES = ("f4", ">f4", "f8", ">f8")


def data(dtype=">f4", order=1, n=8193):
    rng = np.random.default_rng(291)
    image = rng.normal(size=(33, 41)).astype(dtype)
    image[2:4, 9] = -0.0
    coords = rng.uniform(-2, 44, size=(2, n))
    for d, length in enumerate(image.shape):
        stops = np.array([-0.5, 0.0, 0.5, 1.5, length - 1, length - 0.5])
        coords[d, :18] = np.stack(
            [np.nextafter(stops, -np.inf), stops, np.nextafter(stops, np.inf)]
        ).ravel()
        coords[d, 18:21] = [-0.0, 1e300, -1e300]
    kwargs = dict(
        order=order, cval=np.nan, mode="constant", max_chunk_size=2**28, output=np.full(n, 17.0)
    )
    return image, coords, kwargs


def run(image, coords, kw):
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        try:
            out = core.map_coordinates(image, coords, **kw)
            observation = (type(out), out is kw["output"], out.dtype, out.strides, out.tobytes())
        except Exception as exc:
            observation = type(exc), str(exc)
    return observation, kw["output"].tobytes(), [(m.category, str(m.message)) for m in notices]


def compare(image, coords, kw, native):
    original = core.map_coordinates
    saved = (image.tobytes(), coords.tobytes())
    expected = run(image, coords, dict(kw, output=kw["output"].copy()))
    with r.accelerate_pixel_mappings(reproject=True) as scope, r.capture_dispatch() as log:
        assert run(image, coords, kw) == expected
        assert scope.sampled == int(native)
        assert scope.sample_fallbacks == int(not native)
        if native:
            kind = "bilinear" if kw["order"] else "nearest"
            assert log["reproject.map_coordinates", "rust", kind] == 1
    assert (image.tobytes(), coords.tobytes()) == saved
    assert core.map_coordinates is original and scope.restored and scope.retained_bytes == 0


@pytest.mark.parametrize("dtype", TYPES)
@pytest.mark.parametrize("order", [0, 1])
@pytest.mark.parametrize("missing", [False, True])
def test_edges(dtype, order, missing):
    image, coords, kw = data(dtype, order)
    if missing:
        image[1, 1] = image[-2, -2] = np.nan
        # A zero-weight neighbor still participates, even at a reflected edge.
        coords[:, -1] = [32, 40]
    image.flags.writeable = coords.flags.writeable = False
    compare(image, coords, kw, True)


@pytest.mark.parametrize("dtype", TYPES)
def test_same_signed_nan_as_fits(dtype):
    image, coords, kw = data(dtype)
    image.view("u1")[1::3, :] = 255
    compare(image, coords, kw, True)


@pytest.mark.parametrize(
    "case",
    [
        "infinity",
        "overflow",
        "mixed_nan",
        "signaling",
        "coords",
        "order",
        "short",
        "mode",
        "cval",
        "chunk",
        "integer",
        "subclass",
        "strides",
        "shape",
        "metadata",
        "output",
        "kwargs",
        "tiny",
        "dtype",
        "missing",
        "unusual",
    ],
)
def test_declined_calls(case):
    image, coords, kw = data(n=4095 if case == "short" else 4096)
    if case == "infinity":
        image[-1, -1] = np.inf
    if case == "overflow":
        image = image.astype("f8")
        image[-1, -1] = 1e101
    if case == "mixed_nan":
        image[-1, -1] = np.nan
        image[0, 0] = -np.nan
    if case == "signaling":
        image.view(">u4")[-1, -1] = 0x7F800001
    if case == "coords":
        coords[1, -1] = np.nan
    if case == "order":
        kw["order"] = 6
    if case == "mode":
        kw["mode"] = "nearest"
    if case == "cval":
        kw["cval"] = -1.0
    if case == "chunk":
        kw["max_chunk_size"] = 100
    if case == "integer":
        image = image.astype("i2")
    if case == "subclass":
        image = image.view(type("Custom", (np.ndarray,), {}))
    if case == "strides":
        image = image[:, ::-1]
    if case == "shape":
        coords = coords[:1]
    if case == "metadata":
        image = image.view(np.dtype(image.dtype, metadata={"unit": "adu"}))
    if case == "output":
        kw["output"] = np.zeros(437)
    if case == "kwargs":
        kw["prefilter"] = False
    if case == "tiny":
        image = image[:1]
    if case == "dtype":
        kw["output"] = np.zeros(4096, dtype=">f4")
    if case == "missing":
        del kw["order"]
    if case == "unusual":
        kw["mode"] = "invalid"
    compare(image, coords, kw, False)


@pytest.mark.parametrize("case", ["coords", "image", "readonly"])
def test_output_side_effects(case):
    def evaluate():
        image, coords, kw = data(dtype="f8", n=4096)
        if case == "coords":
            kw["output"] = coords[0]
        if case == "image":
            image = np.arange(4096, dtype="f8").reshape(64, 64)
            kw["output"] = image.ravel()
        if case == "readonly":
            kw["output"].flags.writeable = False
        return run(image, coords, kw), image.tobytes(), coords.tobytes()

    expected = evaluate()
    with r.accelerate_pixel_mappings(reproject=True) as scope:
        assert evaluate() == expected
        assert scope.sampled == 0 and scope.sample_fallbacks == 1


def test_scope_lifetime_and_foreign_calls(monkeypatch):
    import scipy.ndimage as ndi

    original = core.map_coordinates
    args = data()
    expected = run(*args)
    with pytest.raises(TypeError):
        r.accelerate_pixel_mappings(interpolate=1)
    with r.accelerate_pixel_mappings(reproject=True, interpolate=False) as scope:
        assert core.map_coordinates is original
        assert run(*args) == expected
        assert scope.sampled == 0
    with r.accelerate_pixel_mappings(reproject=True) as scope:
        alias = core.map_coordinates
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(run, *args).result() == expected
        with monkeypatch.context() as m:
            f = ndi.map_coordinates
            seen = []

            def wrapper(*a, **kw):
                seen.append(1)
                return f(*a, **kw)

            m.setattr(ndi, "map_coordinates", wrapper)
            assert run(*args) == expected and seen == [1]
        assert scope.sample_fallbacks == 1 and scope.sampled == 0
        assert run(*args) == expected
        assert scope.sampled == 1
    assert core.map_coordinates is original
    assert alias(*args[:2], **args[2]) is args[2]["output"] and scope.sampled == 1


@pytest.mark.parametrize("dtype", TYPES)
@pytest.mark.parametrize("order", ["nearest-neighbor", "bilinear"])
@pytest.mark.parametrize("preallocated", [True, False])
def test_public_reprojection_with_mutating_cube(dtype, order, preallocated):
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [270.0, 1.0]
    w.wcs.cdelt = [-0.001, 0.001]
    target = w.deepcopy()
    target.wcs.crpix[:] = [1.5, 0.75]
    rng = np.random.default_rng(91)
    values = rng.normal(size=(3, 80, 72)).astype(dtype)
    values[0, 8, 16] = np.nan

    def project():
        out = np.full(values.shape, -1.0, dtype=values.dtype.newbyteorder("="))
        foot = np.full(values.shape, -1.0)
        result, fp = reproject.reproject_interp(
            (values, w),
            target,
            shape_out=out.shape,
            order=order,
            output_array=out if preallocated else None,
            output_footprint=foot,
        )
        return (
            result.dtype.str,
            result.tobytes(),
            fp.tobytes(),
            np.shares_memory(out, result),
            np.shares_memory(fp, foot),
        )

    expected = project()
    with r.accelerate_pixel_mappings(reproject=True) as scope:
        assert project() == expected and scope.sampled == 3
        values[1] += 4
        after = project()
        assert after != expected and scope.sampled == 6
    assert project() == after and scope.restored


def test_mismatched_public_output():
    w = WCS(naxis=2)
    source = np.ones((64, 64), dtype="f4")
    output = np.zeros_like(source, dtype="f8")

    def error():
        with pytest.raises(ValueError, match="Output array dtype") as exc:
            reproject.reproject_interp((source, w), w, shape_out=output.shape, output_array=output)
        return str(exc.value)

    expected = error()
    with r.accelerate_pixel_mappings(reproject=True) as scope:
        assert error() == expected
    assert scope.restored and scope.sampled == scope.sample_fallbacks == 0
    assert not output.any()
