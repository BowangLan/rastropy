"""Stable grouping when catalogs have repeated contiguous complete-key runs.

Run admission is a performance choice. Independent Python tuple sorting and
typed NumPy lexsort remain the exact row-order/group-boundary oracles for every
layout, including rejection of an unhelpful run shape. Rust unit tests inspect
the internal path-selection thresholds without adding a public test-only API.
"""

import warnings

import astropy.table as reference
import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.testing import assert_array_equal
from test_table import assert_table_equal

import rastropy.table as fast
from rastropy import _native, capture_dispatch, use_backend


def stable_oracle(matrix):
    """Python integers avoid float coercion across uint64/signed boundaries."""
    matrix = np.asarray(matrix)
    rows = matrix.shape[1]
    tuples = [tuple(int(value) for value in matrix[:, row]) for row in range(rows)]
    order = np.asarray(sorted(range(rows), key=tuples.__getitem__), dtype=np.intp)
    if rows == 0:
        return order, np.empty(0, dtype=np.intp)
    boundaries = [0]
    boundaries.extend(
        position for position in range(1, rows)
        if tuples[int(order[position - 1])] != tuples[int(order[position])]
    )
    boundaries.append(rows)
    return order, np.asarray(boundaries, dtype=np.intp)


def check_native(matrix, *, signed=False):
    matrix = np.ascontiguousarray(matrix, dtype=np.int64 if signed else np.uint64)
    before = matrix.copy()
    matrix.flags.writeable = False
    expected = stable_oracle(matrix)
    if signed:
        actual = _native.table_group_indices(matrix[0])
    else:
        actual = _native.table_group_indices_multi(matrix)
    assert len(actual) == 2
    for got, want in zip(actual, expected):
        assert got.dtype == want.dtype == np.dtype(np.intp)
        assert got.ndim == 1
        assert_array_equal(got, want)
    lexsort = np.lexsort(tuple(matrix[key] for key in range(matrix.shape[0] - 1, -1, -1)))
    assert_array_equal(actual[0], lexsort)
    assert_array_equal(np.sort(actual[0]), np.arange(matrix.shape[1], dtype=np.intp))
    # Equal complete keys must retain original row order even when their runs
    # were separated in the original catalog.
    for start, stop in zip(actual[1][:-1], actual[1][1:]):
        assert np.all(np.diff(actual[0][start:stop]) > 0)
    assert_array_equal(matrix, before)
    assert not matrix.flags.writeable
    return actual


@pytest.mark.parametrize("signed", [False, True])
@pytest.mark.parametrize("rows", [0, 1, 2, 255, 256, 257, 4095, 4096, 4097])
def test_empty_singleton_constants_and_size_boundaries(signed, rows):
    dtype = np.int64 if signed else np.uint64
    extrema = [np.iinfo(dtype).min, np.iinfo(dtype).max]
    for value in extrema:
        check_native(np.full((1, rows), value, dtype=dtype), signed=signed)


@pytest.mark.parametrize("key_count", [1, 2, 8])
@pytest.mark.parametrize("rows", [0, 1, 255, 256, 4096])
def test_encoded_constant_tuples_keep_empty_and_single_group_contract(key_count, rows):
    matrix = np.full((key_count, rows), np.iinfo(np.uint64).max, dtype=np.uint64)
    check_native(matrix)


@pytest.mark.parametrize("signed", [False, True])
@pytest.mark.parametrize("extra_run", [False, True])
def test_exact_run_ratio_boundary_and_one_extra_run(signed, extra_run):
    # The internal threshold is at most N/8 complete-key runs. Splitting one
    # run at a row not covered by the small probes must still be rejected by
    # the complete scan. Both routes have identical observable outputs.
    values = np.repeat(np.arange(512), 8).astype(np.int64 if signed else np.uint64)
    if extra_run:
        values[2048] = np.iinfo(values.dtype).max
    check_native(values.reshape(1, -1), signed=signed)


@pytest.mark.parametrize("signed", [False, True])
def test_nonadjacent_duplicate_runs_and_short_individual_spans(signed):
    dtype = np.dtype(np.int64 if signed else np.uint64)
    limits = np.iinfo(dtype)
    keys = np.array([limits.max, limits.min, 7, limits.max, 1, limits.min], dtype=dtype)
    values = np.repeat(keys, [64, 128, 1, 256, 64, 17])
    order, boundaries = check_native(values.reshape(1, -1), signed=signed)
    assert len(boundaries) == len(np.unique(keys)) + 1
    assert len(order) == sum([64, 128, 1, 256, 64, 17])


@pytest.mark.parametrize("reverse", [False, True])
def test_full_width_unsigned_and_encoded_signed_key_priority(reverse):
    signed = np.array([-(2**63), -1, 0, 2**63 - 1, -1, -(2**63)], dtype=np.int64)
    unsigned = np.array([2**64 - 1, 2**63, 2**53 + 1, 0, 2**63, 1], dtype=np.uint64)
    flag = np.array([1, 0, 1, 0, 0, 1], dtype=np.uint64)
    encoded_signed = signed.view(np.uint64) ^ np.uint64(1 << 63)
    matrix = np.repeat(
        np.vstack((encoded_signed, unsigned, flag)), [128, 64, 8, 32, 256, 128], axis=1
    )
    if reverse:
        matrix = matrix[::-1].copy()
    check_native(matrix)


@pytest.mark.parametrize("key_count", [2, 8])
def test_only_the_complete_key_tuple_can_form_a_run(key_count):
    matrix = np.zeros((key_count, 4096), dtype=np.uint64)
    matrix[-1] = np.arange(4096, dtype=np.uint64) % 2
    check_native(matrix)


def test_deceptive_dense_probe_regions_do_not_override_complete_run_scan():
    rows = 4096
    values = np.arange(rows, dtype=np.int64)
    values[:33] = -1
    step = (rows - 17) // 3
    for window in range(4):
        start = window * step
        values[start:start + 17] = -1
    # This input passes the density probes but contains almost N runs. The
    # exact scan must abort compression rather than drop or merge distinct keys.
    check_native(values.reshape(1, -1), signed=True)
    check_native(np.vstack((values.view(np.uint64), np.zeros(rows, dtype=np.uint64))))


@given(
    seed=st.integers(0, 2**32 - 1),
    key_count=st.integers(1, 8),
    layout=st.sampled_from(["clustered", "fragmented", "shuffled"]),
)
@settings(max_examples=24, deadline=None)
def test_seeded_full_width_run_layouts_match_independent_stable_oracles(seed, key_count, layout):
    rng = np.random.default_rng(seed)
    representatives = rng.bit_generator.random_raw(key_count * 64).reshape(key_count, 64)
    representatives[:, 17::18] = representatives[:, :len(range(17, 64, 18))]
    if layout == "fragmented":
        matrix = np.repeat(np.tile(representatives, (1, 4)), 16, axis=1)
    else:
        matrix = np.repeat(representatives, 64, axis=1)
    if layout == "shuffled":
        matrix = np.ascontiguousarray(matrix[:, rng.permutation(matrix.shape[1])])
    check_native(matrix)


@pytest.mark.parametrize("layout", ["clustered", "fragmented", "shuffled"])
@pytest.mark.parametrize("mixed", [False, True])
@pytest.mark.parametrize("container", [fast.Table, fast.QTable])
def test_public_group_unique_state_and_metadata_for_catalog_layouts(layout, mixed, container):
    rng = np.random.default_rng(405)
    representative = rng.permutation(128)
    if layout == "fragmented":
        ids = np.repeat(np.tile(representative, 4), 16)
    else:
        ids = np.repeat(representative, 64)
    if layout == "shuffled":
        ids = ids[rng.permutation(len(ids))]
    # An affine permutation modulo 2**64 retains bits above the signed and
    # exact-float ranges. The single-key legacy path separately uses int64.
    wide = ids.astype(np.uint64) * np.uint64(6364136223846793005) + np.uint64(1 << 63)
    table = container({
        "source": wide if mixed else ids.astype(np.int64) - 64,
        "band": (ids % 5).astype(np.uint8),
        "flag": (ids % 2).astype(bool),
        "row": np.arange(len(ids), dtype=np.int64),
        "value": rng.normal(17, 0.2, len(ids)),
    }, meta={"catalog": ["synthetic contiguous observations"]})
    table["value"].unit = "mag"
    table["value"].description = "Unchanged observed-value payload"
    table["value"].meta = {"calibration": ["A"]}
    table["source"].format = "d"
    keys = ["band", "source", "flag"] if mixed else "source"
    saved = table.copy()
    with use_backend("astropy"), warnings.catch_warnings(record=True) as reference_warnings:
        expected = reference.Table.group_by(table, keys)
    with capture_dispatch() as routes, warnings.catch_warnings(record=True) as actual_warnings:
        actual = table.group_by(keys)
    assert {
        backend for operation, backend, reason in routes if operation == "table.group_by"
    } == {"rust"}
    assert [(w.category, str(w.message)) for w in actual_warnings] == [
        (w.category, str(w.message)) for w in reference_warnings
    ]
    assert_table_equal(actual, expected)
    # Mixed numeric coercion can itself erase uint64 precision, so construct
    # Python tuples from the original typed columns, not from a common array.
    names = [keys] if isinstance(keys, str) else keys
    order = sorted(range(len(table)), key=lambda row: tuple(int(table[key][row]) for key in names))
    assert_array_equal(actual["row"], order)
    for keep in ("first", "last", "none"):
        with use_backend("astropy"):
            expected_unique = reference.unique(table, keys=keys, keep=keep)
        with capture_dispatch() as routes:
            actual_unique = fast.unique(table, keys=keys, keep=keep)
        assert {
            backend for operation, backend, reason in routes if operation == "table.unique"
        } == {"rust"}
        assert_table_equal(actual_unique, expected_unique)
    assert_table_equal(table, saved)
    assert all(not np.shares_memory(actual[name], table[name]) for name in table.colnames)


@pytest.mark.parametrize("multi", [False, True])
def test_native_run_fast_path_retains_layout_alignment_and_dtype_failures(multi):
    rows = 4096
    values = np.repeat(np.arange(64), 64).astype(np.uint64 if multi else np.int64)
    array = values.reshape(1, -1) if multi else values
    function = _native.table_group_indices_multi if multi else _native.table_group_indices
    before = array.copy()
    storage = np.empty(array.nbytes + 1, dtype=np.uint8)
    unaligned = np.ndarray(array.shape, dtype=array.dtype, buffer=storage, offset=1)
    unaligned[:] = array
    assert unaligned.flags.c_contiguous and not unaligned.flags.aligned
    with pytest.raises(ValueError, match="aligned and C-contiguous"):
        function(unaligned)
    strided = np.repeat(array, 2, axis=-1)[..., ::2]
    assert not strided.flags.c_contiguous
    with pytest.raises(ValueError, match="aligned and C-contiguous"):
        function(strided)
    with pytest.raises(TypeError):
        function(array.astype(np.float64))
    assert_array_equal(array, before)
    assert rows == array.shape[-1]
