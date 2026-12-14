"""Pinned compiled-rank sort/indexer parity, not a speed or coverage benchmark.

The bounded patterns adapt the NumPy2.5.5 generic-sort design at commit
 afcbc6d21a88a7b59c5bfe115198e24ed51b3dae and Astropy7.2.4 join_inner at
 8b9b5cb9eefc8b6f3821fa09189eadeb5e749947. Original BSD notices/sources are
retained in docs/prototypes/duplicate-join-design. No /tmp runtime dependency.

For each NONEMPTY base pattern, append one absent right label. Every group then
has a missing side, so outer indexers reconstruct the ENTIRE combined generic
sort permutation. These973 augmented cases are not the original973 unmodified
surrogate inputs: two empty bases become explicitly named nonempty controls,
and the extra row can change partition/heap history. Random cases have isolated
per-case seeds; mixed-key classes use independent Python tuples and selected
sparse uint64 label remaps. Raw-bool patterns are normalized rank preparations,
not a claim that this uint64-only private API accepts Boolean storage. Heap
branch counts are not instrumented here. Direct Rust unit tests retain original
heap regressions.
"""

import itertools
from collections import Counter

import astropy
import numpy as np
import pytest
from astropy.table import _np_utils
from rastropy_test_identity import package_runtime_identity  # noqa: F401

from rastropy import _native

SEED = 20261206
U64_MAX = (1 << 64) - 1
PINNED_ORACLES = pytest.mark.skipif(
    np.__version__ != "2.5.5" or astropy.__version__ != "7.2.4",
    reason="generic unstable-order oracle is explicitly pinned to NumPy2.5.5/Astropy7.2.4",
)


def _sort_cases():
    cases = []
    for alphabet, maximum in [(2, 8), (3, 4)]:
        for n in range(maximum + 1):
            for ordinal, values in enumerate(itertools.product(range(alphabet), repeat=n)):
                label = f"alphabet{alphabet}-n{n}-{ordinal}"
                if not values:
                    # Private join requires both sides nonempty. Do not silently
                    # describe this substitute as the original empty input.
                    values = (0,) if alphabet == 2 else (U64_MAX,)
                    label += "-NONEMPTY-boundary-substitute"
                cases.append(pytest.param(("literal", values), id=label))
    for n in [
        15,
        16,
        17,
        31,
        32,
        33,
        63,
        64,
        65,
        127,
        128,
        129,
        255,
        256,
        257,
        511,
        512,
        513,
        1023,
        1024,
        1025,
        2048,
        4096,
        8192,
    ]:
        for pattern in [
            "equal",
            "mod7",
            "reverse-mod7",
            "sorted-runs",
            "reverse-runs",
            "random5",
            "organpipe",
        ]:
            cases.append(pytest.param(("pattern", n, pattern), id=f"{pattern}-n{n}"))
        if n % 4 == 0:
            for divisor in [1, 2, 4, 16]:
                cases.append(
                    pytest.param(("adversary", n, divisor), id=f"adversary-div{divisor}-n{n}")
                )
    for count in range(1, 9):
        for n in [17, 64, 257, 512]:
            for storage in ["plain", "big-endian", "strided", "readonly"]:
                cases.append(
                    pytest.param(("mixed", count, n, storage), id=f"mixed{count}-{storage}-n{n}")
                )
    for n in [6, 17, 32, 64, 257]:
        cases.append(pytest.param(("raw-bool", n), id=f"raw-bool-logical-ranks-n{n}"))
    assert len(cases) == 973
    return cases


def _mixed_ranks(count, n, storage):
    pool_specs = [
        ("i8", [-(2**63), -(2**53) - 1, -1, 0, 1, 2**53 + 1, 2**63 - 1]),
        ("u8", [0, 1, 2**53 + 1, 2**63 - 1, 2**63, 2**63 + 1, U64_MAX]),
        ("i1", [-128, -7, -1, 0, 1, 8, 127]),
        ("u1", [0, 1, 2, 3, 127, 128, 255]),
        ("i2", [-32768, -3, -1, 0, 1, 300, 32767]),
        ("u2", [0, 1, 2, 3, 255, 32768, 65535]),
        ("i4", [-(2**31), -99, -1, 0, 1, 500, 2**31 - 1]),
        ("?", [0, 1, 2, 255, 0, 2, 1]),
    ]
    fields = [
        (str(k), np.dtype(pool_specs[k][0]).newbyteorder(">" if storage == "big-endian" else "="))
        for k in range(count)
    ]
    backing = np.empty(n * (2 if storage == "strided" else 1), dtype=fields)
    record = backing[::2] if storage == "strided" else backing
    selected = np.random.default_rng(SEED + count * 1000 + n).integers(0, 7, n)
    for k in range(count):
        dtype, values = pool_specs[k]
        pool = (
            np.asarray(values, dtype="u1").view("?")
            if dtype == "?"
            else np.asarray(values, dtype=dtype)
        )
        record[str(k)] = pool[selected]
    if storage == "readonly":
        record.setflags(write=False)
    keys = list(record.dtype.names)
    if count % 2 == 0:
        keys.reverse()
    # Independent Python tuples, not the native grouping/encoding being tested.
    tuples = [tuple(record[key][i].item() for key in keys) for i in range(n)]
    classes = {key: rank for rank, key in enumerate(sorted(set(tuples)))}
    dense = np.fromiter((classes[key] for key in tuples), dtype="u8", count=n)
    if count % 2 == 0:
        # Strictly increasing sparse labels exercise all64 bits in the actual
        # native rank buffer without any integer->float conversion.
        labels = np.array([0, 1, 2**53 - 1, 2**53 + 1, 2**63 - 1, 2**63, U64_MAX], dtype="u8")
        dense = labels[dense]
    return dense


def _rank_values(spec):
    family = spec[0]
    if family == "literal":
        return np.asarray(spec[1], dtype="u8")
    if family == "mixed":
        return _mixed_ranks(*spec[1:])
    if family == "raw-bool":
        raw = np.resize(np.array([2, 1, 255, 0, 1, 2], dtype="u1"), spec[1])
        return raw.view("?").astype("u8")
    n = spec[1]
    if family == "adversary":
        values = [v for odd in range(1, n // 2, 2) for v in (odd, odd + n // 2)]
        values += list(range(2, n + 1, 2))
        return np.asarray(values, dtype="u8") // np.uint64(spec[2])
    index = np.arange(n, dtype="u8")
    pattern = spec[2]
    if pattern == "equal":
        return np.zeros(n, dtype="u8")
    if pattern == "mod7":
        return index % np.uint64(7)
    if pattern == "reverse-mod7":
        return (index % np.uint64(7))[::-1]
    if pattern == "sorted-runs":
        return index // np.uint64(4)
    if pattern == "reverse-runs":
        return (index // np.uint64(4))[::-1]
    if pattern == "random5":
        return np.random.default_rng(SEED + n).integers(0, 5, n, dtype="u8")
    if pattern == "organpipe":
        return np.minimum(index, index[::-1])
    raise AssertionError(spec)


def _append_absent(values):
    values = np.asarray(values, dtype="u8")
    assert 1 <= len(values) <= 8192
    present = {int(value) for value in values}
    absent = 0  # Python integers avoid uint64 overflow even at U64_MAX.
    while absent in present:
        absent += 1
    assert absent <= len(values) and absent <= U64_MAX
    combined = np.empty(len(values) + 1, dtype="u8")
    combined[:-1], combined[-1] = values, absent
    return combined


def _structured_order(values):
    records = np.empty(len(values), dtype=[("rank", "u8")])
    records["rank"] = values
    return records.argsort(order=["rank"])


def _assert_buffers(actual, expected_length):
    assert type(actual) is tuple and len(actual) == 4
    for position, array in enumerate(actual):
        assert type(array) is np.ndarray
        assert array.dtype == np.dtype(np.intp if position % 2 == 0 else np.bool_)
        assert array.shape == (expected_length,)
        assert array.flags.c_contiguous and array.flags.aligned
        if position % 2:
            assert np.all(array.view("u1") <= 1)


@PINNED_ORACLES
@pytest.mark.parametrize("spec", _sort_cases())
def test_augmented_pattern_observes_full_compiled_structured_sort(spec):
    ranks = _append_absent(_rank_values(spec))
    assert len(ranks) <= 8193
    before = ranks.tobytes()
    expected = _structured_order(ranks)
    left_rows = len(ranks) - 1
    actual = _native.table_join_ranked_linear(ranks, left_rows, "outer")
    assert actual is not None
    _assert_buffers(actual, len(ranks))
    left, left_mask, right, right_mask = actual
    # Absent right key cannot match a left row. All other groups are left-only.
    assert np.count_nonzero(left_mask) == 1
    assert np.count_nonzero(~right_mask) == 1
    permutation = np.where(left_mask, right + left_rows, left)
    np.testing.assert_array_equal(permutation, expected)
    assert ranks.tobytes() == before
    assert all(not np.shares_memory(array, ranks) for array in actual)


def _join_cases():
    cases = [
        ([0] * 16, [0]),
        ([0], [0] * 16),
        ([0] * 8 + [1] * 8, [0, 1]),
        ([0, 1], [0] * 8 + [1] * 8),
        (list(range(16)), list(range(16, 32))),
        ([0, 0, 1, 2], [0, 1, 1, 3, 3]),
        ([U64_MAX, U64_MAX, 2**63, 0], [U64_MAX, 2**63, 2**63, 1]),
        ([0, 0], [0, 0]),
        ([0] * 16, [0] * 16),
    ]
    rng = np.random.default_rng(SEED)
    for _ in range(60):
        cases.append(
            (
                rng.integers(0, 5, int(rng.integers(1, 17))).tolist(),
                rng.integers(0, 5, int(rng.integers(1, 17))).tolist(),
            )
        )
    return [
        pytest.param(left, right, id=f"bounded-pair-{index}")
        for index, (left, right) in enumerate(cases)
    ]


def _independent_bound(left, right, mode):
    lc, rc = Counter(left), Counter(right)
    keys = lc.keys() | rc.keys()
    linear = all(min(lc[key], rc[key]) <= 1 for key in keys)
    if mode == "inner":
        output = sum(lc[key] * rc[key] for key in keys)
    elif mode == "outer":
        output = sum(max(lc[key], 1) * max(rc[key], 1) for key in keys)
    elif mode == "left":
        output = sum(lc[key] * max(rc[key], 1) for key in keys)
    else:
        output = sum(max(lc[key], 1) * rc[key] for key in keys)
    return linear, output


@PINNED_ORACLES
@pytest.mark.parametrize("left,right", _join_cases())
@pytest.mark.parametrize("mode,code", [("inner", 0), ("outer", 1), ("left", 2), ("right", 3)])
def test_linear_cartesian_indexers_match_original_cython(left, right, mode, code):
    assert 1 <= len(left) <= 16 and 1 <= len(right) <= 16
    linear, bound = _independent_bound(left, right, mode)
    assert bound <= 256  # BEFORE either reference Cartesian operation.
    ranks = np.asarray(left + right, dtype="u8")
    before = ranks.tobytes()
    actual = _native.table_join_ranked_linear(ranks, len(left), mode)
    if not linear:
        assert actual is None
    else:
        assert bound <= len(ranks)
        order = _structured_order(ranks)
        sorted_ranks = ranks[order]
        boundaries = np.flatnonzero(np.r_[True, sorted_ranks[1:] != sorted_ranks[:-1], True])
        expected = _np_utils.join_inner(boundaries, order, len(left), code)
        assert expected[1] == bound
        _assert_buffers(actual, bound)
        for observed, reference in zip(actual, expected[2:]):
            assert observed.dtype == reference.dtype
            np.testing.assert_array_equal(observed, reference)
            assert observed.tobytes() == reference.tobytes()
    assert ranks.tobytes() == before


@pytest.mark.parametrize("mode", ["inner", "outer", "left", "right"])
def test_many_many_rejects_even_when_small_product_fits_linear_count(mode):
    # 2x2 has NOut==inputN, but still violates the per-group admission rule.
    assert _native.table_join_ranked_linear(np.zeros(4, dtype="u8"), 2, mode) is None


def test_large_rejected_group_never_calls_unbounded_reference_product():
    # A 4096x4096 reference Cartesian result is never allocated or invoked.
    ranks = np.zeros(8192, dtype="u8")
    assert _native.table_join_ranked_linear(ranks, 4096, "outer") is None


@pytest.mark.parametrize(
    "left,exception",
    [
        (0, ValueError),
        (2, ValueError),
        (3, ValueError),
        (2**31, ValueError),
        (-1, OverflowError),
        (2**100, OverflowError),
        (1.5, TypeError),
        ("1", TypeError),
        (None, TypeError),
    ],
)
def test_invalid_split_guards(left, exception):
    ranks = np.array([0, 1], dtype="u8")
    before = ranks.tobytes()
    with pytest.raises(exception):
        _native.table_join_ranked_linear(ranks, left, "outer")
    assert ranks.tobytes() == before


@pytest.mark.parametrize(
    "ranks,left",
    [(np.empty(0, dtype="u8"), 0), (np.array([0], dtype="u8"), 0), (np.array([0], dtype="u8"), 1)],
)
def test_empty_side_guards(ranks, left):
    with pytest.raises(ValueError, match="nonempty"):
        _native.table_join_ranked_linear(ranks, left, "outer")


@pytest.mark.parametrize("mode", ["", "OUTER", "cartesian", "left ", "\N{SNOWMAN}"])
def test_invalid_modes_reject_without_mutation(mode):
    ranks = np.array([0, 1], dtype="u8")
    with pytest.raises(ValueError, match="mode"):
        _native.table_join_ranked_linear(ranks, 1, mode)
    np.testing.assert_array_equal(ranks, [0, 1])


@pytest.mark.parametrize("dtype", ["i8", "i4", "u4", "f8", "f4", "?", "c16", "O"])
def test_wrong_dtype_is_not_silently_cast(dtype):
    ranks = np.array([0, 1], dtype=dtype)
    with pytest.raises(TypeError):
        _native.table_join_ranked_linear(ranks, 1, "outer")


@pytest.mark.parametrize("value", [[0, 1], np.array(0, dtype="u8"), np.zeros((2, 2), dtype="u8")])
def test_non_array_or_wrong_dimensions_reject(value):
    with pytest.raises(TypeError):
        _native.table_join_ranked_linear(value, 1, "outer")


def test_nonnative_byteorder_rejects_before_reading_as_native_words():
    dtype = np.dtype("u8").newbyteorder("S")
    ranks = np.array([0, U64_MAX], dtype=dtype)
    before = ranks.tobytes()
    with pytest.raises((TypeError, ValueError)):
        _native.table_join_ranked_linear(ranks, 1, "outer")
    assert ranks.tobytes() == before


@pytest.mark.parametrize("offset", range(1, 8))
def test_unaligned_contiguous_buffers_reject_before_slice_borrow(offset):
    backing = np.zeros(8 * 8 + offset, dtype="u1")
    ranks = np.ndarray(8, dtype="u8", buffer=backing, offset=offset)
    ranks[:] = np.arange(8)
    assert ranks.flags.c_contiguous and not ranks.flags.aligned
    before = backing.tobytes()
    with pytest.raises(ValueError, match="aligned"):
        _native.table_join_ranked_linear(ranks, 4, "outer")
    assert backing.tobytes() == before


@pytest.mark.parametrize("reverse", [False, True])
def test_noncontiguous_buffers_reject_without_normalizing(reverse):
    backing = np.arange(16, dtype="u8")
    ranks = backing[::-1] if reverse else backing[::2]
    assert not ranks.flags.c_contiguous
    before = backing.tobytes()
    with pytest.raises(ValueError, match="contiguous"):
        _native.table_join_ranked_linear(ranks, 1, "outer")
    assert backing.tobytes() == before


@PINNED_ORACLES
def test_readonly_full_width_input_is_owned_and_outputs_do_not_alias():
    ranks = np.array([U64_MAX, 2**63, 2**53 + 1, 0, 2**63, U64_MAX, 1], dtype="u8")
    ranks.setflags(write=False)
    before = ranks.tobytes()
    actual = _native.table_join_ranked_linear(ranks, 4, "outer")
    _assert_buffers(actual, 5)
    order = _structured_order(ranks)
    sorted_ranks = ranks[order]
    boundaries = np.flatnonzero(np.r_[True, sorted_ranks[1:] != sorted_ranks[:-1], True])
    expected = _np_utils.join_inner(boundaries, order, 4, 1)[2:]
    for observed, reference in zip(actual, expected):
        np.testing.assert_array_equal(observed, reference)
        assert not np.shares_memory(observed, ranks)
    actual[0][:] = 0  # Output mutation must not reach the read-only input.
    assert ranks.tobytes() == before and not ranks.flags.writeable
