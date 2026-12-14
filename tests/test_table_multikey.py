"""Independent differential checks for stable integer/bool catalog grouping.

Astropy is the behavioral oracle. A separate Python tuple sort checks physical
integer order without reproducing the implementation's integer normalization.
The seeded/property tests are empirical validation, not a proof of equivalence.
"""

import warnings

import astropy.table as reference
import astropy.units as u
import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.testing import assert_array_equal
from test_table import assert_table_equal, captured

import rastropy.table as fast
from rastropy import capture_dispatch, use_backend


def routes_for(counts, operation):
    return {backend for (op, backend, reason) in counts if op == operation}


def mixed_fixture(n=4608, seed=681, cls=fast.Table):
    rng = np.random.default_rng(seed)
    signed = np.array(
        [-(2**63), -(2**63) + 1, -(2**53) - 1, -1, 0, 1, 2**53, 2**53 + 1, 2**63 - 1],
        dtype=np.int64,
    )
    unsigned = np.array(
        [0, 1, 2**53 - 1, 2**53, 2**53 + 1, 2**63 - 1, 2**63, 2**63 + 1, 2**64 - 1], dtype=np.uint64
    )
    table = cls(
        {
            "signed": signed[rng.integers(0, len(signed), n)],
            "unsigned": unsigned[rng.integers(0, len(unsigned), n)],
            "flag": rng.integers(0, 2, n).astype(bool),
            "row": np.arange(n, dtype=np.int64),
            "flux": np.arange(n, dtype=np.float64) / 8,
        },
        meta={"survey": "tuple-key observations", "history": ["original"]},
    )
    # Three singleton full tuples share one first key, and two share both first
    # keys. This distinguishes full-key uniqueness from prefix uniqueness.
    table["signed"][-3:] = 42
    table["unsigned"][-3:] = [2**64 - 3, 2**64 - 3, 2**64 - 4]
    table["flag"][-3:] = [False, True, True]
    table["flux"] = np.asarray(table["flux"]) * u.Jy
    table["flux"].info.description = "Unmodified payload"
    table["flux"].info.format = ".3f"
    table["flux"].info.meta = {"calibration": ["A"]}
    table["signed"].info.meta = {"key_role": "primary candidate"}
    return table


def reference_group(table, keys):
    with use_backend("astropy"):
        return reference.Table.group_by(table, keys)


def reference_unique(table, keys=None, keep="first", silent=False):
    with use_backend("astropy"):
        return reference.unique(table, keys=keys, keep=keep, silent=silent)


def physical_order(table, names):
    # int(np.uint64) remains exact above 2**63 and 2**53. Python's sort is stable.
    return np.asarray(
        sorted(range(len(table)), key=lambda row: tuple(int(table[name][row]) for name in names)),
        dtype=np.intp,
    )


def assert_stable_full_tuples(grouped):
    for left, right in zip(grouped.groups.indices[:-1], grouped.groups.indices[1:]):
        assert np.all(np.diff(np.asarray(grouped["row"][left:right])) > 0)


@pytest.mark.parametrize("dtype", ["i1", "i2", "i4", "i8", "u1", "u2", "u4", "u8", "?"])
@pytest.mark.parametrize("key_form", ["name", "list", "tuple"])
def test_single_integer_widths_and_boolean_use_exact_stable_order(dtype, key_form):
    dtype = np.dtype(dtype)
    if dtype.kind == "b":
        pool = np.array([False, True])
    else:
        limits = np.iinfo(dtype)
        pool = np.array([limits.min, limits.min + 1, 0, limits.max - 1, limits.max], dtype=dtype)
    n = 4096
    values = pool[np.random.default_rng(14).integers(0, len(pool), n)]
    table = fast.Table({"key": values, "row": np.arange(n)}, meta={"kind": dtype.name})
    table["key"].unit = u.s
    keys = "key" if key_form == "name" else ["key"] if key_form == "list" else ("key",)
    saved = table.copy()
    expected, error, expected_warnings = captured(lambda: reference_group(table, keys))
    with capture_dispatch() as counts:
        actual, actual_error, actual_warnings = captured(lambda: table.group_by(keys))
    assert routes_for(counts, "table.group_by") == {"rust"}
    assert actual_error == error is None
    assert actual_warnings == expected_warnings
    assert_table_equal(actual, expected)
    assert_array_equal(actual["row"], physical_order(table, ["key"]))
    assert_stable_full_tuples(actual)
    assert_table_equal(table, saved)
    for keep in ("first", "last", "none"):
        expected_unique = reference_unique(table, keys=keys, keep=keep)
        with capture_dispatch() as counts:
            actual_unique = fast.unique(table, keys=keys, keep=keep)
        assert routes_for(counts, "table.unique") == {"rust"}
        assert_table_equal(actual_unique, expected_unique)


@pytest.mark.parametrize("names", [["flag"], ["flag", "other"], ["other", "flag"]])
def test_noncanonical_boolean_storage_groups_by_logical_value_without_mutating_bytes(names):
    n = 4608
    raw = np.resize(np.array([2, 1, 255, 0, 1, 2], dtype=np.uint8), n)
    table = fast.Table(
        [raw.view(np.bool_), (np.arange(n) % 3).astype(np.int16), np.arange(n)],
        names=["flag", "other", "row"],
        copy=False,
    )
    before = np.asarray(table["flag"]).view(np.uint8).copy()
    assert {2, 255}.issubset(set(before))  # Do not accidentally test a canonicalized copy.
    expected = reference_group(table, names)
    with capture_dispatch() as counts:
        actual = table.group_by(names)
    assert routes_for(counts, "table.group_by") == {"rust"}
    assert_table_equal(actual, expected)
    assert_array_equal(actual["row"], physical_order(table, names))
    for keep in ("first", "last", "none"):
        assert_table_equal(
            fast.unique(table, keys=names, keep=keep),
            reference_unique(table, keys=names, keep=keep),
        )
    assert_array_equal(np.asarray(table["flag"]).view(np.uint8), before)


@pytest.mark.parametrize("cls", [fast.Table, fast.QTable])
@pytest.mark.parametrize(
    "names",
    [
        ["signed", "unsigned", "flag"],
        ["unsigned", "signed", "flag"],
        ["flag", "unsigned", "signed"],
    ],
)
def test_mixed_extrema_lexicographic_priority_full_tuple_stability_and_payload(cls, names):
    table = mixed_fixture(cls=cls)
    saved = table.copy()
    expected = reference_group(table, names)
    with capture_dispatch() as counts:
        actual = table.group_by(names)
    assert routes_for(counts, "table.group_by") == {"rust"}
    assert_table_equal(actual, expected)
    assert actual.groups.keys.colnames == names
    assert actual.groups.keys.meta["grouped_by_table_cols"] is True
    assert_array_equal(actual["row"], physical_order(table, names))
    assert_stable_full_tuples(actual)
    assert_table_equal(actual[:777], expected[:777])
    assert_table_equal(actual.groups[1:6], expected.groups[1:6])
    assert_table_equal(actual.copy(), expected.copy())
    assert_table_equal(table, saved)
    for name in table.colnames:
        assert not np.shares_memory(actual[name], table[name])


@pytest.mark.parametrize("cls", [fast.Table, fast.QTable, reference.Table, reference.QTable])
@pytest.mark.parametrize("keep", ["first", "last", "none"])
def test_unique_all_keep_modes_and_partial_prefix_duplicates(cls, keep):
    table = mixed_fixture(cls=cls)
    saved = table.copy()
    names = ["signed", "unsigned", "flag"]
    expected = reference_unique(table, names, keep=keep)
    with capture_dispatch() as counts:
        actual = fast.unique(table, keys=names, keep=keep)
    assert routes_for(counts, "table.unique") == {"rust"}
    assert_table_equal(actual, expected)
    assert_table_equal(table, saved)
    if keep == "none":
        assert len(actual) == 3
        assert set(map(int, actual["row"])) == {len(table) - 3, len(table) - 2, len(table) - 1}


@pytest.mark.parametrize("keep", ["first", "last", "none"])
def test_unique_keys_none_uses_all_integer_columns(keep):
    table = mixed_fixture()[["signed", "unsigned", "flag"]]
    with capture_dispatch() as counts:
        actual = fast.unique(table, keys=None, keep=keep)
    assert routes_for(counts, "table.unique") == {"rust"}
    assert_table_equal(actual, reference_unique(table, keys=None, keep=keep))


@pytest.mark.parametrize("key_count", [1, 2, 8])
@pytest.mark.parametrize("container", [list, tuple])
def test_supported_key_count_endpoints_and_last_key_distinguishes_groups(key_count, container):
    n = 4096
    table = fast.Table({f"k{index}": np.zeros(n, dtype=np.uint8) for index in range(key_count)})
    last_name = f"k{key_count - 1}"
    table[last_name] = (np.arange(n) % 7).astype(np.uint16)
    table["row"] = np.arange(n)
    names = container(f"k{index}" for index in range(key_count))
    with capture_dispatch() as counts:
        actual = table.group_by(names)
    assert routes_for(counts, "table.group_by") == {"rust"}
    assert len(actual.groups.keys) == 7
    assert_table_equal(actual, reference_group(table, names))
    assert_array_equal(actual["row"], physical_order(table, names))


@pytest.mark.parametrize("layout", ["big_endian", "strided", "unaligned", "combined"])
def test_non_native_layout_readonly_and_unaligned_keys_are_copied_safely(layout):
    n = 4608
    base = mixed_fixture(n=n)
    columns = []
    for name in ("signed", "unsigned", "flag"):
        values = np.asarray(base[name])
        if layout in {"big_endian", "combined"}:
            values = values.astype(values.dtype.newbyteorder(">"))
        if layout in {"strided", "unaligned", "combined"}:
            offset = 1 if layout in {"unaligned", "combined"} else 0
            storage = bytearray(2 * n * values.dtype.itemsize + offset)
            view = np.ndarray((2 * n,), dtype=values.dtype, buffer=storage, offset=offset)[::2]
            view[:] = values
            values = view
        columns.append(values)
    table = fast.Table([*columns, np.arange(n)], names=["a", "b", "c", "row"], copy=False)
    for name in ("a", "b", "c"):
        table[name].flags.writeable = False
    if layout in {"unaligned", "combined"}:
        assert not table["b"].flags.aligned
    if layout in {"strided", "unaligned", "combined"}:
        assert not table["b"].flags.c_contiguous
    keys = ["a", "b", "c"]
    saved = table.copy()
    expected = reference_group(table, keys)
    with capture_dispatch() as counts:
        actual = table.group_by(keys)
    assert routes_for(counts, "table.group_by") == {"rust"}
    assert_table_equal(actual, expected)
    assert_array_equal(actual["row"], physical_order(table, keys))
    for keep in ("first", "last", "none"):
        assert_table_equal(
            fast.unique(table, keys=keys, keep=keep), reference_unique(table, keys=keys, keep=keep)
        )
    assert_table_equal(table, saved)
    assert all(not table[name].flags.writeable for name in keys)


def test_false_mask_keys_and_masked_multidimensional_payload_keep_masks_and_metadata():
    table = mixed_fixture()
    table["signed"] = reference.MaskedColumn(table["signed"], mask=False)
    table["flag"] = reference.MaskedColumn(table["flag"], mask=False)
    values = np.arange(2 * len(table)).reshape(len(table), 2)
    mask = np.zeros_like(values, dtype=bool)
    mask[::17, 1] = True
    table["pixels"] = reference.MaskedColumn(values, mask=mask, unit=u.adu)
    table["pixels"].info.meta = {"bad_pixel": "preserved"}
    keys = ["signed", "unsigned", "flag"]
    with capture_dispatch() as counts:
        actual = table.group_by(keys)
    assert routes_for(counts, "table.group_by") == {"rust"}
    assert_table_equal(actual, reference_group(table, keys))
    assert_table_equal(
        fast.unique(table, keys=keys, keep="last"), reference_unique(table, keys=keys, keep="last")
    )


def test_mutating_grouped_outputs_has_same_input_and_key_state_effects_as_reference():
    table, reference_input = mixed_fixture(), mixed_fixture()
    keys = ["signed", "unsigned", "flag"]
    expected = reference_group(reference_input, keys)
    actual = table.group_by(keys)
    for out in (expected, actual):
        out["row"][0] = -123
        out["flux"][0] = 17 * u.Jy if isinstance(out["flux"], u.Quantity) else 17
        out.meta["history"].append("changed output")
        out["flux"].info.meta["calibration"].append("B")
        out.groups.keys["signed"][0] = -777
    assert_table_equal(actual, expected)
    assert_table_equal(table, reference_input)
    assert table.meta["history"] == ["original"]
    assert table["row"][0] == 0


@given(
    seed=st.integers(0, 2**32 - 1),
    keep=st.sampled_from(["first", "last", "none"]),
    reverse=st.booleans(),
)
@settings(max_examples=12, deadline=None)
def test_seeded_full_width_randomized_differential_group_and_unique(seed, keep, reverse):
    table = mixed_fixture(n=4096, seed=seed)
    names = ["signed", "unsigned", "flag"]
    if reverse:
        names.reverse()
    with capture_dispatch() as counts:
        actual = table.group_by(names)
    assert routes_for(counts, "table.group_by") == {"rust"}
    assert_table_equal(actual, reference_group(table, names))
    assert_array_equal(actual["row"], physical_order(table, names))
    assert_table_equal(
        fast.unique(table, keys=names, keep=keep), reference_unique(table, keys=names, keep=keep)
    )


@pytest.mark.parametrize(
    "n,backend", [(0, "astropy"), (1, "astropy"), (4095, "astropy"), (4096, "rust")]
)
def test_row_threshold_boundaries_match_reference(n, backend):
    table = mixed_fixture()[:n]
    keys = ["unsigned", "flag"]
    with capture_dispatch() as counts:
        actual = table.group_by(keys)
    assert routes_for(counts, "table.group_by") == {backend}
    assert_table_equal(actual, reference_group(table, keys))
    for keep in ("first", "last", "none"):
        expected, error, warns = captured(lambda: reference_unique(table, keys, keep=keep))
        with capture_dispatch() as counts:
            out, actual_error, actual_warns = captured(lambda: fast.unique(table, keys, keep=keep))
        assert routes_for(counts, "table.unique") == {backend}
        assert actual_error == error and actual_warns == warns
        if error is None:
            assert_table_equal(out, expected)


@pytest.mark.parametrize("method", ["context", "environment"])
def test_backend_disable_preserves_multikey_grouping_and_unique(method, monkeypatch):
    table = mixed_fixture()
    keys = ["signed", "unsigned", "flag"]
    if method == "environment":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
    with use_backend("astropy" if method == "context" else "auto"), capture_dispatch() as counts:
        grouped = table.group_by(keys)
        unique = fast.unique(table, keys=keys, keep="last")
    assert routes_for(counts, "table.group_by") == {"astropy"}
    assert routes_for(counts, "table.unique") == {"astropy"}
    assert_table_equal(grouped, reference_group(table, keys))
    assert_table_equal(unique, reference_unique(table, keys, keep="last"))


class WarningName(str):
    __hash__ = str.__hash__

    def __eq__(self, other):
        warnings.warn("custom key comparison", UserWarning, stacklevel=2)
        return super().__eq__(other)


def fallback_fixture(case):
    table = mixed_fixture()
    keys = ["signed", "unsigned"]
    if case == "external_table":
        keys = reference.Table(table[keys])
    elif case == "external_structured_array":
        keys = table[keys].as_array()
    elif case == "external_array":
        keys = np.asarray(table["signed"])
    elif case == "wrong_external_length":
        keys = np.arange(len(table) - 1)
    elif case == "float_key":
        table["signed"] = np.asarray(table["signed"], dtype=np.float64)
    elif case == "quantity_key":
        table = fast.QTable(table)
        table["signed"] = np.asarray(table["signed"]) * u.m
    elif case == "actual_mask":
        table = fast.Table(table, masked=True)
        table["signed"].mask[0] = True
    elif case == "nine_keys":
        keys = [f"k{index}" for index in range(9)]
        for name in keys:
            table[name] = np.arange(len(table), dtype=np.int16) % 5
    elif case == "duplicate_names":
        keys = ["signed", "signed"]
    elif case == "missing_name":
        keys = ["signed", "missing"]
    elif case == "empty_names":
        keys = []
    elif case == "numpy_name":
        keys = ["signed", np.str_("unsigned")]
    elif case == "custom_name":
        keys = ["signed", WarningName("unsigned")]
    elif case == "custom_container":

        class Names(list):
            pass

        keys = Names(keys)
    elif case == "multidimensional_key":
        table["signed"] = np.zeros((len(table), 2), dtype=np.int64)
    elif case == "custom_table":

        class CustomTable(fast.Table):
            pass

        table = CustomTable(table)
    elif case == "custom_column":

        class CustomColumn(reference.Column):
            pass

        table.replace_column("signed", CustomColumn(table["signed"]))
    elif case == "index":
        table.add_index(["signed", "unsigned"])
    else:
        raise AssertionError(case)
    return table, keys


@pytest.mark.parametrize(
    "case",
    [
        "external_table",
        "external_structured_array",
        "external_array",
        "wrong_external_length",
        "float_key",
        "quantity_key",
        "actual_mask",
        "nine_keys",
        "duplicate_names",
        "missing_name",
        "empty_names",
        "numpy_name",
        "custom_name",
        "custom_container",
        "multidimensional_key",
        "custom_table",
        "custom_column",
        "index",
    ],
)
def test_unsupported_group_inputs_keep_reference_results_failures_and_warning_sequence(case):
    table, keys = fallback_fixture(case)
    expected, error, warns = captured(lambda: reference_group(table, keys))
    with capture_dispatch() as counts:
        actual, actual_error, actual_warns = captured(lambda: table.group_by(keys))
    assert routes_for(counts, "table.group_by") == {"astropy"}
    assert actual_error == error and actual_warns == warns
    if error is None:
        assert_table_equal(actual, expected)


@pytest.mark.parametrize(
    "case",
    [
        "float_key",
        "quantity_key",
        "actual_mask",
        "nine_keys",
        "duplicate_names",
        "missing_name",
        "empty_names",
        "numpy_name",
        "custom_name",
        "custom_container",
        "multidimensional_key",
        "custom_table",
        "custom_column",
        "index",
    ],
)
def test_unsupported_unique_inputs_preserve_failures_and_warnings(case):
    table, keys = fallback_fixture(case)
    expected, error, warns = captured(lambda: reference_unique(table, keys=keys))
    with capture_dispatch() as counts:
        actual, actual_error, actual_warns = captured(lambda: fast.unique(table, keys=keys))
    assert routes_for(counts, "table.unique") == {"astropy"}
    assert actual_error == error and actual_warns == warns
    if error is None:
        assert_table_equal(actual, expected)


@pytest.mark.parametrize("keys_type", [list, tuple])
def test_masked_unique_silent_key_argument_state_transition_matches_reference(keys_type):
    table, keys = fallback_fixture("actual_mask")
    expected_keys, actual_keys = keys_type(keys), keys_type(keys)
    expected, error, warns = captured(lambda: reference_unique(table, expected_keys, silent=True))
    with capture_dispatch() as counts:
        actual, actual_error, actual_warns = captured(
            lambda: fast.unique(table, actual_keys, silent=True)
        )
    assert routes_for(counts, "table.unique") == {"astropy"}
    assert actual_keys == expected_keys
    assert actual_error == error and actual_warns == warns
    if error is None:
        assert actual_keys == ["unsigned"]
        assert_table_equal(actual, expected)


@pytest.mark.parametrize(
    "options", [{"keep": "invalid"}, {"keep": None}, {"keep": np.str_("last")}, {"silent": 1}]
)
def test_unique_options_and_error_precedence_remain_reference(options):
    table = mixed_fixture()
    keys = ["signed", "unsigned"]
    if "keep" in options and options["keep"] in {"invalid", None}:
        keys = ["missing"]
    expected, error, warns = captured(lambda: reference_unique(table, keys=keys, **options))
    with capture_dispatch() as counts:
        actual, actual_error, actual_warns = captured(
            lambda: fast.unique(table, keys=keys, **options)
        )
    assert routes_for(counts, "table.unique") == {"astropy"}
    assert actual_error == error and actual_warns == warns
    if error is None:
        assert_table_equal(actual, expected)
