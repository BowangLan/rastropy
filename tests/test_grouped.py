"""Grouped reductions: exact structural parity and bounded numeric validation."""

import copy
import functools
import pickle
import warnings

import astropy.table as reference
import astropy.units as u
import numpy as np
import pytest
from astropy.table.groups import TableGroups as ReferenceGroups
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.testing import assert_allclose, assert_array_equal

from rastropy import _native, capture_dispatch, use_backend
from rastropy.table import QTable, Table
from rastropy.table.grouped import NativeTableGroups

FUNCTIONS = (np.median, np.std, np.var, np.min, np.max)


def fixture(per_group=4, groups=256, seed=108, endian="=f8", cls=Table):
    rng = np.random.default_rng(seed)
    ids = np.repeat(np.arange(groups, dtype=np.int64), per_group)
    order = rng.permutation(ids.size)
    table = cls(
        {
            "id": ids[order],
            "flux": rng.normal(100, 3, ids.size).astype(endian),
            "epoch": rng.normal(55000, 5, ids.size).astype(endian),
        },
        meta={"survey": ["synthetic", "release1"]},
    )
    table["flux"].unit = u.Jy
    table["flux"].info.format = ".5f"
    table["flux"].info.description = "Observed flux"
    table["flux"].info.meta = {"calibration": ["v1"]}
    table["epoch"].unit = u.day
    return table.group_by("id")


def capture(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result, error = call(), None
        except Exception as exc:
            result, error = None, (type(exc), str(exc))
    return result, error, [(w.category, str(w.message)) for w in caught]


def original(table, func):
    # Calling the reference method directly avoids testing the new method as its
    # own oracle, including when the container is a local subclass.
    return ReferenceGroups.aggregate(table.groups, func)


def assert_result(actual, expected, func):
    assert type(actual) is type(expected)
    assert actual.colnames == expected.colnames and actual.meta == expected.meta
    assert actual.masked == expected.masked
    for name in expected.colnames:
        a, e = actual[name], expected[name]
        assert type(a) is type(e)
        assert a.dtype == e.dtype and a.shape == e.shape
        for attr in ("name", "unit", "format", "description", "meta"):
            assert getattr(a.info, attr) == getattr(e.info, attr)
        if hasattr(e, "mask"):
            assert_array_equal(a.mask, e.mask)
            a, e = a.data.data, e.data.data
        else:
            a, e = np.asarray(a), np.asarray(e)
        if (func is np.std or func is np.var) and e.dtype.kind == "f":
            assert_allclose(a, e, rtol=2e-12, atol=2e-12, equal_nan=True)
        else:
            assert_array_equal(a, e)
            if e.dtype.kind == "f":
                assert_array_equal(np.signbit(a), np.signbit(e))
    assert_array_equal(actual.groups.indices, expected.groups.indices)
    assert actual.groups.keys is expected.groups.keys is None


@pytest.mark.parametrize("func", FUNCTIONS, ids=lambda f: f.__name__)
@pytest.mark.parametrize("per_group", [4, 8, 31, 32])
@pytest.mark.parametrize("endian", ["=f8", ">f8"])
def test_segmented_reductions_preserve_values_metadata_and_state(func, per_group, endian):
    grouped = fixture(per_group, endian=endian)
    data_before = {name: grouped[name].copy() for name in grouped.colnames}
    indices_before = grouped.groups.indices.copy()
    keys_before = grouped.groups.keys.copy()
    meta_before = copy.deepcopy(grouped.meta)
    expected = original(grouped, func)
    with capture_dispatch() as routes:
        actual = grouped.groups.aggregate(func)
    assert {backend for op, backend, reason in routes} == {"rust"}
    assert_result(actual, expected, func)
    for name in grouped.colnames:
        assert_array_equal(grouped[name], data_before[name])
        assert not np.shares_memory(actual[name], grouped[name])
    assert_array_equal(grouped.groups.indices, indices_before)
    assert_array_equal(grouped.groups.keys, keys_before)
    assert grouped.meta == meta_before


@given(
    seed=st.integers(0, 2**32 - 1),
    per_group=st.integers(2, 64),
    mode=st.sampled_from(["median", "std", "var", "min", "max"]),
)
@settings(max_examples=25, deadline=None)
def test_random_group_partitions(seed, per_group, mode):
    grouped = fixture(per_group, seed=seed)
    func = {function.__name__: function for function in FUNCTIONS}[mode]
    assert_result(grouped.groups.aggregate(func), original(grouped, func), func)


@pytest.mark.parametrize("func", FUNCTIONS, ids=lambda f: f.__name__)
def test_singleton_groups_and_mixed_signed_values(func):
    grouped = fixture(per_group=1)
    grouped["flux"] = np.linspace(-100, 100, len(grouped))
    with capture_dispatch() as routes:
        actual = grouped.groups.aggregate(func)
    assert_result(actual, original(grouped, func), func)
    assert any(backend == "rust" for op, backend, reason in routes)


def test_groups_attach_after_reference_grouping_slicing_and_copy():
    grouped = fixture(per_group=16)
    # Multi-key grouping follows the reference sort, then the local property
    # attaches segmented reduction support without changing its key/index data.
    grouped["band"] = np.zeros(len(grouped), dtype=np.int32)
    with use_backend("astropy"):
        multi = grouped.group_by(["id", "band"])
    for subset in (
        grouped,
        grouped[: len(grouped) // 2],
        grouped.groups[::2],
        grouped.copy(),
        multi,
    ):
        assert type(subset.groups) is NativeTableGroups
        assert_result(subset.groups.aggregate(np.median), original(subset, np.median), np.median)
    restored = pickle.loads(pickle.dumps(grouped))
    assert restored.groups.keys is None  # Inherited reference pickle contract.
    assert_result(restored.groups.aggregate(np.median), original(restored, np.median), np.median)


def test_group_and_column_mutations_are_seen_without_caches():
    grouped = fixture()
    before = grouped.groups.aggregate(np.median)
    grouped["flux"][:4] += 7
    grouped["id"][0] = -117
    actual = grouped.groups.aggregate(np.median)
    assert actual["flux"][0] == before["flux"][0] + 7
    assert actual["id"][0] == -117
    assert_result(actual, original(grouped, np.median), np.median)
    # Successful output metadata follows the same copy/alias behavior.
    expected = original(grouped, np.median)
    actual["flux"].info.meta["calibration"].append("changed")
    expected["flux"].info.meta["calibration"].append("changed")
    assert actual["flux"].info.meta == expected["flux"].info.meta
    assert grouped["flux"].info.meta == {"calibration": ["v1"]}


@pytest.mark.parametrize(
    "case",
    [
        "nan",
        "inf",
        "tiny",
        "huge",
        "constant",
        "offset",
        "masked",
        "quantity",
        "float32",
        "multidim",
    ],
)
@pytest.mark.parametrize("func", [np.median, np.std, np.var])
def test_column_domains_keep_reference_numerics_and_warnings(case, func):
    grouped = fixture()
    if case == "nan":
        grouped["flux"][1] = np.nan
    elif case == "inf":
        grouped["flux"][1] = np.inf
    elif case == "tiny":
        grouped["flux"] *= 1e-200
    elif case == "huge":
        grouped["flux"] *= 1e200
    elif case == "constant":
        grouped["flux"][:] = 0.1
    elif case == "offset":
        grouped["flux"] = 1e12 + np.arange(len(grouped)) * 1e-4
    elif case == "masked":
        grouped.replace_column(
            "flux", reference.MaskedColumn(grouped["flux"], mask=np.arange(len(grouped)) % 11 == 0)
        )
    elif case == "quantity":
        grouped = QTable(grouped)
    elif case == "float32":
        grouped["flux"] = grouped["flux"].astype(np.float32)
    elif case == "multidim":
        grouped["flux"] = np.ones((len(grouped), 2))
    expected, error, warns = capture(lambda: original(grouped, func))
    with capture_dispatch() as routes:
        actual, actual_error, actual_warns = capture(lambda: grouped.groups.aggregate(func))
    assert actual_error == error and actual_warns == warns
    if error is None:
        assert_result(actual, expected, func)
    # median is safe for ordinary constant and large-offset finite columns.
    f32_supported = case == "float32" and np.__version__ == "2.5.5" and np.getbufsize() == 8192
    if case == "masked" and func in (np.std, np.var) and np.__version__ == "2.5.5":
        assert routes["table.groups.aggregate", "rust", func.__name__] == 2
    elif not ((func is np.median and case in {"constant", "offset"}) or f32_supported):
        assert any(backend == "astropy" for op, backend, reason in routes)


@pytest.mark.parametrize("func", [np.min, np.max])
def test_zero_extrema_delegate_and_preserve_signed_zero(func):
    grouped = fixture()
    grouped["flux"][:] = -0.0
    expected = original(grouped, func)
    with capture_dispatch() as routes:
        actual = grouped.groups.aggregate(func)
    assert_result(actual, expected, func)
    assert any(backend == "astropy" for op, backend, reason in routes)


@pytest.mark.parametrize("func", [np.median, np.std, np.var])
def test_all_signed_zero_samples_have_reference_zero_presentation(func):
    grouped = fixture()
    grouped["flux"][:] = -0.0
    assert_result(grouped.groups.aggregate(func), original(grouped, func), func)


def test_unsupported_string_column_warning_and_omission_are_preserved():
    grouped = fixture()
    grouped["label"] = np.repeat("not numeric", len(grouped))
    for func in (np.median, np.std, np.var):
        expected, error, warns = capture(lambda: original(grouped, func))
        actual, actual_error, actual_warns = capture(lambda: grouped.groups.aggregate(func))
        assert actual_error == error and actual_warns == warns
        assert "label" not in actual.colnames
        assert_result(actual, expected, func)


def test_custom_callback_runs_once_per_group_per_column():
    grouped = fixture()
    calls = []

    def custom(values):
        calls.append((values.info.name, len(values)))
        return np.median(values)

    expected = original(grouped, custom)
    expected_calls = calls.copy()
    calls.clear()
    with capture_dispatch() as routes:
        actual = grouped.groups.aggregate(custom)
    assert calls == expected_calls
    assert {backend for op, backend, reason in routes} == {"astropy"}
    assert_result(actual, expected, np.median)


@pytest.mark.parametrize("func", [np.sum, np.mean, np.add, functools.partial(np.std, ddof=1)])
def test_reference_fast_ufuncs_and_custom_options_remain_reference(func):
    grouped = fixture()
    expected, error, warns = capture(lambda: original(grouped, func))
    with capture_dispatch() as routes:
        actual, actual_error, actual_warns = capture(lambda: grouped.groups.aggregate(func))
    assert actual_error == error and actual_warns == warns
    assert {backend for op, backend, reason in routes} == {"astropy"}
    if error is None:
        assert_result(actual, expected, func)


@pytest.mark.parametrize(
    "change",
    [
        "empty",
        "singleton",
        "ungrouped",
        "large_group",
        "duplicate_bound",
        "descending",
        "negative",
        "last",
        "float",
    ],
)
def test_partition_boundary_fallback_preserves_default_failures(change):
    grouped = fixture()
    if change == "empty":
        grouped = grouped[:0]
    elif change == "singleton":
        grouped = grouped[:1]
    elif change == "ungrouped":
        grouped = Table(grouped.as_array())
    elif change == "large_group":
        grouped = fixture(per_group=4097, groups=128)
    elif change == "duplicate_bound":
        grouped.groups.indices[1] = 0
    elif change == "descending":
        grouped.groups.indices[2] = grouped.groups.indices[1] - 1
    elif change == "negative":
        grouped.groups.indices[1] = -1
    elif change == "last":
        grouped.groups.indices[-1] -= 1
    else:
        grouped.groups._indices = grouped.groups.indices.astype(float)
    for func in (np.median, np.std):
        expected, error, warns = capture(lambda: original(grouped, func))
        with capture_dispatch() as routes:
            actual, actual_error, actual_warns = capture(lambda: grouped.groups.aggregate(func))
        assert actual_error == error and actual_warns == warns
        assert {backend for op, backend, reason in routes} == {"astropy"}
        if error is None:
            assert_result(actual, expected, func)


def test_custom_table_group_class_is_not_replaced():
    class CustomTable(Table):
        pass

    grouped = CustomTable(fixture())
    grouped = grouped.group_by("id")
    assert type(grouped.groups) is ReferenceGroups


def test_explicit_reference_backend_and_numpy_error_policy():
    grouped = fixture()
    expected = original(grouped, np.std)
    for context in (use_backend("astropy"), np.errstate(under="raise")):
        with context, capture_dispatch() as routes:
            actual = grouped.groups.aggregate(np.std)
        assert {backend for op, backend, reason in routes} == {"astropy"}
        assert_result(actual, expected, np.std)


def test_native_boundary_validation_and_guards():
    values = np.arange(1, 9, dtype=np.float64)
    for bounds in ([], [0], [1, 8], [0, 0, 8], [0, 9, 8], [0, -1, 8], [0, 7]):
        with pytest.raises(ValueError, match="strictly partition"):
            _native.segmented_reduce(values, np.asarray(bounds, dtype=np.intp), "median")
    with pytest.raises(ValueError, match="unknown"):
        _native.segmented_reduce(values, np.array([0, 8], dtype=np.intp), "unknown")
    for bad in (np.nan, np.inf, 1e200, 1e-200):
        bad_values = values.copy()
        bad_values[0] = bad
        assert (
            _native.segmented_reduce(bad_values, np.array([0, 8], dtype=np.intp), "median") is None
        )
    assert _native.segmented_reduce(np.ones(4), np.array([0, 4], dtype=np.intp), "var") is None
    assert _native.segmented_reduce(np.zeros(4), np.array([0, 4], dtype=np.intp), "var")[0] == 0


def test_native_alignment_and_readonly_inputs():
    values = np.arange(1, 257, dtype=np.float64)
    bounds = np.arange(0, 257, 4, dtype=np.intp)
    values.flags.writeable = bounds.flags.writeable = False
    actual = _native.segmented_reduce(values, bounds, "median")
    assert_array_equal(actual, np.median(values.reshape(-1, 4), axis=1))
    for bad_values in (True, False):
        original_array = values if bad_values else bounds
        raw = np.empty(original_array.nbytes + 1, dtype=np.uint8)
        unaligned = np.ndarray(
            original_array.shape, dtype=original_array.dtype, buffer=raw, offset=1
        )
        unaligned[:] = original_array
        arguments = (unaligned, bounds, "median") if bad_values else (values, unaligned, "median")
        with pytest.raises(ValueError, match="aligned"):
            _native.segmented_reduce(*arguments)
    assert_array_equal(values, np.arange(1, 257, dtype=np.float64))
    assert_array_equal(bounds, np.arange(0, 257, 4, dtype=np.intp))


@pytest.mark.parametrize("operation", ["std", "var"])
@pytest.mark.parametrize("group_size", [2, 4, 31, 128, 4096])
@pytest.mark.parametrize("exponent", [-99, -30, 0, 30, 98])
def test_accepted_native_variance_relative_accuracy_across_scales(operation, group_size, exponent):
    rng = np.random.default_rng(971 + group_size)
    values = (rng.normal(1.0, 0.1, (8, group_size)) * 10.0**exponent).astype(np.float64)
    boundaries = np.arange(0, values.size + 1, group_size, dtype=np.intp)
    actual = _native.segmented_reduce(values.reshape(-1), boundaries, operation)
    assert actual is not None
    expected = getattr(np, operation)(values, axis=1)
    # Stronger than the public mixed absolute/relative budget: require relative
    # accuracy even when variance is tiny and an absolute tolerance would hide it.
    assert_allclose(actual, expected, rtol=2e-12, atol=0)


@pytest.mark.parametrize("group_size", [3, 4, 31, 128, 4096])
def test_accepted_offset_edge_and_large_opposing_values(group_size):
    offsets = 1e12 + np.linspace(0, 1.1e6, group_size)
    opposing = np.where(np.arange(group_size) % 2, -1e99, 1e99)
    values = np.concatenate([offsets, opposing])
    bounds = np.array([0, group_size, values.size], dtype=np.intp)
    for operation in ("std", "var"):
        actual = _native.segmented_reduce(values, bounds, operation)
        assert actual is not None
        expected = [getattr(np, operation)(offsets), getattr(np, operation)(opposing)]
        assert_allclose(actual, expected, rtol=2e-12, atol=0)


def test_unhashable_custom_callback_keeps_reference_call_counts():
    grouped = fixture()

    class Callback:
        __hash__ = None

        def __init__(self):
            self.calls = 0

        def __call__(self, values):
            self.calls += 1
            return np.median(values)

    callback = Callback()
    expected = original(grouped, callback)
    count = callback.calls
    callback.calls = 0
    actual = grouped.groups.aggregate(callback)
    assert callback.calls == count
    assert_result(actual, expected, np.median)
