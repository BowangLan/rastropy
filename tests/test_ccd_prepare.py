"""Fused reduction vs unmodified Astropy FITS, NumPy and direct convolution."""

import warnings

import numpy as np
import pytest
from astropy.convolution import Gaussian2DKernel, interpolate_replace_nans
from astropy.convolution.utils import KernelSizeError
from astropy.io import fits
from hypothesis import given, settings
from hypothesis import strategies as st

from rastropy import _native, capture_dispatch, use_backend
from rastropy.nddata import prepare_ccd_image


def original(image, flat, *, data_columns, overscan, window=None, limits=(0.8, 1.2), kernel=None):
    def frame(source):
        a = source if isinstance(source, np.ndarray) else fits.getdata(source, memmap=False)
        return a[:, data_columns].astype("f4") - a[:, overscan].mean(axis=1, dtype="f4")[:, None]

    response = frame(flat)
    response /= np.median(response)
    values = frame(image)
    values[(response < np.float32(limits[0])) | (response > np.float32(limits[1]))] = np.nan
    out = values[window or (...,)].copy()
    return out if kernel is None else interpolate_replace_nans(out, kernel)


def compare(a, b, route=None, **opts):
    def state(x):
        if isinstance(x, np.ndarray):
            return x.dtype.str, x.shape, x.strides, x.flags.num, x.tobytes()
        return x.read_bytes()

    inputs = [a, b]
    if opts.get("kernel") is not None:
        k = opts["kernel"]
        inputs.append(getattr(k, "array", k))
    before = list(map(state, inputs))

    def invoke(call):
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            try:
                out = call(a, b, **opts)
            except (ValueError, FloatingPointError, TypeError, KernelSizeError) as exc:
                result = type(exc), str(exc)
            else:
                assert type(out) is np.ndarray and out.flags.owndata
                assert out.flags.writeable and out.flags.c_contiguous and out.dtype == np.float32
                result = state(out)
                out.fill(-321)
            assert list(map(state, inputs)) == before
            return result, [(r.category, str(r.message)) for r in seen]

    expected = invoke(original)
    for mode in ("auto", "astropy"):
        with use_backend(mode), capture_dispatch() as calls:
            assert invoke(prepare_ccd_image) == expected
        if route or mode == "astropy":
            backend = "numpy" if mode == "astropy" else route
            if not isinstance(expected[0][0], type):
                assert calls[("prepare_ccd_image", backend, "")] == 1
    return expected


def pair(n, m, seed=4):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 65536, (n, m), dtype="u2"), rng.integers(0, 65536, (n, m), dtype="u2")


@pytest.mark.parametrize("bias", [1, 2, 3, 4, 7, 8, 16, 32, 64, 65, 128])
@pytest.mark.parametrize("size", [(1, 1), (3, 4), (12, 13), (21, 35)])
@pytest.mark.parametrize("left", [True, False])
def test_overscan_width_and_side(size, bias, left):
    n, m = size
    a, b = pair(n, m + bias)
    data = slice(bias, None) if left else slice(m)
    region = slice(bias) if left else slice(m, None)
    b[:, region] = 0
    compare(
        a,
        b,
        "rust" if bias <= 64 and not bias & (bias - 1) else "numpy",
        data_columns=data,
        overscan=region,
        limits=(-0.7, 2.0),
    )


@pytest.mark.parametrize(
    "kind", ["physical", "storage", "mixed", "swapped", "unaligned", "strided"]
)
@pytest.mark.parametrize(
    "window", [None, (slice(4, -2), slice(2, 17)), (slice(-1, None), slice(-1, None))]
)
@pytest.mark.parametrize(
    "kernel", [None, Gaussian2DKernel(1), np.ones((2, 3)), np.array([[1.0, 2.0, 0.0]])]
)
def test_formats_and_crop(tmp_path, kind, window, kernel):
    a, b = pair(15, 35)
    b[:, 23:31] = 100
    b[:, :23] %= 10000
    b[:, :23] += 20000
    b[5, 4:6] = 0
    b[-1, 22] = 0
    if kind in ("storage", "mixed"):
        paths = tmp_path / "object.fits", tmp_path / "flat.fits"
        fits.writeto(paths[0], a)
        fits.writeto(paths[1], b)
        a = paths[0]
        if kind == "storage":
            b = paths[1]
    elif kind == "swapped":
        b = b.astype(">u2")
    elif kind == "strided":
        b = b[::-1]
    elif kind == "unaligned":
        a = np.ndarray(a.shape, dtype="u2", offset=1, buffer=b"X" + a.tobytes())
    for raw in (a, b):
        if isinstance(raw, np.ndarray):
            raw.flags.writeable = False
    compare(
        a,
        b,
        "rust" if kind in ("physical", "storage") else "numpy",
        data_columns=slice(23),
        overscan=slice(23, 31),
        window=window,
        kernel=kernel,
    )


@pytest.mark.parametrize("base", [0, 1000, 32768, 65535])
@pytest.mark.parametrize("error", ["warn", "raise", "ignore"])
def test_zero_median_and_warning_policy(base, error):
    a, b = pair(8, 10)
    b.fill(base)
    if base < 65535:
        b[0, 0] += 1
    with np.errstate(divide=error, invalid=error):
        compare(a, b, "numpy", data_columns=slice(8), overscan=slice(-2, None))


@pytest.mark.parametrize("negative", [False, True])
@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_inclusive_float32_limits(negative, delta):
    flat = np.array([[79, 80, 81, 100, 100, 100, 119, 120, 121, 0, 0]], dtype="u2")
    if negative:
        flat = 65535 - flat
    move = np.float32(np.inf if delta > 0 else -np.inf)
    low, high = np.float32(0.8), np.float32(1.2)
    if delta:
        low, high = np.nextafter(low, move), np.nextafter(high, move)
    compare(flat, flat, "rust", data_columns=slice(9), overscan=slice(9, None), limits=(low, high))


@given(
    st.integers(0, 2**32 - 1),
    st.integers(1, 24),
    st.integers(1, 29),
    st.sampled_from([1, 2, 4, 8, 16]),
)
@settings(max_examples=128, deadline=None, derandomize=True)
def test_generated(seed, n, m, width):
    a, b = pair(n, m + width, seed)
    compare(
        a,
        b,
        data_columns=slice(m),
        overscan=slice(m, None),
        window=(slice(n // 3, None), slice(m // 2, None)),
        limits=(-2.0, 2.0),
    )


@pytest.mark.parametrize(
    "change,exc,match",
    [
        ({"overscan": slice(2, 4)}, ValueError, "disjoint"),
        ({"data_columns": slice(0)}, ValueError, "empty"),
        ({"overscan": slice(None, None, -1)}, TypeError, "unit-step"),
        ({"window": slice(None)}, TypeError, "pair"),
        ({"window": (slice(10, 11), slice(None))}, ValueError, "empty"),
        ({"window": (1, slice(None))}, TypeError, "unit-step"),
        ({"limits": (1, 0)}, ValueError, "limits"),
        ({"limits": (0, np.inf)}, ValueError, "limits"),
        ({"limits": (np.nan, 1)}, ValueError, "limits"),
    ],
)
def test_invalid(change, exc, match):
    a, b = pair(5, 8)
    with pytest.raises(exc, match=match):
        prepare_ccd_image(a, b, **({"data_columns": slice(4), "overscan": slice(4, 8)} | change))


def test_bad_fields(tmp_path):
    a, b = pair(3, 9)
    opts = dict(data_columns=slice(5), overscan=slice(-4, None))
    with pytest.raises(ValueError, match="matching"):
        prepare_ccd_image(a, b[1:], **opts)
    with pytest.raises(TypeError, match="uint16"):
        prepare_ccd_image(a, b.astype("i4"), **opts)
    with pytest.raises(TypeError, match="uint16"):
        prepare_ccd_image(a, object(), **opts)
    with pytest.raises(FileNotFoundError):
        prepare_ccd_image(tmp_path / "missing.fits", b, **opts)
    for k, dtype in enumerate(("f4", "i2", "u2")):
        h = fits.PrimaryHDU(b.astype(dtype))
        if k == 2:
            h.header["BLANK"] = 0
        p = tmp_path / f"invalid{k}.fits"
        h.writeto(p)
        with pytest.raises(TypeError, match="unsigned"):
            prepare_ccd_image(p, b, **opts)


def test_private_buffer_rejection():
    a, b = pair(3, 8)
    out = np.full((3, 4), 42, "f4")
    args = [(0, 4), (4, 8), (0, 3, 0, 4), (0.8, 1.2), False]
    for candidate in (a.view("f4"), b.view("f4"), out[::-1], out[:1]):
        with pytest.raises(ValueError, match="aligned"):
            _native.prepare_ccd(a, b, candidate, *args)
    for data, overscan, window in [
        ((0, 4), (4, 7), (0, 3, 0, 4)),
        ((1, 5), (4, 8), (0, 3, 0, 4)),
        ((1, 4), (4, 8), (0, 3, 0, 4)),
        ((0, 4), (4, 8), (0, 4, 0, 4)),
    ]:
        with pytest.raises(ValueError):
            _native.prepare_ccd(a, b, out, data, overscan, window, *args[3:])
    out.flags.writeable = False
    with pytest.raises(ValueError):
        _native.prepare_ccd(a, b, out, *args)
    assert (out == 42).all()


def test_even_kernel_failure_depends_on_missing_samples():
    a = np.array([[2, 2, 2, 0]], dtype="u2")
    b = a.copy()
    opts = dict(data_columns=slice(3), overscan=slice(-1, None), kernel=np.ones((2, 2)))
    result, seen = compare(a, b, "rust", **opts)
    assert not seen and result[-1] == np.full((1, 3), 2, "f4").tobytes()
    b[0, 0] = 0
    result, seen = compare(a, b, "rust", **opts)
    assert result == (KernelSizeError, "Kernel size must be odd in all axes.") and not seen
