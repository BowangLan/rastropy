"""Reject equal-valued outputs with different observable array storage."""

from pathlib import Path

import numpy as np
import pytest
from astropy import units as u
from astropy.table import Column, MaskedColumn, Table

from benchmarks import run


@pytest.fixture(scope="module")
def check():
    expected_path = Path(__file__).resolve().parents[1] / "benchmarks" / "run.py"
    assert Path(run.__file__).resolve() == expected_path
    return run.assert_parity


def wrapper(kind):
    data = np.arange(8, dtype=np.float64)
    if kind == "quantity":
        return u.Quantity(data, u.m)
    if kind == "column":
        return Column(data, name="flux", unit=u.Jy, meta={"origin": "fixture"})
    if kind == "masked":
        return np.ma.array(data, mask=[False, True] * 4)
    return data


@pytest.mark.parametrize("kind", ["array", "quantity", "column", "masked"])
def test_equal_bits_different_original_wrapper_ownership_is_rejected(check, kind):
    # ndarray.copy preserves the subclass while creating its own data buffer;
    # view preserves values/type/unit but loses ownership. Quantity.value and
    # np.asarray would turn both into nonowning views and hide this difference.
    expected = np.ndarray.copy(wrapper(kind))
    actual = expected.view()
    assert type(actual) is type(expected)
    assert expected.flags.owndata and not actual.flags.owndata
    np.testing.assert_array_equal(np.asarray(actual), np.asarray(expected))
    with pytest.raises(AssertionError, match="array flag mismatch: OWNDATA"):
        check(actual, expected, 0, 0)


def test_ownership_difference_changes_real_postreturn_resize_behavior(check):
    expected = np.arange(8, dtype=np.int64)
    actual = np.arange(8, dtype=np.int64).view()
    with pytest.raises(AssertionError, match="OWNDATA"):
        check(actual, expected, 0, 0)
    with pytest.raises(ValueError, match="own its data"):
        actual.resize(11, refcheck=False)
    expected.resize(11, refcheck=False)
    np.testing.assert_array_equal(expected[-3:], [0, 0, 0])


def test_same_logical_values_c_vs_fortran_storage_is_rejected(check):
    expected = np.arange(12, dtype=np.float64).reshape(3, 4).copy(order="C")
    actual = expected.copy(order="F")
    np.testing.assert_array_equal(actual, expected)
    assert actual.shape == expected.shape and actual.flags.f_contiguous
    assert expected.flags.c_contiguous and actual.strides != expected.strides
    with pytest.raises(AssertionError, match="array strides mismatch"):
        check(actual, expected, 0, 0)


def test_equal_flags_do_not_hide_different_singleton_axis_strides(check):
    first = np.arange(6, dtype=np.int64)
    second = first.copy()
    expected = np.ndarray((1, 6), dtype="i8", buffer=first, strides=(48, 8))
    actual = np.ndarray((1, 6), dtype="i8", buffer=second, strides=(128, 8))
    names = ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
    assert tuple(actual.flags[name] for name in names) == tuple(
        expected.flags[name] for name in names
    )
    np.testing.assert_array_equal(actual, expected)
    with pytest.raises(AssertionError, match="array strides mismatch"):
        check(actual, expected, 0, 0)


def test_writeability_difference_is_rejected(check):
    expected = np.arange(8, dtype=np.float64)
    actual = expected.copy()
    actual.flags.writeable = False
    with pytest.raises(AssertionError, match="array flag mismatch: WRITEABLE"):
        check(actual, expected, 0, 0)


def test_alignment_difference_is_rejected_without_ownership_difference(check):
    expected = np.ndarray(8, dtype="f8", buffer=bytearray(64))
    actual = np.ndarray(8, dtype="f8", buffer=bytearray(65), offset=1)
    expected[:] = actual[:] = np.arange(8)
    assert not actual.flags.owndata and not expected.flags.owndata
    assert expected.flags.aligned and not actual.flags.aligned
    with pytest.raises(AssertionError, match="array flag mismatch: ALIGNED"):
        check(actual, expected, 0, 0)


def test_dtype_equality_does_not_hide_different_metadata(check):
    left_dtype = np.dtype("f8", metadata={"frame": "ICRS"})
    right_dtype = np.dtype("f8", metadata={"frame": "Galactic"})
    assert left_dtype == right_dtype
    actual = np.array([1.0, 2.0], dtype=left_dtype)
    expected = np.array([1.0, 2.0], dtype=right_dtype)
    with pytest.raises(AssertionError, match="array dtype metadata mismatch"):
        check(actual, expected, 0, 0)


@pytest.mark.parametrize("kind", ["array", "quantity", "column", "masked"])
def test_matching_ordinary_wrapper_storage_passes(check, kind):
    seed = wrapper(kind)
    check(np.ndarray.copy(seed), np.ndarray.copy(seed), 0, 0)


def test_matching_columns_masks_tables_and_readonly_arrays_pass(check):
    actual = Table()
    expected = Table()
    for table in (actual, expected):
        table["flux"] = MaskedColumn(
            [1.0, 2.0, 3.0], mask=[False, True, False], unit=u.Jy, meta={"source": "same"}
        )
    check(actual, expected, 0, 0)
    left = np.arange(4.0)
    right = left.copy()
    left.flags.writeable = right.flags.writeable = False
    check(left, right, 0, 0)


def test_matching_plain_dtype_metadata_passes(check):
    left = np.array([1.0, 2.0], dtype=np.dtype("f8", metadata={"frame": "ICRS"}))
    right = np.array([1.0, 2.0], dtype=np.dtype("f8", metadata={"frame": "ICRS"}))
    check(left, right, 0, 0)


def test_ambiguous_two_element_metadata_equality_fails_closed(check):
    left = np.array([1.0], dtype=np.dtype("f8", metadata={"labels": np.array([1, 2])}))
    right = np.array([1.0], dtype=np.dtype("f8", metadata={"labels": np.array([1, 2])}))
    with pytest.raises(AssertionError, match="unsupported array dtype metadata equality"):
        check(left, right, 0, 0)


def test_equal_mask_values_do_not_hide_different_mask_storage(check):
    values = np.arange(12.0).reshape(3, 4)
    mask = values % 2 == 0
    expected = np.ma.array(values.copy(), mask=mask.copy(order="C"), copy=False)
    actual = np.ma.array(values.copy(), mask=mask.copy(order="F"), copy=False)
    np.testing.assert_array_equal(np.ma.getmaskarray(actual), np.ma.getmaskarray(expected))
    with pytest.raises(AssertionError, match="array strides mismatch"):
        check(actual, expected, 0, 0)


def test_all_false_mask_does_not_hide_nomask_representation_change(check):
    expected = np.ma.array(np.arange(4.0), mask=np.ma.nomask)
    actual = np.ma.array(np.arange(4.0), mask=np.zeros(4, dtype=bool))
    np.testing.assert_array_equal(np.ma.getmaskarray(actual), np.ma.getmaskarray(expected))
    with pytest.raises(AssertionError, match="mask representation type mismatch"):
        check(actual, expected, 0, 0)
