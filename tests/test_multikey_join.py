"""Small deterministic Astropy oracles for the isolated integer-key join.

The fixture keys are ordinary Python/NumPy values, not the encoded native
indexer representation. Reference and candidate receive independent fixtures.
"""

import warnings
from collections import Counter
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from astropy import table as reference
from astropy import units as u
from rastropy_test_identity import (
    PACKAGE_ROOT,
    package_runtime_identity,  # noqa: F401
)

import rastropy
from rastropy import _native, capture_dispatch, use_backend
from rastropy import table as fast

assert Path(rastropy.__file__).resolve().parent == PACKAGE_ROOT
assert Path(fast.__file__).resolve() == PACKAGE_ROOT / "table/__init__.py"

# Test-admission incident retained for the final evidence: before2026-12-06
# 11:16:47UTC, unified-exec session35966 returned137 during this file's initial
# rerun. Its PID/exact start time were not exposed by the tool; no traceback
# identified the active parameter. That revision lacked output-cardinality
# preflight and included4096/side empty/repeated-key options, which can produce
# large Cartesian results. This is not a measured parity failure. The unsafe
# option cases are now independently bounded tiny tests and every larger
# fixture receives the independent Python tuple-count bound below.
PRIOR_ADMISSION_INCIDENT = {
    "tool_session": 35966,
    "exit_code": 137,
    "process_pid": None,
    "reported_before_utc": "2026-12-06 11:16:47",
    "classification": "unbounded-test-fixture admission failure; no parity verdict",
}


class CustomTable(fast.Table):
    pass


class CustomColumn(reference.Column):
    pass


def capture(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = call()
        except Exception as error:
            value, failure = None, (type(error), str(error))
        else:
            failure = None
    return value, failure, [(type(w.message), str(w.message)) for w in caught]


def stored_values(column):
    # Base ndarray reads preserve masked slots, NaN payloads and zero signs.
    data = np.ndarray.view(column, np.ndarray)
    return data.tolist() if data.dtype.hasobject else np.ndarray.tobytes(data)


def fill_storage(column):
    raw = object.__getattribute__(column, "__dict__")
    if "_fill_value" not in raw:
        return ("missing",)
    value = raw["_fill_value"]
    if value is None:
        return ("none",)
    data = np.asarray(value)
    return (data.dtype.str, data.shape, data.tolist() if data.dtype.hasobject else data.tobytes())


def column_state(column):
    data = np.ndarray.view(column, np.ndarray)
    mask = None
    if isinstance(column, reference.MaskedColumn):
        mask = (column.mask.shape, column.mask.dtype.str, column.mask.tobytes())
    info = column.info
    return {
        "class": type(column),
        "dtype": data.dtype.str,
        "shape": data.shape,
        "strides": data.strides,
        "flags": data.flags.num,
        "payload": stored_values(column),
        "mask": mask,
        "fill_storage": fill_storage(column),
        "name": info.name,
        "unit": getattr(column, "unit", None),
        "format": info.format,
        "description": info.description,
        "meta": deepcopy(info.meta),
    }


def table_state(table):
    return {
        "class": type(table),
        "names": table.colnames,
        "masked": table.masked,
        "meta": deepcopy(table.meta),
        "columns": [column_state(c) for c in table.columns.values()],
        "indices": tuple(id(x) for x in table.indices),
        "raw_group": id(object.__getattribute__(table, "__dict__").get("_groups")),
    }


def assert_table(actual, expected):
    assert type(actual) is type(expected)
    assert actual.colnames == expected.colnames
    assert actual.masked == expected.masked
    assert actual.meta == expected.meta
    assert list(actual.meta) == list(expected.meta)
    for name in expected.colnames:
        a, b = actual[name], expected[name]
        assert type(a) is type(b), name
        assert a.dtype == b.dtype and a.dtype.str == b.dtype.str, name
        assert a.shape == b.shape, name
        assert stored_values(a) == stored_values(b), name  # Includes masked fill bytes.
        assert (
            a.unit == b.unit
            and a.info.format == b.info.format
            and a.info.description == b.info.description
        ), name
        assert a.info.meta == b.info.meta, name
        if isinstance(b, reference.MaskedColumn):
            assert a.mask.tobytes() == b.mask.tobytes(), name
            assert fill_storage(a) == fill_storage(b), name


def alias_relations(out, left, right):
    result = []
    for name, col in out.columns.items():
        for side, table in (("left", left), ("right", right)):
            for source_name, source in table.columns.items():
                mask_alias = (
                    bool(np.shares_memory(col.mask, source.mask))
                    if isinstance(col, reference.MaskedColumn)
                    and isinstance(source, reference.MaskedColumn)
                    else None
                )
                result.append(
                    (
                        name,
                        side,
                        source_name,
                        bool(np.shares_memory(np.asarray(col), np.asarray(source))),
                        mask_alias,
                        col.info.meta is source.info.meta,
                    )
                )
    return result


def key_values(ids, dtype, *, unique):
    dtype = np.dtype(dtype)
    values = []
    for item in ids.tolist():
        item = int(item)
        if dtype.kind == "b":
            value = bool(item % 2)
        elif unique and dtype.itemsize == 8 and dtype.kind == "u":
            edge = (
                0,
                1,
                (1 << 64) - 1,
                1 << 63,
                (1 << 63) - 1,
                (1 << 53) + 1,
                (1 << 53) - 1,
                1 << 53,
            )
            value = edge[item] if item < len(edge) else (1 << 64) - 1 - item
        elif unique and dtype.itemsize == 8:
            edge = (-(1 << 63), (1 << 63) - 1, -1, 0, 1, (1 << 53) + 1, -((1 << 53) + 1), 1 << 53)
            value = edge[item] if item < len(edge) else -(1 << 63) + item
        elif unique:
            value = int(np.iinfo(dtype).min) + item
        elif dtype.kind == "i":
            value = item % 101 - 50
        else:
            value = item % 101
        values.append(value)
    return np.asarray(values, dtype=dtype)


def layout_array(values, layout):
    if layout == "strided":
        storage = np.empty(len(values) * 2, dtype=values.dtype)
        storage[::2] = values
        return storage[::2]
    if layout == "unaligned" and values.dtype.itemsize > 1:
        storage = np.empty(values.nbytes + 1, dtype=np.uint8)
        out = np.ndarray(values.shape, dtype=values.dtype, buffer=storage, offset=1)
        out[:] = values
        return out
    if layout == "endian" and values.dtype.itemsize > 1:
        return values.astype(values.dtype.newbyteorder(">"))
    return values


def fixture_pair(
    schema=("i8", "u8"),
    *,
    seed=17,
    size=4096,
    layout="plain",
    cls=fast.Table,
    masked_payload=False,
    masked_key=False,
    overlap="partial",
):
    rng = np.random.default_rng(seed)
    if overlap == "disjoint":
        ids = [np.arange(size), np.arange(size, size * 2)]
    elif overlap == "identical":
        ids = [np.arange(size), np.arange(size)]
    else:
        # Shared exact extreme keys are guaranteed; remaining membership/order
        # is randomized independently on each side.
        ids = [
            np.concatenate(
                (np.arange(8), rng.choice(np.arange(8, size + size // 2), size - 8, replace=False))
            )
            for _ in range(2)
        ]
    tables = []
    for side, source_ids in zip(("left", "right"), ids, strict=True):
        source_ids = source_ids[rng.permutation(len(source_ids))]
        columns = []
        for number, dtype in enumerate(schema):
            values = key_values(source_ids, dtype, unique=number == len(schema) - 1)
            values = layout_array(values, layout)
            key_class = reference.MaskedColumn if masked_key else reference.Column
            kwargs = {"mask": np.zeros(size, dtype=bool)} if masked_key else {}
            columns.append(key_class(values, name="k" + str(number), copy=False, **kwargs))
        payload = reference.MaskedColumn if masked_payload else reference.Column
        kwargs = {"mask": source_ids % 29 == 0, "fill_value": -9123.5} if masked_payload else {}
        flux = payload(
            source_ids.astype(np.float64) + 0.125,
            name=side + "_flux",
            unit=u.Jy,
            description=side + " flux",
            meta={"origin": side, "nested": [1, 2]},
            **kwargs,
        )
        flux.format = ".6f"
        columns += [
            flux,
            reference.Column(np.column_stack((source_ids, -source_ids)), name=side + "_vector"),
            reference.Column(
                np.asarray(["s" + str(x) for x in source_ids], dtype="U8"), name=side + "_text"
            ),
        ]
        table = cls(columns, copy=False, meta={"instrument": "same", side: {"source": side}})
        # Explicitly initialize existing info/meta fields before the operation
        # so lazy metadata observation is not itself the measured state change.
        for col in table.columns.values():
            _ = col.info
            _ = col.meta if hasattr(col, "meta") else None
        tables.append(table)
    return tables


def check_differential(
    factory, options, backend, *, inputs_unchanged=True, allow_linear_duplicates=False
):
    ref_left, ref_right = factory()
    left, right = factory()
    assert max(len(left), len(right), len(ref_left), len(ref_right)) <= 5000
    if backend == "rust" or max(len(left), len(right)) > 16:
        keys = options.get("keys")
        keys = (
            [name for name in left.colnames if name in right.colnames]
            if keys is None
            else [keys]
            if isinstance(keys, str)
            else list(keys)
        )
        assert keys and len(set(keys)) == len(keys)
        assert all(name in left.colnames and name in right.colnames for name in keys)

        def tuple_counts(table):
            columns = [np.asarray(table[name]).tolist() for name in keys]
            return Counter(zip(*columns, strict=True))

        lc, rc = tuple_counts(left), tuple_counts(right)
        if backend == "rust":
            if allow_linear_duplicates:
                assert all(
                    min(lc.get(key, 0), rc.get(key, 0)) <= 1 for key in lc.keys() | rc.keys()
                )
            else:
                assert len(lc) == len(left) and len(rc) == len(right)
        # Each fixture's full tuple multiplicities provide an oracle-independent
        # bound BEFORE calling either join; no indexer logic is mirrored here.
        bound = sum(count * rc.get(key, 0) for key, count in lc.items())
        mode = options.get("join_type", "inner")
        if mode in ("outer", "left"):
            bound += sum(count for key, count in lc.items() if key not in rc)
        if mode in ("outer", "right"):
            bound += sum(count for key, count in rc.items() if key not in lc)
        assert bound <= len(left) + len(right) <= 10000
    ref_before = (table_state(ref_left), table_state(ref_right))
    before = (table_state(left), table_state(right))
    expected, error, expected_warnings = capture(
        lambda: reference.join(ref_left, ref_right, **options)
    )
    with capture_dispatch() as routes:
        actual, actual_error, actual_warnings = capture(lambda: fast.join(left, right, **options))
    assert actual_error == error
    assert actual_warnings == expected_warnings
    if inputs_unchanged:
        assert (table_state(ref_left), table_state(ref_right)) == ref_before
        assert (table_state(left), table_state(right)) == before
    if error is None:
        assert_table(actual, expected)
        assert alias_relations(actual, left, right) == alias_relations(
            expected, ref_left, ref_right
        )
    emitted = {key[1] for key in routes if key[0] == "table.join"}
    if backend is not None:
        assert emitted == {backend}, routes
    return actual, error, actual_warnings, routes


SCHEMAS = [
    ("i8",),
    ("u8",),
    ("?", "u8"),
    ("i1", "u2"),
    ("u1", "i2", "u4"),
    ("?", "i1", "u1", "i2", "u2", "i4", "u4", "i8"),
]


@pytest.mark.parametrize("schema", SCHEMAS)
@pytest.mark.parametrize("mode", ["inner", "outer", "left", "right"])
def test_native_integer_domains_match_reference_values_order_and_raw_masks(schema, mode):
    keys = ["k" + str(i) for i in range(len(schema))]
    check_differential(
        lambda: fixture_pair(schema, seed=101 + len(schema), masked_payload=True),
        {"keys": keys, "join_type": mode, "metadata_conflicts": "silent"},
        "rust",
    )


@pytest.mark.parametrize("mode", ["inner", "outer", "left", "right"])
@pytest.mark.parametrize("keep_order", [False, True])
def test_keep_order_in_all_four_modes_preserves_reference_warning_and_order(mode, keep_order):
    check_differential(
        lambda: fixture_pair(("?", "u8"), seed=997),
        {"keys": ("k0", "k1"), "join_type": mode, "keep_order": keep_order},
        "astropy" if mode == "outer" and keep_order else "rust",
    )


@pytest.mark.parametrize("keys", [None, ["k0", "k1"], ("k0", "k1")])
@pytest.mark.parametrize("overlap", ["disjoint", "identical"])
def test_default_list_tuple_keys_with_no_matches_or_identical_extreme_keys(keys, overlap):
    check_differential(
        lambda: fixture_pair(("?", "u8"), overlap=overlap),
        {"keys": keys, "join_type": "outer"},
        "rust",
    )


@pytest.mark.parametrize("layout", ["plain", "strided", "unaligned", "endian"])
def test_native_key_storage_layouts_are_read_without_mutation(layout):
    def factory():
        return fixture_pair(("?", "i8", "u8"), layout=layout)

    left, _ = factory()
    if layout == "strided":
        assert left["k2"].strides[0] > left["k2"].dtype.itemsize
    if layout == "unaligned":
        assert not left["k2"].flags.aligned
    if layout == "endian":
        assert left["k2"].dtype.byteorder == ">"
    check_differential(factory, {"keys": ["k0", "k1", "k2"], "join_type": "outer"}, "rust")


def test_unmasked_masked_key_class_stays_native_and_preserves_underlying_values():
    check_differential(
        lambda: fixture_pair(("?", "u8"), masked_key=True, masked_payload=True),
        {"keys": ("k0", "k1"), "join_type": "outer"},
        "rust",
    )


@pytest.mark.parametrize("policy", ["warn", "silent", "error"])
def test_metadata_and_column_unit_conflicts_match_every_warning_or_error(policy):
    def factory():
        left, right = fixture_pair(("i2", "u8"))
        left.meta["instrument"], right.meta["instrument"] = "A", "B"
        left["k1"].unit, right["k1"].unit = u.m, u.cm
        left["k1"].description, right["k1"].description = "first", "second"
        left.rename_column("left_flux", "flux")
        right.rename_column("right_flux", "flux")
        return left, right

    check_differential(
        factory,
        {
            "keys": ["k0", "k1"],
            "metadata_conflicts": policy,
            "uniq_col_name": "{table_name}:{col_name}",
            "table_names": ["L", "R"],
        },
        None if policy == "error" else "rust",
    )


@pytest.mark.parametrize(
    "case",
    [
        "small",
        "empty_left",
        "empty_right",
        "duplicate_left",
        "duplicate_right",
        "masked_key",
        "qtable",
        "custom_table",
        "custom_column",
        "float_key",
        "string_key",
        "kind_mismatch",
        "width_mismatch",
        "nine_keys",
        "missing_key",
        "invalid_mode",
        "join_funcs",
        "separate_keys",
        "numpy_keep_order",
        "invalid_metadata_policy",
    ],
)
def test_unsupported_domains_options_and_failures_keep_reference_fallback(case):
    def factory():
        # Large fallback fixtures below have an independent tuple-cardinality
        # bound; all other unsupported/error inputs stay at16 rows per side.
        large_bounded = {
            "small",
            "duplicate_left",
            "duplicate_right",
            "float_key",
            "string_key",
            "kind_mismatch",
            "width_mismatch",
            "nine_keys",
        }
        size = 4095 if case == "small" else 4096 if case in large_bounded else 16
        left, right = fixture_pair(("i2", "u8"), size=size)
        if case == "empty_left":
            left = left[:0]
        elif case == "empty_right":
            right = right[:0]
        elif case in ("duplicate_left", "duplicate_right"):
            target = left if case == "duplicate_left" else right
            for name in ("k0", "k1"):
                target[name][1] = target[name][0]
        elif case == "masked_key":
            left.replace_column(
                "k1", reference.MaskedColumn(left["k1"], mask=np.arange(len(left)) == 0)
            )
        elif case == "qtable":
            left, right = fast.QTable(left), fast.QTable(right)
        elif case == "custom_table":
            left = CustomTable(left)
        elif case == "custom_column":
            left.replace_column("left_flux", CustomColumn(left["left_flux"]))
        elif case == "float_key":
            left.replace_column(
                "k1", reference.Column(np.arange(len(left), dtype=np.float64), name="k1")
            )
            right.replace_column(
                "k1", reference.Column(np.arange(len(right), dtype=np.float64), name="k1")
            )
        elif case == "string_key":
            left.replace_column(
                "k1", reference.Column([str(x) for x in range(len(left))], name="k1")
            )
            right.replace_column(
                "k1", reference.Column([str(x) for x in range(len(right))], name="k1")
            )
        elif case == "kind_mismatch":
            right.replace_column(
                "k0", reference.Column(np.asarray(right["k0"], dtype=np.uint16), name="k0")
            )
        elif case == "width_mismatch":
            right.replace_column(
                "k0", reference.Column(np.asarray(right["k0"], dtype=np.int32), name="k0")
            )
        elif case == "nine_keys":
            for index in range(2, 9):
                for table in (left, right):
                    table["k" + str(index)] = np.arange(len(table), dtype=np.int16)
        return left, right

    options = {"keys": ["k0", "k1"], "metadata_conflicts": "silent"}
    if case == "nine_keys":
        options["keys"] = ["k" + str(i) for i in range(9)]
    elif case == "missing_key":
        options["keys"] = ["missing", "k1"]
    elif case == "invalid_mode":
        options["join_type"] = "not-a-mode"
    elif case == "join_funcs":
        options["join_funcs"] = {}
    elif case == "separate_keys":
        options = {
            "keys_left": ["k0", "k1"],
            "keys_right": ["k0", "k1"],
            "metadata_conflicts": "silent",
        }
    elif case == "numpy_keep_order":
        options["keep_order"] = np.bool_(True)
    elif case == "invalid_metadata_policy":
        options["metadata_conflicts"] = "invalid"
    linear_duplicates = case in {"duplicate_left", "duplicate_right"}
    check_differential(
        factory,
        options,
        "rust" if linear_duplicates and fast._ranked_duplicates_supported() else "astropy",
        allow_linear_duplicates=linear_duplicates,
    )


def test_disabled_backend_is_a_true_reference_control_on_eligible_multi_key_data():
    def factory():
        return fixture_pair(("?", "u8"))

    with use_backend("astropy"):
        check_differential(factory, {"keys": ["k0", "k1"], "join_type": "outer"}, "astropy")


def test_complete_tuple_uniqueness_not_individual_column_uniqueness_controls_join():
    def factory():
        left, right = fixture_pair(("?", "u8"))
        assert len(set(left["k0"].tolist())) == 2
        assert len(set(zip(left["k0"].tolist(), left["k1"].tolist(), strict=True))) == len(left)
        return left, right

    check_differential(factory, {"keys": ["k0", "k1"], "join_type": "inner"}, "rust")


@pytest.mark.parametrize("count,expected_backend", [(257, "astropy"), (256, "rust")])
def test_uint8_complete_domain_capacity_rejects_before_native_grouping(
    monkeypatch, count, expected_backend
):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    # Preserve the original uniqueness-only preflight on an oracle/runtime where
    # ranked duplicate matching is not admitted. It remains a supported fallback.
    monkeypatch.setattr(fast, "_ranked_duplicates_supported", lambda: False)
    original = _native.table_group_indices_multi
    calls = []

    def grouped(*args, **kwargs):
        calls.append(True)
        if expected_backend == "astropy":
            raise AssertionError("impossible unique-key domain reached native grouping")
        return original(*args, **kwargs)

    monkeypatch.setattr(_native, "table_group_indices_multi", grouped)

    def factory():
        keys = np.asarray(list(range(256)) + ([0] if count == 257 else []), dtype=np.uint8)
        return fast.Table({"key": keys, "left_value": np.arange(count)}), fast.Table(
            {"key": np.array([0], dtype=np.uint8), "right_value": [10]}
        )

    result, error, _, _ = check_differential(
        factory, {"keys": "key", "join_type": "inner"}, expected_backend
    )
    assert error is None and len(result) == (2 if count == 257 else 1)
    assert bool(calls) == (expected_backend == "rust")


def test_uint8_capacity_boundary_allows_linear_duplicates_with_ranked_matcher(monkeypatch):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    expected_backend = "rust" if fast._ranked_duplicates_supported() else "astropy"

    def factory():
        keys = np.asarray([*range(256), 0], dtype=np.uint8)
        return fast.Table({"key": keys, "left_value": np.arange(257)}), fast.Table(
            {"key": np.array([0], dtype=np.uint8), "right_value": [10]}
        )

    result, error, _, _ = check_differential(
        factory,
        {"keys": "key", "join_type": "inner"},
        expected_backend,
        allow_linear_duplicates=True,
    )
    assert error is None and len(result) == 2


@pytest.mark.parametrize("keys", [("k0", "k1"), ("k1", "k0")])
def test_key_priority_and_masked_multidimensional_float32_payload_bits(keys):
    def factory():
        left, right = fixture_pair(("?", "u8"), seed=419)
        for side, table in (("left", left), ("right", right)):
            bits = np.resize(
                np.array([0x80000000, 0, 0x7FC01234, 0x3F800001], dtype=np.uint32), len(table) * 2
            )
            payload = bits.view(np.float32).reshape(len(table), 2)
            mask = np.indices(payload.shape).sum(axis=0) % 17 == 0
            table.add_column(
                reference.MaskedColumn(
                    payload, name=side + "_f32", mask=mask, fill_value=np.float32(-77)
                )
            )
        return left, right

    check_differential(factory, {"keys": keys, "join_type": "outer"}, "rust")


def test_noncanonical_boolean_storage_keeps_exact_reference_key_bytes():
    def factory():
        left, right = fixture_pair(("?", "u8"), seed=911)
        for table in (left, right):
            raw = np.ndarray.view(table["k0"], np.uint8)
            true = np.flatnonzero(raw)
            raw[true] = np.resize(np.array([2, 127, 255], dtype=np.uint8), len(true))
        return left, right

    check_differential(factory, {"keys": ["k0", "k1"], "join_type": "outer"}, "rust")


@pytest.mark.parametrize("keys", [[], ["k0", "k0"]])
def test_tiny_invalid_key_lists_delegate_with_a_finite_cartesian_bound(monkeypatch, keys):
    # Unlike the initial unsafe fixture, even the all-pairs result is <=256.
    # Lower only the size threshold so key-list eligibility is actually tested.
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)

    def factory():
        return fixture_pair(("i2", "u8"), size=16, seed=59)

    result, error, _, _ = check_differential(factory, {"keys": keys}, "astropy")
    if error is None:
        assert len(result) <= 16 * 16


@pytest.mark.parametrize("count", [4, 5, 6, 7])
def test_native_intermediate_key_counts_at_tiny_controlled_threshold(monkeypatch, count):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    schema = ("?", "i1", "u1", "i2", "u2", "i4", "u8")[:count]

    def factory():
        return fixture_pair(schema, size=16, seed=61 + count)

    check_differential(
        factory, {"keys": ["k" + str(i) for i in range(count)], "join_type": "outer"}, "rust"
    )
