"""Signed PSF/wavelet filters: numerical budgets and reference-only boundaries."""

import warnings

import astropy.convolution as reference
import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rastropy import capture_dispatch, use_backend
from rastropy.convolution import convolve


def outcome(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value, error = call(), None
        except Exception as exc:
            value, error = None, (type(exc), str(exc))
    return value, error, [(w.category, str(w.message)) for w in caught]


def check(image, kernel, **kwargs):
    actual, error, warns = outcome(lambda: convolve(image, kernel, **kwargs))
    expected, ref_error, ref_warns = outcome(lambda: reference.convolve(image, kernel, **kwargs))
    assert error == ref_error and warns == ref_warns
    if error is not None:
        return
    k = kernel.array if isinstance(kernel, reference.Kernel) else kernel
    k = np.asarray(k, dtype=np.float64)
    l1 = np.abs(k).sum()
    factor = l1 / abs(k.sum()) if kwargs.get("normalize_kernel", True) else l1
    finite = np.asarray(image)[np.isfinite(image)]
    scale = max(
        1,
        float(np.max(np.abs(finite))) if finite.size else 0,
        abs(float(kwargs.get("fill_value", 0))),
    )
    eps = max(np.finfo(actual.dtype).eps, np.finfo(np.float64).eps)
    assert type(actual) is type(expected) and actual.shape == expected.shape
    assert actual.dtype == expected.dtype and actual.flags.c_contiguous
    np.testing.assert_array_equal(np.isnan(actual), np.isnan(expected))
    np.testing.assert_allclose(
        actual, expected, rtol=0, atol=64 * eps * scale * factor, equal_nan=True
    )
    assert not np.shares_memory(actual, image)
    return actual, expected


@pytest.mark.parametrize(
    "shape,kshape", [((25001,), (81,)), ((170, 160), (9, 11)), ((28, 29, 30), (5, 5, 5))]
)
@pytest.mark.parametrize("boundary", [None, "fill", "wrap", "extend"])
@pytest.mark.parametrize("normalize", [True, False])
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_signed_finite_native_values_boundaries_dtype_and_input_state(
    shape, kshape, boundary, normalize, dtype
):
    rng = np.random.default_rng(971)
    image = rng.normal(1000, 3, shape).astype(dtype)
    kernel = (rng.normal(0.3, 0.6, kshape)).astype(dtype)
    assert kernel.min() < 0 and kernel.sum() > 0.01
    before = image.copy(), kernel.copy()
    with capture_dispatch() as routes:
        result = check(
            image, kernel, boundary=boundary, normalize_kernel=normalize, fill_value=1.25
        )
    assert any(backend == "rust" for _, backend, _ in routes)
    np.testing.assert_array_equal(image, before[0])
    np.testing.assert_array_equal(kernel, before[1])
    if boundary is None:
        for axis, length in enumerate(kshape):
            lo = [slice(None)] * len(shape)
            hi = lo.copy()
            lo[axis] = slice(0, length // 2)
            hi[axis] = slice(-length // 2 + 1, None)
            np.testing.assert_array_equal(result[0][tuple(lo)], 0)
            np.testing.assert_array_equal(result[0][tuple(hi)], 0)


@pytest.mark.parametrize("boundary", [None, "fill", "wrap", "extend"])
@pytest.mark.parametrize("normalize", [True, False])
@pytest.mark.parametrize("preserve", [True, False])
def test_signed_explicit_fill_masks_nan_and_preservation(boundary, normalize, preserve):
    rng = np.random.default_rng(53)
    image = rng.normal(size=(170, 160))
    kernel = rng.normal(0.4, 0.8, (9, 11))
    mask = np.zeros(image.shape, bool)
    mask[::27, ::31] = True
    image[::31, ::29] = np.nan
    before = image.copy(), kernel.copy(), mask.copy()
    with capture_dispatch() as routes:
        check(
            image,
            kernel,
            boundary=boundary,
            normalize_kernel=normalize,
            nan_treatment="fill",
            fill_value=-3.5,
            mask=mask,
            preserve_nan=preserve,
        )
    assert any(backend == "rust" for _, backend, _ in routes)
    for a, e in zip((image, kernel, mask), before):
        np.testing.assert_array_equal(a, e)


@pytest.mark.parametrize("kernel_kind", ["wavelet", "zero_sum", "negative", "asymmetric"])
def test_wavelet_zero_sum_and_negative_kernels_without_normalization(kernel_kind):
    image = np.random.default_rng(44).normal(1000, 3, (170, 160))
    kernel = reference.RickerWavelet2DKernel(4)
    if kernel_kind == "zero_sum":
        kernel = np.zeros((9, 11))
        kernel[1, 2] = 1
        kernel[7, 8] = -1
    elif kernel_kind == "negative":
        kernel = -np.ones((9, 11))
    elif kernel_kind == "asymmetric":
        kernel = np.zeros((9, 11))
        kernel[1, 2] = 2
        kernel[7, 8] = -0.5
        kernel[5, 4] = 0.75
    with capture_dispatch() as routes:
        check(image, kernel, normalize_kernel=False)
    assert any(backend == "rust" for _, backend, _ in routes)


@pytest.mark.parametrize(
    "case",
    [
        "nan_interpolate",
        "mask_interpolate",
        "zero_normalize",
        "negative_normalize",
        "condition",
        "huge_l1",
        "tiny_l1",
        "nonfinite",
        "errstate",
    ],
)
def test_signed_unsupported_cases_retain_values_failures_and_warnings(case):
    image = np.ones((170, 160))
    kernel = np.ones((9, 11))
    kernel[0, 0] = -1
    options = {}
    if case == "nan_interpolate":
        image[30, 30] = np.nan
    elif case == "mask_interpolate":
        mask = np.zeros(image.shape, bool)
        mask[30, 30] = True
        options["mask"] = mask
    elif case in ["zero_normalize", "condition"]:
        kernel[:] = 0
        kernel[1, 1] = 1
        kernel[2, 2] = -1
        if case == "condition":
            kernel[1, 1] = 1000
            kernel[2, 2] = -1000 + 0.011
    elif case == "negative_normalize":
        kernel = -kernel
    elif case == "huge_l1":
        kernel *= 1e5
        options["normalize_kernel"] = False
    elif case == "tiny_l1":
        kernel *= 1e-200
        options["normalize_kernel"] = False
    elif case == "nonfinite":
        kernel[1, 1] = np.nan
    if case == "errstate":
        with np.errstate(under="raise"), capture_dispatch() as routes:
            check(image, kernel, **options)
    else:
        with capture_dispatch() as routes:
            check(image, kernel, **options)
    assert not any(backend == "rust" for _, backend, _ in routes)


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_scalar_and_kernel_float32_guards_do_not_emit_spurious_overflow(dtype):
    image = np.ones((170, 160), dtype=dtype)
    kernel = np.ones((9, 11), dtype=dtype)
    kernel[0, 0] = -1
    value, error, warns = outcome(
        lambda: convolve(
            image, kernel, fill_value=np.float32(0), normalization_zero_tol=np.float32(1e-8)
        )
    )
    expected, ref_error, ref_warns = outcome(
        lambda: reference.convolve(
            image, kernel, fill_value=np.float32(0), normalization_zero_tol=np.float32(1e-8)
        )
    )
    assert error == ref_error is None and warns == ref_warns == []
    np.testing.assert_allclose(value, expected, rtol=0, atol=64 * np.finfo(dtype).eps)


@given(st.integers(0, 2**32 - 1), st.sampled_from(["fill", "wrap", "extend"]), st.booleans())
@settings(max_examples=20, deadline=None)
def test_random_signed_filters(seed, boundary, normalize):
    rng = np.random.default_rng(seed)
    image = rng.normal(0, 30, (151, 150))
    kernel = rng.normal(1, 2, (11, 11))
    check(image, kernel, boundary=boundary, normalize_kernel=normalize)


def test_signed_readonly_strided_endian_and_backend():
    image = np.random.default_rng(123).normal(size=(320, 170))[::2, ::-1].astype(">f8")
    kernel = np.arange(99.0).reshape(9, 11) - 25
    kernel = kernel[:, ::-1]
    image.flags.writeable = kernel.flags.writeable = False
    check(image, kernel)
    with use_backend("astropy"), capture_dispatch() as routes:
        check(image, kernel)
    assert not any(backend == "rust" for _, backend, _ in routes)
    assert not image.flags.writeable and not kernel.flags.writeable
