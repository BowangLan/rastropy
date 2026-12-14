"""Differential checks against the installed reference, including dispatch."""

import warnings

import astropy.convolution as reference
import astropy.units as u
import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.testing import assert_allclose, assert_array_equal

import rastropy.convolution as fast


def tolerance(array, kernel, normalize):
    # Scale absolute tolerance by the convolution condition bound. This
    # accommodates near-zero answers without claiming elementwise relative
    # accuracy there. Float32/16 include the final output rounding.
    dtype = array.dtype if array.dtype.kind == "f" else np.dtype("float64")
    epsilon = max(np.finfo(dtype).eps, np.finfo(np.float64).eps)
    factor = 1 if normalize else np.abs(kernel).sum()
    return 64 * epsilon * max(1, np.abs(array).max()) * factor


@pytest.mark.parametrize(
    "shape,kshape", [((25001,), (81,)), ((170, 160), (9, 11)), ((30, 29, 28), (5, 5, 5))]
)
@pytest.mark.parametrize("boundary", [None, "fill", "wrap", "extend"])
@pytest.mark.parametrize("normalize", [True, False])
@pytest.mark.parametrize("dtype", [np.float32, np.float64, np.int32])
def test_fft_matches_reference(shape, kshape, boundary, normalize, dtype):
    rng = np.random.default_rng(948)
    array = (rng.normal(size=shape) * 10).astype(dtype)
    kernel = rng.uniform(0.2, 1.8, kshape)
    saved_array, saved_kernel = array.copy(), kernel.copy()
    assert (
        fast._eligible(array, kernel, boundary, 1.25, "interpolate", normalize, None, False, 1e-8)
        is not None
    )
    expected = reference.convolve(
        array, kernel, boundary=boundary, fill_value=1.25, normalize_kernel=normalize
    )
    result = fast.convolve(
        array, kernel, boundary=boundary, fill_value=1.25, normalize_kernel=normalize
    )
    assert result.shape == expected.shape
    assert result.dtype == expected.dtype
    assert result.flags.c_contiguous
    assert not np.shares_memory(result, array)
    assert_allclose(result, expected, rtol=0, atol=tolerance(array, kernel, normalize))
    assert_array_equal(array, saved_array)
    assert_array_equal(kernel, saved_kernel)
    if boundary is None:
        for axis, length in enumerate(kshape):
            border = [slice(None)] * array.ndim
            border[axis] = slice(0, length // 2)
            assert_array_equal(result[tuple(border)], 0)


@given(
    seed=st.integers(0, 2**32 - 1),
    boundary=st.sampled_from([None, "fill", "extend", "wrap"]),
    normalize=st.booleans(),
)
@settings(max_examples=25, deadline=None)
def test_random_fft_domain(seed, boundary, normalize):
    rng = np.random.default_rng(seed)
    array = rng.normal(size=(150, 151))
    kernel = rng.uniform(size=(11, 11))
    actual = fast.convolve(array, kernel, boundary=boundary, normalize_kernel=normalize)
    expected = reference.convolve(array, kernel, boundary=boundary, normalize_kernel=normalize)
    assert_allclose(actual, expected, rtol=0, atol=tolerance(array, kernel, normalize))


@pytest.mark.parametrize("dtype", [np.float16, ">f8", np.longdouble, np.uint16])
def test_noncontiguous_readonly_byteorder_and_dtypes(dtype):
    array = np.arange(340 * 160, dtype=np.float64).reshape(340, 160)[::2, ::-1].astype(dtype)
    array = array[:, ::-1]
    array.flags.writeable = False
    kernel = np.ones((9, 11))[:, ::-1]
    kernel.flags.writeable = False
    result = fast.convolve(array, kernel)
    expected = reference.convolve(array, kernel)
    assert result.dtype == expected.dtype
    assert_allclose(result, expected, atol=tolerance(array, kernel, True), rtol=0)


def test_kernel_object_and_state():
    array = np.random.default_rng(7).normal(size=(170, 160))
    kernel = reference.Gaussian2DKernel(2.0)
    # A mutated kernel must use its actual array, never a separability flag.
    kernel.array[4, 5] += 0.01
    saved = kernel.array.copy()
    assert_allclose(fast.convolve(array, kernel), reference.convolve(array, kernel), atol=1e-13)
    assert_array_equal(kernel.array, saved)
    assert fast.Gaussian2DKernel is reference.Gaussian2DKernel
    assert fast.convolve_fft is reference.convolve_fft


@pytest.mark.parametrize("boundary", ["fill", "extend", "wrap"])
def test_kernel_larger_than_array(boundary):
    array = np.arange(1200.0).reshape(3, 400)
    kernel = np.ones((9, 301))
    assert_allclose(
        fast.convolve(array, kernel, boundary=boundary),
        reference.convolve(array, kernel, boundary=boundary),
        atol=1e-10,
    )


def test_zero_unnormalized_and_unit_kernel_axes():
    array = np.random.default_rng(78).normal(size=(170, 160))
    for kernel in (np.zeros((9, 11)), np.ones((1, 101))):
        assert_allclose(
            fast.convolve(array, kernel, normalize_kernel=False),
            reference.convolve(array, kernel, normalize_kernel=False),
            atol=1e-11,
        )


@pytest.mark.parametrize(
    "case",
    [
        "nan",
        "infinity",
        "masked",
        "quantity",
        "signed",
        "small",
        "empty",
        "complex",
        "even",
        "zero",
        "invalid_boundary",
        "invalid_nan",
        "wrong_dimension",
        "boundary_none_too_large",
        "extreme",
        "nan_fill",
        "explicit_mask",
        "kernel_array",
        "list",
        "tiny",
    ],
)
def test_reference_fallback_results_failures_warnings(case, monkeypatch):
    array = np.ones((170, 160))
    kernel = np.ones((9, 11))
    options = {}
    if case == "nan":
        array[2:70, 3:80] = np.nan
    elif case == "infinity":
        array[0, 0] = np.inf
    elif case == "masked":
        array = np.ma.array(array, mask=array > 0)
    elif case == "quantity":
        array = array * u.Jy
    elif case == "signed":
        kernel[0, 0] = -1
        array[1, 1] = np.nan  # Signed missing-data interpolation remains reference.
    elif case == "small":
        array = np.ones(4)
        kernel = np.ones(3)
    elif case == "empty":
        array = np.array([])
    elif case == "complex":
        array = array.astype(complex)
    elif case == "even":
        kernel = np.ones((10, 10))
    elif case == "zero":
        kernel[:] = 0
    elif case == "invalid_boundary":
        options["boundary"] = "invalid"
    elif case == "invalid_nan":
        options["nan_treatment"] = "invalid"
    elif case == "wrong_dimension":
        kernel = np.ones(101)
    elif case == "boundary_none_too_large":
        array = np.ones((3, 3000))
        options["boundary"] = None
    elif case == "extreme":
        array[:] = 1e200
    elif case == "nan_fill":
        options["fill_value"] = np.nan
    elif case == "explicit_mask":
        options["mask"] = np.zeros_like(array, dtype=np.uint8)
    elif case == "kernel_array":
        array = reference.Gaussian2DKernel(2)
        kernel = reference.Gaussian2DKernel(2)
    elif case == "list":
        array = array.tolist()
    elif case == "tiny":
        array[:] = 1e-200

    def capture(function):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                output = function(array, kernel, **options)
                exception = None
            except Exception as error:
                output, exception = None, (type(error), str(error))
        return output, exception, [(type(w.message), str(w.message)) for w in caught]

    expected, error, warning_list = capture(reference.convolve)
    calls = []

    def spy(*args, **kwargs):
        calls.append(True)
        return reference.convolve(*args, **kwargs)

    monkeypatch.setattr(fast, "_reference_convolve", spy)
    actual, actual_error, actual_warnings = capture(fast.convolve)
    assert calls == [True]
    assert actual_error == error
    assert actual_warnings == warning_list
    if error is None:
        if isinstance(expected, reference.Kernel):
            assert_array_equal(actual.array, expected.array)
        else:
            assert_array_equal(actual, expected)


def test_large_finite_case_really_accelerated(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Reference fallback unexpectedly used")

    monkeypatch.setattr(fast, "_reference_convolve", forbidden)
    result = fast.convolve(np.ones((170, 160)), np.ones((9, 11)), boundary="extend")
    assert_allclose(result, 1, atol=2e-15)


def test_backend_and_dispatch():
    from rastropy import capture_dispatch, use_backend

    array = np.ones((170, 160))
    kernel = np.ones((9, 11))
    with capture_dispatch() as counts:
        fast.convolve(array, kernel)
        with use_backend("astropy"):
            expected = reference.convolve(array, kernel)
            assert_array_equal(fast.convolve(array, kernel), expected)
    assert (
        sum(
            n
            for (op, backend, reason), n in counts.items()
            if op == "convolve" and backend == "rust"
        )
        == 1
    )
    assert (
        sum(
            n
            for (op, backend, reason), n in counts.items()
            if op == "convolve" and backend == "astropy"
        )
        == 1
    )


def test_native_crop_validation():
    from rastropy import _native

    with pytest.raises(ValueError, match="crop exceeds"):
        _native.convolve_fft(np.ones((8, 8)), np.ones((3, 3)), [3, 3], [8, 8])
    with pytest.raises(ValueError, match="matching"):
        _native.convolve_fft(np.ones((8, 8)), np.ones((3,)), [1, 1], [8, 8])
    with pytest.raises(ValueError, match="C-contiguous"):
        _native.convolve_fft(np.ones((8, 8))[:, ::2], np.ones((3, 3)), [1, 1], [8, 4])


def test_custom_numpy_error_policy_uses_reference(monkeypatch):
    calls = []

    def spy(*args, **kwargs):
        calls.append(True)
        return reference.convolve(*args, **kwargs)

    monkeypatch.setattr(fast, "_reference_convolve", spy)
    with np.errstate(under="raise"):
        assert_allclose(
            fast.convolve(np.ones((170, 160)), np.ones((9, 11))),
            reference.convolve(np.ones((170, 160)), np.ones((9, 11))),
        )
    assert calls == [True]


def test_deep_import_keeps_accelerated_package_function():
    import subprocess
    import sys

    code = """
import importlib
import astropy.convolution as a
import rastropy.convolution as r
accelerated = r.convolve
reference = a.convolve
original = importlib.import_module("astropy.convolution.convolve")
alias = importlib.import_module("rastropy.convolution.convolve")
assert r.convolve is accelerated
assert a.convolve is reference
assert alias is not original
assert alias.__name__ == "rastropy.convolution.convolve"
assert alias.__spec__.name == "rastropy.convolution.convolve"
assert alias.convolve is accelerated
assert alias.convolve_fft is original.convolve_fft
assert original.__name__ == original.__spec__.name == "astropy.convolution.convolve"
from rastropy.convolution import convolve
assert convolve is accelerated
"""
    subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True)


@pytest.mark.parametrize(
    "shape,kshape", [((25001,), (81,)), ((170, 160), (9, 11)), ((30, 29, 28), (5, 5, 5))]
)
@pytest.mark.parametrize("boundary", [None, "fill", "wrap", "extend"])
@pytest.mark.parametrize("normalize", [True, False])
@pytest.mark.parametrize("nan_treatment", ["interpolate", "fill"])
@pytest.mark.parametrize("preserve_nan", [True, False])
@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_sparse_nan_and_explicit_mask_parity(
    shape, kshape, boundary, normalize, nan_treatment, preserve_nan, dtype
):
    from rastropy import capture_dispatch

    rng = np.random.default_rng(90123)
    array = rng.normal(100, 5, shape).astype(dtype)
    array.flat[13::499] = np.nan
    mask = np.zeros(shape, dtype=bool)
    mask.flat[::137] = True
    kernel = rng.uniform(0.2, 1.8, kshape)
    saved_array, saved_kernel, saved_mask = array.copy(), kernel.copy(), mask.copy()
    options = dict(
        boundary=boundary,
        fill_value=2.5,
        normalize_kernel=normalize,
        nan_treatment=nan_treatment,
        preserve_nan=preserve_nan,
        mask=mask,
    )
    with warnings.catch_warnings(record=True) as expected_warnings:
        warnings.simplefilter("always")
        expected = reference.convolve(array, kernel, **options)
    with capture_dispatch() as counts, warnings.catch_warnings(record=True) as actual_warnings:
        warnings.simplefilter("always")
        actual = fast.convolve(array, kernel, **options)
    assert not expected_warnings and not actual_warnings
    assert {backend for (op, backend, reason) in counts} == {"rust"}
    assert actual.dtype == expected.dtype and actual.shape == expected.shape
    assert actual.flags.c_contiguous and not np.shares_memory(actual, array)
    assert_array_equal(np.isnan(actual), np.isnan(expected))
    scale_array = np.nan_to_num(array, nan=2.5)
    assert_allclose(
        actual, expected, rtol=0, atol=tolerance(scale_array, kernel, normalize), equal_nan=True
    )
    assert_array_equal(array, saved_array)
    assert_array_equal(kernel, saved_kernel)
    assert_array_equal(mask, saved_mask)


@given(
    seed=st.integers(0, 2**32 - 1),
    boundary=st.sampled_from([None, "fill", "extend", "wrap"]),
    normalize=st.booleans(),
    preserve=st.booleans(),
)
@settings(max_examples=25, deadline=None)
def test_random_nan_interpolation(seed, boundary, normalize, preserve):
    rng = np.random.default_rng(seed)
    array = rng.normal(0, 3, (170, 160))
    array[rng.random(array.shape) < 0.01] = np.nan
    mask = rng.random(array.shape) < 0.01
    kernel = rng.uniform(0.1, 1, (9, 11))
    options = dict(boundary=boundary, mask=mask, preserve_nan=preserve, normalize_kernel=normalize)
    result = fast.convolve(array, kernel, **options)
    expected = reference.convolve(array, kernel, **options)
    assert_array_equal(np.isnan(result), np.isnan(expected))
    assert_allclose(
        result,
        expected,
        rtol=0,
        atol=tolerance(np.nan_to_num(array), kernel, normalize),
        equal_nan=True,
    )


def test_interpolation_matches_explicit_weighted_sum_identity():
    rng = np.random.default_rng(113)
    array = rng.normal(4, 0.3, 25001)
    array[0::83] = np.nan
    kernel = rng.uniform(0.3, 1, 81)
    mask = np.zeros(array.shape, dtype=bool)
    mask[17::293] = True
    fill = 2.5
    actual = fast.convolve(array, kernel, mask=mask, fill_value=fill)
    for pixel in (0, 1, 40, 100, 15001, 25000):
        numerator = denominator = 0.0
        for tap, weight in enumerate(kernel):
            source = pixel + kernel.size // 2 - tap
            if source < 0 or source >= array.size:
                value = fill
            elif mask[source] or np.isnan(array[source]):
                continue
            else:
                value = array[source]
            numerator += weight * value
            denominator += weight
        assert_allclose(actual[pixel], numerator / denominator, atol=2e-13, rtol=0)


@pytest.mark.parametrize("nan_treatment", ["interpolate", "fill"])
@pytest.mark.parametrize("preserve", [False, True])
def test_readonly_noncontiguous_integer_mask_image(nan_treatment, preserve):
    rng = np.random.default_rng(2378)
    array = rng.integers(-100, 100, (170, 320), dtype=np.int32)[:, ::2]
    array.flags.writeable = False
    mask = np.zeros((340, 160), dtype=bool)[::2]
    mask[::13, ::17] = True
    mask.flags.writeable = False
    kernel = np.ones((9, 11))[:, ::-1]
    options = dict(mask=mask, preserve_nan=preserve, nan_treatment=nan_treatment)
    expected = reference.convolve(array, kernel, **options)
    actual = fast.convolve(array, kernel, **options)
    assert actual.dtype == np.float64
    assert_array_equal(np.isnan(actual), np.isnan(expected))
    assert_allclose(actual, expected, atol=2e-12)


@pytest.mark.parametrize("preserve", [False, True])
def test_all_nan_fill_path(preserve):
    from rastropy import capture_dispatch

    array = np.full((170, 160), np.nan)
    kernel = np.ones((9, 11))
    options = dict(nan_treatment="fill", fill_value=1.25, preserve_nan=preserve)
    with capture_dispatch() as counts:
        actual = fast.convolve(array, kernel, **options)
    assert {backend for (op, backend, reason) in counts} == {"rust"}
    assert_allclose(actual, reference.convolve(array, kernel, **options), atol=1e-13)


def test_tiny_interpolation_support_delegates_without_warning_changes(monkeypatch):
    from rastropy import capture_dispatch

    array = np.ones((170, 160))
    array[85, 80] = np.nan
    kernel = np.zeros((9, 11))
    kernel[4, 5], kernel[4, 6] = 0.99, 0.01
    expected = reference.convolve(array, kernel)
    calls = []

    def spy(*a, **kw):
        calls.append(True)
        return reference.convolve(*a, **kw)

    monkeypatch.setattr(fast, "_reference_convolve", spy)
    with capture_dispatch() as counts, warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        actual = fast.convolve(array, kernel)
    assert calls == [True] and not caught
    assert {backend for (op, backend, reason) in counts} == {"astropy"}
    assert_array_equal(actual, expected)


def test_custom_kernel_property_is_only_accessed_by_reference():
    accesses = []

    class CustomKernel(reference.Kernel2D):
        @property
        def array(self):
            accesses.append(True)
            return super().array

    kernel = CustomKernel(array=np.ones((9, 11)))
    image = np.ones((170, 160))
    accesses.clear()
    expected = reference.convolve(image, kernel)
    reference_count = len(accesses)
    accesses.clear()
    actual = fast.convolve(image, kernel)
    assert len(accesses) == reference_count
    assert_array_equal(actual, expected)


def test_weighted_native_validation():
    from rastropy import _native

    image = np.ones((8, 8))
    kernel = np.ones((3, 3))
    with pytest.raises(ValueError, match="identical shapes"):
        _native.convolve_fft_weighted(image, np.ones((4, 4)), kernel, [1, 1], [8, 8], 9.0, 0.05)
    with pytest.raises(ValueError, match="positive finite support"):
        _native.convolve_fft_weighted(image, image, kernel, [1, 1], [8, 8], 0.0, 0.05)
    with pytest.raises(ValueError, match="finite values"):
        _native.convolve_fft_weighted(
            image, np.full((8, 8), np.nan), kernel, [1, 1], [8, 8], 9.0, 0.05
        )


def test_zero_fill_exterior_is_valid_interpolation_support():
    from rastropy import capture_dispatch

    image = np.ones((170, 160))
    image[0, 0] = np.nan
    kernel = np.ones((9, 11))
    with capture_dispatch() as counts:
        actual = fast.convolve(image, kernel)
    # 30 image pixels in the corner footprint, one missing; 69 exterior
    # zero-valued pixels remain valid. Numerator=29, denominator=98.
    assert_allclose(actual[0, 0], 29 / 98, rtol=0, atol=2e-15)
    assert {backend for (op, backend, reason) in counts} == {"rust"}
    assert_allclose(actual, reference.convolve(image, kernel), atol=2e-14)


def test_nan_interpolation_zero_kernel_still_requires_normalization():
    image = np.ones((170, 160))
    image[0, 0] = np.nan
    kernel = np.zeros((9, 11))
    for normalize in (False, True):
        with pytest.raises(ValueError) as expected:
            reference.convolve(image, kernel, normalize_kernel=normalize)
        with pytest.raises(ValueError) as actual:
            fast.convolve(image, kernel, normalize_kernel=normalize)
        assert str(actual.value) == str(expected.value)


@pytest.mark.parametrize("boundary", [None, "fill", "wrap", "extend"])
def test_empty_rectangular_support_skips_fft_work(boundary, monkeypatch):
    image = np.ones((128, 128))
    image[32:96, 32:96] = np.nan
    kernel = np.ones((17, 17))

    def forbidden(*args, **kwargs):
        raise AssertionError("Empty interpolation support should select reference before FFT")

    import rastropy.convolution as module

    monkeypatch.setattr(module._native, "convolve_fft_weighted", forbidden)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        actual = module.convolve(image, kernel, boundary=boundary)
    with warnings.catch_warnings(record=True) as reference_warnings:
        warnings.simplefilter("always")
        expected = module._reference_convolve(image, kernel, boundary=boundary)
    np.testing.assert_array_equal(actual, expected)
    assert [(w.category, str(w.message)) for w in caught] == [
        (w.category, str(w.message)) for w in reference_warnings
    ]
