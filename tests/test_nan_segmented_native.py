"""Staged native segmented NaN contracts; Root must build before execution."""

import types
import warnings

import numpy as np
import pytest
from astropy.timeseries.downsample import reduceat as original_reduceat

from rastropy import _native


def kernel(dtype):
    name = (
        "segmented_nan_reduce_f32" if np.dtype(dtype).itemsize == 4 else "segmented_nan_reduce_f64"
    )
    return getattr(_native, name)


def warning_rows(caught):
    return [(type(row.message), str(row.message), row.filename, row.lineno) for row in caught]


def repaired(values, starts, operation):
    function = getattr(np, operation)
    result = kernel(values.dtype)(values, starts, operation, allow_all_nan=True)
    assert result is not None
    output, all_nan = result
    assert type(output) is type(all_nan) is np.ndarray
    assert output.dtype == values.dtype and output.shape == (starts.size,)
    assert all_nan.dtype == np.dtype(np.intp) and all_nan.ndim == 1
    assert output.flags.c_contiguous and output.flags.aligned
    assert all_nan.flags.c_contiguous and all_nan.flags.aligned
    output = output.copy()
    for index in all_nan:
        begin = starts[index]
        end = starts[index + 1] if index + 1 < starts.size else values.size
        # Only the literal original helper supplies public all-NaN bits/warnings.
        scalar = original_reduceat(values[begin:end], np.array([0], np.intp), function)
        output[index] = scalar[0]
    return output, all_nan


def test_native_functions_are_present_and_cannot_silently_skip_old_binary():
    for name in ("segmented_nan_reduce_f64", "segmented_nan_reduce_f32"):
        function = getattr(_native, name)
        assert type(function) is types.BuiltinFunctionType
        assert function.__self__ is _native


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("operation", ["nanmean", "nanmedian"])
def test_all_nan_policy_defaults_to_whole_column_decline(dtype, operation):
    values = np.array([1, 2, np.nan, np.nan], dtype=dtype)
    starts = np.array([0, 2], np.intp)
    assert kernel(dtype)(values, starts, operation) is None
    assert kernel(dtype)(values, starts, operation, allow_all_nan=False) is None
    output, groups = kernel(dtype)(values, starts, operation, allow_all_nan=True)
    assert groups.tolist() == [1]
    assert np.isnan(output[1])


def test_all_nan_permission_is_exact_keyword_only_bool_without_coercion():
    class Hook:
        called = False

        def __bool__(self):
            self.called = True
            raise AssertionError("bool coercion executed")

    hook = Hook()
    fn = _native.segmented_nan_reduce_f64
    values, starts = np.array([1.0, np.nan]), np.array([0], np.intp)
    for permission in [None, 0, 1, np.bool_(True), hook]:
        with pytest.raises(ValueError):
            fn(values, starts, "nanmedian", allow_all_nan=permission)
    with pytest.raises(TypeError):
        fn(values, starts, "nanmedian", True)
    assert not hook.called


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("operation", ["nanmean", "nanmedian"])
@pytest.mark.parametrize("size", [1, 2, 7, 8, 127, 128, 129, 4095, 4096, 4097, 65536])
def test_reference_bits_across_pairwise_boundaries(dtype, operation, size):
    values = np.array([(i % 31) - 15.25 for i in range(size)], dtype=dtype)
    values[1::3] = np.nan
    starts = np.array([0], dtype=np.intp)
    before = values.tobytes(), starts.tobytes()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        expected = original_reduceat(values, starts, getattr(np, operation))
        actual, _ = repaired(values, starts, operation)
    assert actual.dtype == expected.dtype
    assert actual.tobytes() == expected.tobytes()
    assert before == (values.tobytes(), starts.tobytes())


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("operation", ["nanmean", "nanmedian"])
def test_multigroup_partition_offsets_and_exact_reference_outputs(dtype, operation):
    widths = [1, 2, 7, 8, 127, 128, 129, 4095, 4096, 4097, 65536]
    starts = np.array([0] + list(np.cumsum(widths[:-1])), dtype=np.intp)
    values = np.array([(i % 47) - 23.125 for i in range(sum(widths))], dtype=dtype)
    values[5::11] = np.nan
    expected = original_reduceat(values, starts, getattr(np, operation))
    actual, all_nan = repaired(values, starts, operation)
    assert all_nan.size == 0
    assert actual.tobytes() == expected.tobytes()


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("operation", ["nanmean", "nanmedian"])
@pytest.mark.parametrize("size", [4097, 65536])
def test_large_groups_with_wide_exponents_and_cancellation(dtype, operation, size):
    generator = np.random.default_rng(200)
    bound = 80 if dtype is np.float32 else 300
    mantissa = generator.choice([-1.75, -1.25, -1.0, 1.0, 1.25, 1.75], size=size)
    exponent = generator.integers(-bound, bound + 1, size=size)
    values = np.ldexp(mantissa, exponent).astype(dtype)
    values[5::11] = np.nan
    starts = np.array([0], np.intp)
    expected = original_reduceat(values, starts, getattr(np, operation))
    actual, groups = repaired(values, starts, operation)
    assert groups.size == 0 and actual.tobytes() == expected.tobytes()


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("operation", ["nanmean", "nanmedian"])
def test_all_nan_replay_retains_payload_bits_warning_location_and_order(dtype, operation):
    uint = np.uint32 if dtype is np.float32 else np.uint64
    nan_bits = (
        [0x7FC00012, 0xFFC00167]
        if dtype is np.float32
        else [0x7FF8000000000012, 0xFFF8000000000167]
    )
    nans = np.array(nan_bits, dtype=uint).view(dtype)
    values = np.array([nans[0], nans[1], 4, 2, nans[0], nans[1]], dtype=dtype)
    starts = np.array([0, 2, 4], np.intp)
    with warnings.catch_warnings(record=True) as expected_warnings:
        warnings.simplefilter("always", RuntimeWarning)
        expected = original_reduceat(values, starts, getattr(np, operation))
    with warnings.catch_warnings(record=True) as actual_warnings:
        warnings.simplefilter("always", RuntimeWarning)
        actual, all_nan = repaired(values, starts, operation)
    assert all_nan.tolist() == [0, 2]
    assert actual.tobytes() == expected.tobytes()
    assert warning_rows(actual_warnings) == warning_rows(expected_warnings)


@pytest.mark.parametrize("dtype,big", [(np.float32, 1e8), (np.float64, 1e16)])
def test_nanmean_uses_zero_filled_positions_and_does_not_compact(dtype, big):
    values = np.array([big, np.nan, 1, -big, 1, 1, 1, 1, 1], dtype=dtype)
    result, all_nan = kernel(dtype)(values, np.array([0], np.intp), "nanmean")
    expected = original_reduceat(values, np.array([0], np.intp), np.nanmean)
    compact = np.nanmean(values[~np.isnan(values)])
    assert all_nan.size == 0
    assert result.tobytes() == expected.tobytes()
    assert result[0] == dtype(0.625) and compact == dtype(0.5)


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("operation", ["nanmean", "nanmedian"])
def test_signed_zero_and_fresh_readonly_input_ownership(dtype, operation):
    values = np.array([-0.0, np.nan, -0.0, -0.0], dtype=dtype)
    starts = np.array([0, 2], np.intp)
    before = values.tobytes(), starts.tobytes()
    values.flags.writeable = starts.flags.writeable = False
    result, all_nan = kernel(dtype)(values, starts, operation)
    expected = original_reduceat(values, starts, getattr(np, operation))
    assert result.tobytes() == expected.tobytes()
    assert not np.signbit(result).any()
    assert result.flags.writeable and all_nan.flags.writeable
    assert not np.shares_memory(result, values) and not np.shares_memory(result, starts)
    assert not np.shares_memory(all_nan, starts) and not np.shares_memory(result, all_nan)
    result[0] = 99
    fresh = kernel(dtype)(values, starts, operation)[0]
    assert fresh.tobytes() == expected.tobytes()
    assert before == (values.tobytes(), starts.tobytes())


@pytest.mark.parametrize("starts", [[], [1], [0, 0], [0, -1], [0, 5], [0, 3, 2]])
def test_invalid_partitions_are_declined_for_public_original_fallback(starts):
    assert (
        _native.segmented_nan_reduce_f64(
            np.arange(5, dtype=np.float64), np.array(starts, np.intp), "nanmean"
        )
        is None
    )


def test_empty_and_row_or_group_resource_domain():
    fn = _native.segmented_nan_reduce_f64
    assert fn(np.empty(0), np.empty(0, np.intp), "nanmean") is None
    assert fn(np.ones(4097), np.array([0], np.intp), "nanmean") is not None
    # Valid NumPy buffers; unsupported shapes must decline before reading or
    # touching the large uninitialized payload pages.
    assert fn(np.empty(10_000_001), np.array([0], np.intp), "nanmean") is None
    assert fn(np.empty(1_000_001), np.empty(1_000_001, np.intp), "nanmean") is None


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("operation", ["nanmean", "nanmedian"])
def test_unsafe_content_declines_whole_column_without_warning(dtype, operation):
    uint = np.uint32 if dtype is np.float32 else np.uint64
    bad_bits = (
        [0x7F800000, 0xFF800000, 0x7F800001, 1, 0x80000001]
        if dtype is np.float32
        else [0x7FF0000000000000, 0xFFF0000000000000, 0x7FF0000000000001, 1, 0x8000000000000001]
    )
    for bits in bad_bits:
        values = np.array([1, 2, 3], dtype=dtype)
        values.view(uint)[-1] = bits
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            assert kernel(dtype)(values, np.array([0, 2], np.intp), operation) is None
        assert caught == []
    for bad in [1e31, 1e-31] if dtype is np.float32 else [1e101, 1e-101]:
        assert kernel(dtype)(np.array([1, bad], dtype), np.array([0], np.intp), operation) is None


def test_float32_cancelled_mean_with_subnormal_result_is_declined():
    values = np.zeros(4096, dtype=np.float32)
    values[0] = np.float32(1e-30)
    values[1] = -np.nextafter(values[0], np.float32(np.inf))
    assert _native.segmented_nan_reduce_f32(values, np.array([0], np.intp), "nanmean") is None


@pytest.mark.parametrize(
    "case",
    [
        "values_rank",
        "starts_rank",
        "values_dtype",
        "starts_dtype",
        "values_stride",
        "starts_stride",
        "values_unaligned",
        "starts_unaligned",
        "values_endian",
        "starts_endian",
    ],
)
def test_private_buffer_failures_raise_value_error(case):
    values = np.ones(8, np.float64)
    starts = np.array([0, 4], np.intp)
    if case == "values_rank":
        values = values.reshape(2, 4)
    elif case == "starts_rank":
        starts = starts.reshape(1, 2)
    elif case == "values_dtype":
        values = values.astype(np.float32)
    elif case == "starts_dtype":
        starts = starts.astype(np.int32 if starts.itemsize == 8 else np.int64)
    elif case == "values_stride":
        values = values[::2]
    elif case == "starts_stride":
        starts = np.arange(4, dtype=np.intp)[::2]
    elif case == "values_unaligned":
        values = np.ndarray((8,), np.float64, bytearray(65), offset=1)
    elif case == "starts_unaligned":
        starts = np.ndarray((2,), np.intp, bytearray(2 * starts.itemsize + 1), offset=1)
    elif case == "values_endian":
        values = values.astype(">f8" if np.little_endian else "<f8")
    elif case == "starts_endian":
        starts = starts.astype(starts.dtype.newbyteorder("S"))
    with pytest.raises(ValueError):
        _native.segmented_nan_reduce_f64(values, starts, "nanmean")


def test_private_helper_does_not_call_python_input_or_operation_coercion():
    class Hooks:
        calls = []

        def __array__(self, *args, **kwargs):
            self.calls.append("array")
            raise AssertionError

        def __str__(self):
            self.calls.append("str")
            raise AssertionError

        def __iter__(self):
            self.calls.append("iter")
            raise AssertionError

    hook = Hooks()
    values, starts = np.ones(3), np.array([0], np.intp)
    for args in [
        (hook, starts, "nanmean"),
        (values, hook, "nanmean"),
        (values, starts, hook),
        (values, starts, "mean"),
    ]:
        with pytest.raises(ValueError):
            _native.segmented_nan_reduce_f64(*args)
    assert hook.calls == []
