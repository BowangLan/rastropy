"""Native-only gap union contracts. Source staged; Root builds/runs separately."""

import types

import numpy as np
import pytest

from rastropy import _native


def kernel(keep, left, right):
    return _native.downsample_gap_keep(keep, left, right)


def original_gap_loop(times, starts, ends, keep):
    """Literal original downsample open-gap predicates, with no normalization."""
    expected = keep.copy()
    noncontiguous_bins_indices = np.where(starts[1:] > ends[:-1])[0]
    for ind in noncontiguous_bins_indices:
        delete_indices = np.where(np.logical_and(times > ends[ind], times < starts[ind + 1]))
        expected[delete_indices] = False
    return expected, noncontiguous_bins_indices


def checked_gap_call(times, starts, ends, keep):
    before = tuple(array.tobytes() for array in (times, starts, ends, keep))
    expected, gaps = original_gap_loop(times, starts, ends, keep)
    # The original longdouble comparison/search remains in NumPy.
    left = np.searchsorted(times, ends[gaps], side="right")
    right = np.searchsorted(times, starts[gaps + 1], side="left")
    endpoints_before = left.tobytes(), right.tobytes()
    actual = kernel(keep, left, right)
    assert actual is not None
    assert type(actual) is np.ndarray and actual.dtype == np.dtype(np.bool_)
    assert actual.shape == keep.shape and actual.flags.c_contiguous
    assert actual.flags.aligned and actual.flags.writeable
    assert actual.tobytes() == expected.tobytes()
    assert set(actual.view(np.uint8).tolist()) <= {0, 1}
    for array in (times, starts, ends, keep, left, right):
        assert not np.shares_memory(actual, array)
    assert before == tuple(array.tobytes() for array in (times, starts, ends, keep))
    assert endpoints_before == (left.tobytes(), right.tobytes())
    return actual


def test_new_function_cannot_silently_skip_a_stale_binary():
    function = getattr(_native, "downsample_gap_keep")
    assert type(function) is types.BuiltinFunctionType
    assert function.__self__ is _native


@pytest.mark.parametrize("pattern", ["all", "none", "mixed"])
@pytest.mark.parametrize(
    "case",
    ["strict_ties", "no_gaps", "one_bin", "empty_times", "outside_gaps", "signed_zero"],
)
def test_literal_longdouble_gap_loop_parity(case, pattern):
    if case == "strict_ties":
        times = [-2, -1, -0.0, 0.0, 0.5, 1, 1, 2, 2.5, 3, 4, 5]
        starts, ends = [-1, 1, 3], [0, 2, 4]
    elif case == "no_gaps":
        times, starts, ends = [-1, 0, 1, 1, 2, 3, 4], [0, 1, 2], [1, 2, 3]
    elif case == "one_bin":
        times, starts, ends = [-1, 0, 1, 2, 3], [0], [2]
    elif case == "empty_times":
        times, starts, ends = [], [0, 2, 4], [1, 3, 5]
    elif case == "outside_gaps":
        times, starts, ends = [0, 1], [-4, -1, 5], [-3, 2, 7]
    else:
        times, starts, ends = [-1, -0.0, 0.0, 0.0, 1], [-1, 0.0], [-0.0, 1]
    times, starts, ends = [
        np.array(values, dtype=np.longdouble) for values in (times, starts, ends)
    ]
    keep = (
        np.ones(times.size, dtype=np.bool_)
        if pattern == "all"
        else np.zeros(times.size, dtype=np.bool_)
        if pattern == "none"
        else np.arange(times.size) % 3 != 0
    )
    checked_gap_call(times, starts, ends, keep)


def test_longdouble_neighbors_are_not_rounded_through_float64():
    one = np.longdouble(1)
    lower = np.nextafter(one, np.longdouble(0))
    upper = np.nextafter(one, np.longdouble(2))
    upper2 = np.nextafter(upper, np.longdouble(2))
    if np.finfo(np.longdouble).nmant > np.finfo(np.float64).nmant:
        assert float(one) == float(upper) == float(upper2)
    times = np.array([lower, one, one, upper, upper, upper2], dtype=np.longdouble)
    starts = np.array([lower, upper2], dtype=np.longdouble)
    ends = np.array([one, upper2], dtype=np.longdouble)
    actual = checked_gap_call(times, starts, ends, np.ones(times.size, dtype=np.bool_))
    assert actual.tolist() == [True, True, True, False, False, True]


@pytest.mark.parametrize(
    "left,right",
    [
        ([], []),
        ([0], [0]),
        ([8], [8]),
        ([0], [8]),
        ([1, 2, 2, 5], [4, 4, 5, 8]),
        ([0, 2, 5], [2, 5, 8]),
        ([1, 1, 1], [7, 7, 7]),
    ],
)
def test_integer_union_duplicates_overlaps_touching_and_zero_intervals(left, right):
    keep = np.array([1, 0, 1, 1, 0, 1, 1, 1], dtype=np.bool_)
    left, right = np.array(left, np.intp), np.array(right, np.intp)
    expected = keep.copy()
    for begin, end in zip(left, right, strict=True):
        expected[begin:end] = False
    actual = kernel(keep, left, right)
    assert actual is not None and actual.tobytes() == expected.tobytes()


def test_empty_mask_and_many_zero_intervals_are_valid_and_fresh():
    keep, points = np.empty(0, np.bool_), np.zeros(17, np.intp)
    actual = kernel(keep, points, points)
    assert actual is not None and actual.shape == (0,) and actual.dtype == keep.dtype
    assert actual.flags.writeable and actual is not keep


@pytest.mark.parametrize(
    "left,right",
    [
        ([0], []),
        ([-1], [0]),
        ([3], [2]),
        ([0], [9]),
        ([3, 2], [3, 4]),
        ([0, 2], [4, 3]),
        ([0, 3, 7], [1, 4, 9]),
    ],
)
def test_all_invalid_interval_sequences_decline_without_input_mutation(left, right):
    keep = np.ones(8, np.bool_)
    left, right = np.array(left, np.intp), np.array(right, np.intp)
    before = keep.tobytes(), left.tobytes(), right.tobytes()
    assert kernel(keep, left, right) is None
    assert before == (keep.tobytes(), left.tobytes(), right.tobytes())


@pytest.mark.parametrize("bad_byte", [2, 127, 128, 255])
@pytest.mark.parametrize("cover_bad", [False, True])
def test_noncanonical_bool_storage_declines_without_reading_rust_bools(bad_byte, cover_bad):
    raw = np.array([0, 1, bad_byte, 1], dtype=np.uint8)
    keep = raw.view(np.bool_)
    assert keep.view(np.uint8)[2] == bad_byte
    left = np.array([0] if cover_bad else [], np.intp)
    right = np.array([4] if cover_bad else [], np.intp)
    before = raw.tobytes(), left.tobytes(), right.tobytes()
    # Even a bad byte that would be cleared is unsupported, never normalized.
    assert kernel(keep, left, right) is None
    assert before == (raw.tobytes(), left.tobytes(), right.tobytes())


@pytest.mark.parametrize("position", [0, 1, 2])
@pytest.mark.parametrize("kind", ["rank0", "rank2", "dtype", "strided", "subclass"])
def test_private_buffer_shape_dtype_layout_and_subclass_errors(position, kind):
    class ArraySubclass(np.ndarray):
        pass

    arguments = [np.ones(8, np.bool_), np.array([0, 4], np.intp), np.array([2, 6], np.intp)]
    value = arguments[position]
    if kind == "rank0":
        invalid = np.array(value[0], dtype=value.dtype)
    elif kind == "rank2":
        invalid = value.reshape(1, -1)
    elif kind == "dtype":
        invalid = value.astype(np.uint8 if position == 0 else np.float64)
    elif kind == "strided":
        storage = np.empty(value.size * 2, dtype=value.dtype)
        storage[::2] = value
        invalid = storage[::2]
    else:
        invalid = value.view(ArraySubclass)
    arguments[position] = invalid
    before = tuple(array.tobytes() for array in arguments)
    with pytest.raises(ValueError):
        kernel(*arguments)
    assert before == tuple(array.tobytes() for array in arguments)


@pytest.mark.parametrize("position", [1, 2])
@pytest.mark.parametrize("kind", ["unaligned", "nonnative"])
def test_intp_alignment_and_endianness_are_checked_before_slice(position, kind):
    arguments = [np.ones(8, np.bool_), np.array([0, 4], np.intp), np.array([2, 6], np.intp)]
    value = arguments[position]
    if kind == "unaligned":
        invalid = np.ndarray(
            value.shape, dtype=np.intp, buffer=bytearray(value.nbytes + 1), offset=1
        )
        invalid[:] = value
        assert not invalid.flags.aligned
    else:
        invalid = value.astype(value.dtype.newbyteorder("S"))
        assert not invalid.dtype.isnative
    arguments[position] = invalid
    with pytest.raises(ValueError):
        kernel(*arguments)


def test_array_protocol_objects_are_rejected_without_callbacks():
    class Hook:
        calls = 0

        def __array__(self, *args, **kwargs):
            self.calls += 1
            raise AssertionError("array coercion must not execute")

    hook = Hook()
    arguments = [np.ones(4, np.bool_), np.array([0], np.intp), np.array([1], np.intp)]
    for position in range(3):
        invalid = arguments.copy()
        invalid[position] = hook
        with pytest.raises(ValueError):
            kernel(*invalid)
    assert hook.calls == 0


def test_readonly_aliasing_and_fresh_results_do_not_mutate_any_input():
    storage = np.zeros(8 * np.dtype(np.intp).itemsize, dtype=np.uint8)
    keep = storage[:8].view(np.bool_)
    points = storage.view(np.intp)[:3]
    before = storage.tobytes()
    keep.flags.writeable = points.flags.writeable = False
    actual = kernel(keep, points, points)
    assert actual is not None and actual.tobytes() == keep.tobytes()
    assert actual.flags.writeable and not np.shares_memory(actual, storage)
    actual[:] = True
    again = kernel(keep, points, points)
    assert again is not None and again.tobytes() == keep.tobytes()
    assert before == storage.tobytes() and not np.shares_memory(actual, again)


def test_row_resource_fence_declines_before_reading_large_keep_contents():
    # A real bounded 10 MB allocation, not a fabricated out-of-bounds ndarray.
    keep = np.empty(10_000_001, dtype=np.bool_)
    points = np.empty(0, dtype=np.intp)
    assert kernel(keep, points, points) is None
