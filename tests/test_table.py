"""Differential integer-catalog tests, including state and reference fallbacks."""

import pickle
import warnings

import astropy.table as reference
import astropy.units as u
import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.testing import assert_array_equal

import rastropy.table as fast
from rastropy import capture_dispatch, use_backend


def assert_table_equal(actual, expected, groups=True):
    assert type(actual) is type(expected)
    if isinstance(expected, np.ndarray):
        assert actual.dtype == expected.dtype
        assert_array_equal(actual, expected)
        return
    assert actual.colnames == expected.colnames
    assert actual.meta == expected.meta
    assert actual.masked == expected.masked
    for name in actual.colnames:
        a, e = actual[name], expected[name]
        assert type(a) is type(e)
        assert getattr(a, "dtype", None) == getattr(e, "dtype", None) and a.shape == e.shape
        assert getattr(a, "unit", None) == getattr(e, "unit", None)
        assert getattr(a.info, "description", None) == getattr(e.info, "description", None)
        assert getattr(a.info, "format", None) == getattr(e.info, "format", None)
        assert a.info.meta == e.info.meta
        if hasattr(e, "jd1"):
            assert a.format == e.format and a.scale == e.scale
            assert_array_equal(a.jd1, e.jd1)
            assert_array_equal(a.jd2, e.jd2)
        elif hasattr(e, "mask"):
            assert_array_equal(a.mask, e.mask)
            assert_array_equal(a.data.data, e.data.data)
        else:
            assert_array_equal(a, e)
    if groups:
        assert_array_equal(actual.groups.indices, expected.groups.indices)
        if expected.groups.keys is None:
            assert actual.groups.keys is None
        else:
            assert_table_equal(actual.groups.keys, expected.groups.keys, groups=False)


def fixture(cls=fast.Table, seed=83, n=5000, endian="=i8"):
    rng = np.random.default_rng(seed)
    ids = rng.integers(-100, 100, n, dtype=np.int64)
    ids[:4] = [np.iinfo(np.int64).min, np.iinfo(np.int64).max, 0, -1]
    table = cls(
        {"id": ids.astype(endian), "flux": rng.normal(size=n), "row": np.arange(n, dtype=np.int64)},
        meta={"survey": ["A", "B"]},
    )
    table["flux"] = np.asarray(table["flux"]) * u.Jy
    table["flux"].info.description = "Calibrated source flux"
    table["flux"].info.format = ".5f"
    table["flux"].info.meta = {"calibration": "v1"}
    return table


def captured(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = call()
            error = None
        except Exception as exc:
            result, error = None, (type(exc), str(exc))
    return result, error, [(w.category, str(w.message)) for w in caught]


@pytest.mark.parametrize("cls", [fast.Table, fast.QTable])
@pytest.mark.parametrize("key", ["id", ["id"], ("id",)])
@pytest.mark.parametrize("endian", ["=i8", ">i8"])
def test_native_grouping_stable_keys_units_metadata_and_copy(cls, key, endian):
    table = fixture(cls, endian=endian)
    saved = table.copy()
    expected = reference.Table.group_by(table, key)
    with capture_dispatch() as counts:
        actual = table.group_by(key)
    assert {backend for op, backend, reason in counts} == {"rust"}
    assert_table_equal(actual, expected)
    assert_table_equal(table, saved)
    for start, stop in zip(actual.groups.indices[:-1], actual.groups.indices[1:]):
        assert np.all(np.diff(actual["row"][start:stop]) > 0)
    assert not np.shares_memory(actual["id"], table["id"])
    assert not np.shares_memory(actual["flux"], table["flux"])
    assert_table_equal(actual[:273], expected[:273])
    assert_table_equal(actual.groups[1:7], expected.groups[1:7])
    assert_table_equal(actual.groups.aggregate(np.sum), expected.groups.aggregate(np.sum))
    actual["id"][0] = expected["id"][0] = -77
    assert_table_equal(actual, expected)


@pytest.mark.parametrize("keep", ["first", "last", "none"])
@pytest.mark.parametrize("cls", [fast.Table, fast.QTable, reference.Table, reference.QTable])
def test_unique_keep_and_group_state(keep, cls):
    table = fixture(cls)
    with use_backend("astropy"):
        expected = reference.unique(table, keys="id", keep=keep)
    with capture_dispatch() as counts:
        actual = fast.unique(table, keys="id", keep=keep)
    assert {backend for op, backend, reason in counts} == {"rust"}
    assert_table_equal(actual, expected)


@given(seed=st.integers(0, 2**32 - 1), keep=st.sampled_from(["first", "last", "none"]))
@settings(max_examples=20, deadline=None)
def test_random_stable_group_and_unique(seed, keep):
    table = fixture(seed=seed)
    assert_table_equal(table.group_by("id"), reference.Table.group_by(table, "id"))
    with use_backend("astropy"):
        expected = reference.unique(table, keys="id", keep=keep)
    assert_table_equal(fast.unique(table, keys="id", keep=keep), expected)


def test_noncontiguous_unaligned_and_readonly_keys():
    n = 5000
    storage = bytearray(n * 2 * 8 + 1)
    keys = np.ndarray((n * 2,), dtype=np.int64, buffer=storage, offset=1)[::2]
    keys[:] = np.random.default_rng(12).integers(-100, 100, n)
    table = fast.Table([keys, np.arange(n)], names=["id", "row"], copy=False)
    table["id"].flags.writeable = False
    assert_table_equal(table.group_by("id"), reference.Table.group_by(table, "id"))


def test_masked_payload_and_unmasked_masked_key():
    table = fixture()
    table.replace_column(
        "flux", reference.MaskedColumn(table["flux"], mask=np.arange(len(table)) % 11 == 0)
    )
    table.replace_column("id", reference.MaskedColumn(table["id"], mask=False))
    assert_table_equal(table.group_by("id"), reference.Table.group_by(table, "id"))


@pytest.mark.parametrize(
    "case",
    [
        "empty",
        "one",
        "float",
        "int32",
        "multiple",
        "external",
        "missing",
        "masked_key",
        "index",
        "mixin",
        "custom",
    ],
)
def test_group_fallback_boundaries_and_failures(case):
    table = fixture()
    key = "id"
    if case == "empty":
        table = table[:0]
    elif case == "one":
        table = table[:1]
    elif case == "float":
        table["id"] = table["id"].astype(float)
    elif case == "int32":
        table["id"] = np.arange(len(table), dtype=np.int32)
    elif case == "multiple":
        key = ["id", "row"]
    elif case == "external":
        key = np.arange(len(table), dtype=np.int64)
    elif case == "missing":
        key = "absent"
    elif case == "masked_key":
        table["id"] = reference.MaskedColumn(table["id"], mask=np.arange(len(table)) == 1)
    elif case == "index":
        table.add_index("id")
    elif case == "mixin":
        from astropy.time import Time

        table["time"] = Time(np.arange(len(table)) + 55000, format="mjd")
    else:

        class CustomTable(fast.Table):
            pass

        table = CustomTable(table)
    # Astropy constructs a same-class key table. Disable nested acceleration
    # so the oracle also uses the original structured argsort.
    with use_backend("astropy"):
        expected, error, warns = captured(lambda: reference.Table.group_by(table, key))
    with capture_dispatch() as counts:
        actual, actual_error, actual_warns = captured(lambda: table.group_by(key))
    expected_backend = "rust" if case in {"int32", "multiple"} else "astropy"
    expected_calls = {("table.group_by", expected_backend): 1}
    if case in {"float", "mixin"} and np.__version__ == "2.5.5":
        # The extracted key is a plain numeric column in both cases.
        assert counts[("table.argsort", "rust", "radix")] == 1
        expected_calls["table.argsort", "rust"] = 1
    assert len(counts) == len(expected_calls)
    assert {(op, backend): n for (op, backend, _), n in counts.items()} == expected_calls
    assert actual_error == error and actual_warns == warns
    if error is None:
        assert_table_equal(actual, expected)


def join_fixture(seed=93, cls=fast.Table, endian="=i8"):
    rng = np.random.default_rng(seed)
    n = 5000
    left_keys = rng.permutation(n).astype(endian)
    right_keys = rng.permutation(np.arange(n // 2, n + n // 2)).astype(endian)
    left = cls(
        {"id": left_keys, "flux": left_keys.astype(float), "shape": np.ones((n, 2))},
        meta={"origin": "left"},
    )
    right = cls(
        {"id": right_keys, "flux": right_keys.astype(float) * 2, "other": np.arange(n)},
        meta={"origin": "right"},
    )
    left["flux"].unit = right["flux"].unit = u.Jy
    left["flux"].info.meta = {"calibration": "v1"}
    left["flux"].description = "left flux"
    return left, right


@pytest.mark.parametrize("mode", ["inner", "left", "right", "outer"])
@pytest.mark.parametrize("keep_order", [False, True])
@pytest.mark.parametrize("endian", ["=i8", ">i8"])
@pytest.mark.parametrize("cls", [fast.Table, reference.Table])
def test_unique_key_join_order_masks_metadata_and_units(mode, keep_order, endian, cls):
    left, right = join_fixture(cls=cls, endian=endian)
    saved_left, saved_right = left.copy(), right.copy()
    options = dict(keys="id", join_type=mode, keep_order=keep_order)
    expected, error, warns = captured(lambda: reference.join(left, right, **options))
    with capture_dispatch() as counts:
        actual, actual_error, actual_warns = captured(lambda: fast.join(left, right, **options))
    assert actual_error == error and actual_warns == warns
    assert error is None
    expected_backend = "astropy" if keep_order and mode == "outer" else "rust"
    assert {backend for op, backend, reason in counts} == {expected_backend}
    assert_table_equal(actual, expected)
    assert_table_equal(left, saved_left)
    assert_table_equal(right, saved_right)
    for name in left.colnames:
        if name in actual.colnames:
            assert not np.shares_memory(left[name], actual[name])


@given(seed=st.integers(0, 2**32 - 1), mode=st.sampled_from(["inner", "outer", "left", "right"]))
@settings(max_examples=15, deadline=None)
def test_random_unique_id_join(seed, mode):
    left, right = join_fixture(seed=seed)
    options = dict(keys="id", join_type=mode, metadata_conflicts="silent")
    assert_table_equal(fast.join(left, right, **options), reference.join(left, right, **options))


@pytest.mark.parametrize("mode", ["inner", "left", "right", "outer"])
def test_duplicate_join_fallback_preserves_exact_cartesian_order(mode):
    left, right = join_fixture()
    left["id"][::97] = 1
    right["id"][::173] = 1
    options = dict(keys="id", join_type=mode, metadata_conflicts="silent")
    expected = reference.join(left, right, **options)
    with capture_dispatch() as counts:
        actual = fast.join(left, right, **options)
    assert {backend for op, backend, reason in counts} == {"astropy"}
    assert_table_equal(actual, expected)
    assert len(actual[actual["id"] == 1]) == len(left[left["id"] == 1]) * len(
        right[right["id"] == 1]
    )


@pytest.mark.parametrize("conflicts", ["warn", "silent", "error"])
def test_join_metadata_warnings_and_errors(conflicts):
    left, right = join_fixture()
    left["id"].unit = u.m
    right["id"].unit = u.s
    options = dict(keys="id", metadata_conflicts=conflicts)
    expected, error, warns = captured(lambda: reference.join(left, right, **options))
    actual, actual_error, actual_warns = captured(lambda: fast.join(left, right, **options))
    assert actual_error == error and actual_warns == warns
    if error is None:
        assert_table_equal(actual, expected)


def test_masked_multidimensional_join_payloads():
    left, right = join_fixture()
    mask = np.zeros((len(left), 2), dtype=bool)
    mask[::13, 1] = True
    left.replace_column("shape", reference.MaskedColumn(left["shape"], mask=mask))
    for mode in ("inner", "outer", "left", "right"):
        options = dict(keys="id", join_type=mode, metadata_conflicts="silent")
        assert_table_equal(
            fast.join(left, right, **options), reference.join(left, right, **options)
        )


@pytest.mark.parametrize(
    "case",
    [
        "empty",
        "small",
        "masked_key",
        "float",
        "qtable",
        "different_keys",
        "join_funcs",
        "invalid",
        "no_keys",
    ],
)
def test_join_fallback_failure_behavior(case):
    left, right = join_fixture()
    options = dict(keys="id", metadata_conflicts="silent")
    if case == "empty":
        left = left[:0]
    elif case == "small":
        left, right = left[:3], right[:2]
    elif case == "masked_key":
        left["id"] = reference.MaskedColumn(left["id"], mask=np.arange(len(left)) == 0)
    elif case == "float":
        left["id"] = left["id"].astype(float)
    elif case == "qtable":
        left = fast.QTable(left)
    elif case == "different_keys":
        options = dict(keys_left="id", keys_right="id", metadata_conflicts="silent")
    elif case == "join_funcs":
        options["join_funcs"] = {}
    elif case == "invalid":
        options["join_type"] = "invalid"
    elif case == "no_keys":
        options["keys"] = "absent"
    expected, error, warns = captured(lambda: reference.join(left, right, **options))
    with capture_dispatch() as counts:
        actual, actual_error, actual_warns = captured(lambda: fast.join(left, right, **options))
    expected_backend = "rust" if case == "different_keys" else "astropy"
    assert {backend for op, backend, reason in counts} == {expected_backend}
    assert actual_error == error and actual_warns == warns
    if error is None:
        assert_table_equal(actual, expected)


@pytest.mark.parametrize("cls", [fast.Table, fast.QTable])
def test_backend_control_and_native_class_serialization(tmp_path, cls):
    table = fixture(cls)
    assert isinstance(fast.QTable(), fast.Table)
    with use_backend("astropy"), capture_dispatch() as counts:
        actual = table.group_by("id")
    assert {backend for op, backend, reason in counts} == {"astropy"}
    assert_table_equal(actual, reference.Table.group_by(table, "id"))
    assert_table_equal(pickle.loads(pickle.dumps(table)), table)
    grouped = table.group_by("id")
    restored = pickle.loads(pickle.dumps(grouped))
    reference_restored = pickle.loads(pickle.dumps(reference.Table.group_by(table, "id")))
    assert_table_equal(restored, reference_restored)
    assert restored.groups.keys is None  # Reference pickling discards grouping state.
    path = tmp_path / "catalog.ecsv"
    table.write(path)
    loaded = cls.read(path)
    assert type(loaded) is cls
    assert_array_equal(loaded["id"], table["id"])
    assert loaded["flux"].unit == table["flux"].unit
    assert loaded.meta == table.meta


def test_native_integer_guards_and_boundaries():
    values = np.array([np.iinfo(np.int64).max, 0, np.iinfo(np.int64).min, 0, -1], dtype=np.int64)
    order, boundaries = fast._native.table_group_indices(values)
    assert_array_equal(order, [2, 4, 1, 3, 0])
    assert_array_equal(boundaries, [0, 1, 2, 4, 5])
    empty_order, empty_boundaries = fast._native.table_group_indices(np.array([], dtype=np.int64))
    assert len(empty_order) == len(empty_boundaries) == 0
    unaligned = np.ndarray((10,), dtype=np.int64, buffer=bytearray(81), offset=1)
    with pytest.raises(ValueError, match="aligned"):
        fast._native.table_group_indices(unaligned)
    with pytest.raises(ValueError, match="contiguous"):
        fast._native.table_group_indices(np.arange(10, dtype=np.int64)[::2])


def test_unique_default_single_column_and_invalid_failures():
    table = fast.Table({"id": fixture()["id"]})
    with use_backend("astropy"):
        expected = reference.unique(table)
    assert_table_equal(fast.unique(table), expected)
    for options in (
        dict(keys=["id", "id"]),
        dict(keys="missing"),
        dict(keys="id", keep="invalid"),
        dict(keys=[]),
    ):
        with use_backend("astropy"):
            expected, error, warns = captured(lambda: reference.unique(table, **options))
        actual, actual_error, actual_warns = captured(lambda: fast.unique(table, **options))
        assert actual_error == error and actual_warns == warns


def test_unique_silent_masked_key_list_state_transition():
    table = fixture()
    table["id"] = reference.MaskedColumn(table["id"], mask=np.arange(len(table)) == 0)
    reference_keys = ["id", "row"]
    actual_keys = reference_keys.copy()
    with use_backend("astropy"):
        expected = reference.unique(table, keys=reference_keys, silent=True)
    actual = fast.unique(table, keys=actual_keys, silent=True)
    assert actual_keys == reference_keys == ["row"]
    assert_table_equal(actual, expected)


def test_join_names_no_matches_and_signed_extrema():
    left, right = join_fixture()
    left["id"] = np.arange(-5000, 0, dtype=np.int64)
    right["id"] = np.arange(1, 5001, dtype=np.int64)
    left["id"][0], right["id"][0] = np.iinfo(np.int64).min, np.iinfo(np.int64).max
    for mode in ("inner", "outer", "left", "right"):
        options = dict(
            keys=["id"],
            join_type=mode,
            uniq_col_name="{table_name}_{col_name}",
            table_names=["sources", "calibration"],
            metadata_conflicts="silent",
        )
        assert_table_equal(
            fast.join(left, right, **options), reference.join(left, right, **options)
        )


@pytest.mark.parametrize("offset", [0, 1 << 50, -(1 << 50)])
def test_radix_constant_byte_optimization_preserves_stability(offset):
    rng = np.random.default_rng(113)
    values = (rng.integers(0, 200, 5000, dtype=np.int64) + offset).astype(np.int64)
    order, boundaries = fast._native.table_group_indices(values)
    assert_array_equal(order, np.argsort(values, kind="stable"))
    expected_boundaries = np.flatnonzero(
        np.concatenate(([True], values[order][1:] != values[order][:-1], [True]))
    )
    assert_array_equal(boundaries, expected_boundaries)
