"""Staged private/reference checks; Root must build and execute separately."""

import sys

import numpy as np
import pytest
from astropy.timeseries.downsample import nanmean_reduceat

from rastropy import _native


def raw_array(words, dtype):
    dtype = np.dtype(dtype)
    order = (
        sys.byteorder if dtype.byteorder == "=" else "little" if dtype.byteorder == "<" else "big"
    )
    raw = b"".join(int(word).to_bytes(dtype.itemsize, order) for word in words)
    return np.frombuffer(raw, dtype=dtype).copy()


def words_for(width):
    if width == 4:
        return {
            "one": 0x3F800000,
            "two": 0x40000000,
            "large": 0x4C800000,
            "sign": 0x80000000,
            "nan": 0x7FC01234,
            "negative_nan": 0xFFC00001,
            "inf": 0x7F800000,
            "snan": 0x7F800001,
        }
    return {
        "one": 0x3FF0000000000000,
        "two": 0x4000000000000000,
        "large": 0x4360000000000000,
        "sign": 0x8000000000000000,
        "nan": 0x7FF8000000001234,
        "negative_nan": 0xFFF8000000000001,
        "inf": 0x7FF0000000000000,
        "snan": 0x7FF0000000000001,
    }


def oracle(values, starts, mask):
    missing = np.isnan(values)
    if mask is not None:
        missing |= mask
    filled = values.copy()
    filled[missing] = 0
    counts = np.add.reduceat(~missing, starts)
    return np.add.reduceat(filled, starts), counts, bool(missing.any())


def assert_case(values, starts, mask=None):
    before = (values.tobytes(), starts.tobytes(), None if mask is None else mask.tobytes())
    expected_sums, expected_counts, expected_missing = oracle(values, starts, mask)
    actual = _native.default_nanmean_prepare(values, starts, mask)
    assert type(actual) is tuple and len(actual) == 3
    sums, counts, any_missing = actual
    assert type(sums) is type(counts) is np.ndarray
    assert sums.dtype == np.dtype("f" + str(values.itemsize))
    assert counts.dtype == np.dtype(np.intp)
    assert sums.flags.c_contiguous and sums.flags.aligned and counts.flags.c_contiguous
    assert type(any_missing) is bool and any_missing is expected_missing
    assert sums.tobytes() == expected_sums.astype(sums.dtype, copy=False).tobytes()
    assert counts.tobytes() == expected_counts.astype(np.intp, copy=False).tobytes()
    assert not np.shares_memory(sums, values) and not np.shares_memory(counts, starts)
    assert (values.tobytes(), starts.tobytes(), None if mask is None else mask.tobytes()) == before
    if mask is None:
        # Finish with genuine NumPy operations, preserving the separate default
        # float32 sums -> float64 quotient rule. No cast to input dtype here.
        finished = sums / np.maximum(counts, 1)
        if any_missing:
            finished[counts <= 0] = np.nan
        expected = nanmean_reduceat(values, starts)
        assert finished.dtype == expected.dtype == np.dtype("f8")
        assert finished.tobytes() == expected.tobytes()
    return actual


@pytest.mark.parametrize("dtype", ["=f4", "<f4", ">f4", "=f8", "<f8", ">f8"])
@pytest.mark.parametrize("pattern", ["tree", "nan_first", "negative_zero", "all_nan", "mixed"])
def test_pinned_default_tree_nan_positions_endian_and_signed_zero(dtype, pattern):
    words = words_for(np.dtype(dtype).itemsize)
    patterns = {
        "tree": [words["large"], words["large"] | words["sign"], words["one"]],
        "nan_first": [words["nan"], words["large"] | words["sign"], words["large"], words["one"]],
        "negative_zero": [words["sign"]] * 17,
        "all_nan": [words["nan"], words["negative_nan"], words["nan"]],
        "mixed": [words["one"], words["nan"], words["two"], words["negative_nan"], words["sign"]],
    }
    values = raw_array(patterns[pattern], dtype)
    assert_case(values, np.array([0], dtype=np.intp))
    assert_case(values, np.arange(len(values), dtype=np.intp))


@pytest.mark.parametrize("dtype", [">f4", ">f8"])
@pytest.mark.parametrize("length", [8, 9, 128, 129, 130, 4097, 8193, 16384, 65536])
def test_tail_pairwise_thresholds_and_long_groups(dtype, length):
    words = words_for(np.dtype(dtype).itemsize)
    pattern = [words["large"], words["large"] | words["sign"], words["one"], words["nan"]]
    values = raw_array((pattern * ((length + 3) // 4))[:length], dtype)
    assert_case(values, np.array([0], dtype=np.intp))


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
@pytest.mark.parametrize("mask_case", ["absent", "all_false", "some", "all_true"])
def test_optional_mask_global_missingness_and_whole_column_counts(dtype, mask_case):
    words = words_for(np.dtype(dtype).itemsize)
    values = raw_array([words["sign"], words["one"], words["two"], words["one"]], dtype)
    mask = {
        "absent": None,
        "all_false": np.zeros(4, dtype=bool),
        "some": np.array([False, True, False, True]),
        "all_true": np.ones(4, dtype=bool),
    }[mask_case]
    _, counts, missing = assert_case(values, np.array([0, 1, 3], dtype=np.intp), mask)
    assert missing is (mask_case in ("some", "all_true"))
    if mask_case == "all_true":
        assert counts.tolist() == [0, 0, 0]


def test_each_call_returns_fresh_outputs():
    values = np.array([-0.0, 1.0, 2.0])
    starts = np.array([0, 1], dtype=np.intp)
    one = _native.default_nanmean_prepare(values, starts)
    two = _native.default_nanmean_prepare(values, starts)
    one[0][:] = 9
    one[1][:] = 9
    assert two[0].tobytes() == np.array([-0.0, 3.0]).tobytes()
    assert two[1].tolist() == [1, 2]


@pytest.mark.parametrize("dtype", [">f4", ">f8"])
@pytest.mark.parametrize("bad", ["inf", "snan", "subnormal"])
def test_late_unsupported_bits_decline_even_when_masked(dtype, bad):
    words = words_for(np.dtype(dtype).itemsize)
    invalid = 1 if bad == "subnormal" else words[bad]
    values = raw_array([words["large"], words["one"], invalid], dtype)
    before = values.tobytes()
    assert (
        _native.default_nanmean_prepare(
            values, np.array([0, 2], dtype=np.intp), np.array([False, False, True])
        )
        is None
    )
    assert values.tobytes() == before


@pytest.mark.parametrize("byte", [2, 128, 255])
def test_noncanonical_bool_storage_declines_without_rust_bool_reference(byte):
    mask = np.array([0, byte], dtype=np.uint8).view(np.bool_)
    before = mask.tobytes()
    assert _native.default_nanmean_prepare(np.ones(2), np.array([0], dtype=np.intp), mask) is None
    assert mask.tobytes() == before


@pytest.mark.parametrize("starts", [[], [1], [0, 0], [0, -1], [0, 3], [0, 2, 1]])
def test_unsupported_partitions_decline(starts):
    assert _native.default_nanmean_prepare(np.ones(3), np.array(starts, dtype=np.intp)) is None


def test_empty_arrays_decline():
    assert (
        _native.default_nanmean_prepare(np.array([], dtype=float), np.array([], dtype=np.intp))
        is None
    )


def test_private_structural_failures_are_value_errors():
    class Subclass(np.ndarray):
        pass

    starts = np.array([0], dtype=np.intp)
    unaligned = np.ndarray((3,), dtype="f8", buffer=bytearray(25), offset=1)
    metadata = np.ones(3, dtype=np.dtype("f8", metadata={"private": "unsupported"}))
    for bad in [
        np.ones(3, dtype=int),
        np.ones((1, 3)),
        np.ones(6)[::2],
        unaligned,
        metadata,
        np.ones(3).view(Subclass),
        [1.0, 2.0, 3.0],
    ]:
        with pytest.raises(ValueError):
            _native.default_nanmean_prepare(bad, starts)
    for bad in [np.array([0.0]), np.array([[0]], dtype=np.intp), starts.view(Subclass)]:
        with pytest.raises(ValueError):
            _native.default_nanmean_prepare(np.ones(3), bad)
    for mask in [
        np.zeros(2, dtype=bool),
        np.zeros(3, dtype=np.uint8),
        np.zeros((1, 3), dtype=bool),
    ]:
        with pytest.raises(ValueError):
            _native.default_nanmean_prepare(np.ones(3), starts, mask)
