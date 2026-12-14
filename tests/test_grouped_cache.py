"""Fresh aggregate cache and deepcopy side effects against the actual Astropy method."""

import warnings

import astropy.table as reference
import astropy.units as u
import numpy as np
import pytest
from astropy.table.groups import ColumnGroups
from astropy.table.groups import TableGroups as ReferenceGroups

from rastropy import capture_dispatch
from rastropy.table import QTable, Table
from rastropy.table.grouped import NativeTableGroups


def expected_ordinary_backend(dtype):
    # These finite 4096-row fixtures admit f64. F32 retains the existing
    # NumPy2.5.5/default-buffer guard; other versions use original Astropy.
    f32_admitted = np.__version__ == "2.5.5" and np.getbufsize() == 8192
    return "rust" if dtype == "f8" or f32_admitted else "astropy"


def grouped(cls=Table, dtype="f8"):
    row = np.arange(4096, dtype=np.int64)
    table = cls(
        {"id": row % 128, "flux": ((row % 31 - 15) * 0.5 + (row % 7) * 0.125).astype(dtype)},
        meta={"catalog": {"name": "cache witness", "releases": [1, 2]}},
    )
    table["flux"].meta = {"calibration": ["A", {"release": 1}]}
    # Always prepare through the original sorter, independently of the candidate.
    result = reference.Table.group_by(table, "id")
    result.groups  # The documented local subclass promotion is explicit.
    return result


def state(table):
    columns = []
    for name, col in vars(table)["columns"].items():
        cache = vars(col).get("_groups")
        info = vars(col).get("info")
        attrs = getattr(info, "_attrs", None) if info is not None else None
        mixin_cache = attrs.get("groups") if type(attrs) is dict else None
        columns.append(
            (
                name,
                type(col),
                tuple(sorted(vars(col))),
                None if attrs is None else tuple(sorted(attrs)),
                None
                if mixin_cache is None
                else (
                    type(mixin_cache),
                    mixin_cache.parent_column is col,
                    mixin_cache.parent_table is table,
                ),
                np.asarray(col).dtype.str,
                np.asarray(col).shape,
                np.asarray(col).strides,
                np.asarray(col).tobytes(),
                None
                if cache is None
                else (type(cache), cache.parent_column is col, cache.parent_table is table),
            )
        )
    return tuple(sorted(vars(table))), vars(table).get("_first_colname", "ABSENT"), columns


def capture(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result, error = call(), None
        except Exception as exc:
            result, error = None, (type(exc), str(exc))
    return result, error, [(item.category, str(item.message)) for item in caught]


def assert_output(actual, expected, cls):
    assert type(actual) is type(expected) is cls
    assert actual.colnames == expected.colnames
    for name in actual.colnames:
        a, e = actual[name], expected[name]
        assert type(a) is type(e)
        assert a.dtype == e.dtype and a.shape == e.shape and a.strides == e.strides
        assert np.asarray(a).tobytes() == np.asarray(e).tobytes()
        for attr in ("unit", "format", "description"):
            assert getattr(a.info, attr) == getattr(e.info, attr)


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("func", [np.median, np.std])
def test_fresh_native_aggregate_keeps_original_cache_state(cls, dtype, func):
    expected_input, actual_input = grouped(cls, dtype), grouped(cls, dtype)
    assert "_first_colname" not in vars(actual_input)
    assert "_groups" not in vars(actual_input["flux"])
    expected = ReferenceGroups.aggregate(expected_input.groups, func)
    with capture_dispatch() as dispatch:
        actual = actual_input.groups.aggregate(func)
    assert state(actual_input) == state(expected_input)
    assert "_first_colname" not in vars(actual_input)
    assert type(actual_input["flux"].groups) is ColumnGroups
    assert type(actual_input.groups) is NativeTableGroups
    assert_output(actual, expected, cls)
    assert actual.meta == expected.meta and actual["flux"].meta == expected["flux"].meta
    backends = {backend for op, backend, reason in dispatch if op == "table.groups.aggregate"}
    assert backends == {expected_ordinary_backend(dtype)}


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("scope", ["table", "column"])
@pytest.mark.parametrize("fail", [False, True])
def test_custom_metadata_copy_stage_warning_omission_and_failures(cls, dtype, scope, fail):
    def observe(candidate):
        table = grouped(cls, dtype)
        events = []

        class Probe:
            def __deepcopy__(self, memo):
                events.append(state(table))
                if fail:
                    raise RuntimeError("explicit aggregate metadata copy failure")
                return "copied"

        if scope == "table":
            table.meta["probe"] = Probe()
        else:
            table["flux"].meta["probe"] = Probe()

        def call():
            return (
                table.groups.aggregate(np.median)
                if candidate
                else ReferenceGroups.aggregate(table.groups, np.median)
            )

        with capture_dispatch() as dispatch:
            out, error, warns = capture(call)
        if candidate:
            assert {
                backend for op, backend, reason in dispatch if op == "table.groups.aggregate"
            } == {"astropy"}
        return out, error, warns, events, state(table)

    actual, ae, aw, events, after = observe(True)
    expected, ee, ew, expected_events, expected_after = observe(False)
    assert (ae, aw, events, after) == (ee, ew, expected_events, expected_after)
    assert events
    if expected is not None:
        assert_output(actual, expected, cls)
        assert actual.meta == expected.meta


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("kind", ["cycle", "numpy_scalar", "deep", "large"])
def test_unsupported_metadata_tree_uses_reference_without_new_caches(cls, kind):
    def fixture():
        table = grouped(cls)
        if kind == "cycle":
            value = []
            value.append(value)
        elif kind == "numpy_scalar":
            value = np.int64(7)
        elif kind == "large":
            value = list(range(4097))
        else:
            value = "leaf"
            for _ in range(18):
                value = [value]
        table.meta["unusual"] = value
        return table

    expected_input, actual_input = fixture(), fixture()
    expected, ee, ew = capture(lambda: ReferenceGroups.aggregate(expected_input.groups, np.median))
    with capture_dispatch() as dispatch:
        actual, ae, aw = capture(lambda: actual_input.groups.aggregate(np.median))
    assert (ae, aw) == (ee, ew)
    assert state(actual_input) == state(expected_input)
    assert {backend for op, backend, reason in dispatch if op == "table.groups.aggregate"} == {
        "astropy"
    }
    if expected is not None:
        assert_output(actual, expected, cls)
        if kind == "cycle":
            assert actual.meta["unusual"][0] is actual.meta["unusual"]
            assert expected.meta["unusual"][0] is expected.meta["unusual"]


@pytest.mark.parametrize(
    "cls, original_cls", [(Table, reference.Table), (QTable, reference.QTable)]
)
def test_original_container_class_gap_stays_explicit(cls, original_cls):
    actual_input, expected_input = grouped(cls), grouped(original_cls)
    with capture_dispatch():
        actual = actual_input.groups.aggregate(np.median)
    expected = ReferenceGroups.aggregate(expected_input.groups, np.median)
    assert type(actual) is cls and type(expected) is original_cls
    assert cls is not original_cls
    assert type(actual_input.groups) is NativeTableGroups
    assert type(expected_input.groups) is ReferenceGroups
    for name in expected.colnames:
        assert type(actual[name]) is type(expected[name])
        assert np.asarray(actual[name]).tobytes() == np.asarray(expected[name]).tobytes()


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("quantity_key", [False, True])
@pytest.mark.parametrize("fail", [False, True])
def test_mixed_quantity_metadata_stage_and_first_key_keep_native_plain_column(
    dtype, quantity_key, fail
):
    def observe(candidate):
        row = np.arange(4096, dtype=np.int64)
        values = ((row % 31 - 15) * 0.5 + (row % 7) * 0.125).astype(dtype)
        if quantity_key:
            table = QTable({"id": (row % 128) * u.s, "flux": values})
            quantity_name = "id"
        else:
            # The first column is a non-key Quantity, independently exercising
            # uncached row counting and original per-column Quantity reduction.
            table = QTable({"quantity": (row % 23 + 1) * u.m, "id": row % 128, "flux": values})
            quantity_name = "quantity"
        table.meta = {"catalog": ["mixed quantity cache witness"]}
        table["flux"].meta = {"calibration": ["plain native payload"]}
        table = reference.Table.group_by(table, "id")
        table.groups
        events = []

        class Probe:
            def __deepcopy__(self, memo):
                events.append(state(table))
                if fail:
                    raise RuntimeError("explicit Quantity metadata copy failure")
                return "copied Quantity metadata"

        table[quantity_name].info.meta = {"probe": Probe()}

        def call():
            return (
                table.groups.aggregate(np.median)
                if candidate
                else ReferenceGroups.aggregate(table.groups, np.median)
            )

        with capture_dispatch() as routes:
            out, error, warns = capture(call)
        return out, error, warns, events, state(table), routes

    actual, ae, aw, events, after, routes = observe(True)
    expected, ee, ew, expected_events, expected_after, _ = observe(False)
    assert (ae, aw, events, after) == (ee, ew, expected_events, expected_after)
    if expected is not None:
        assert_output(actual, expected, QTable)
        assert actual.meta == expected.meta
    backends = {backend for op, backend, reason in routes if op == "table.groups.aggregate"}
    # Success must exercise native ordinary columns alongside original Quantity
    # work; unsupported per-key deepcopy failures can precede that reduction.
    if not fail or not quantity_key:
        if expected_ordinary_backend(dtype) == "rust":
            assert "rust" in backends
        else:
            assert backends == {"astropy"}
    if not quantity_key:
        assert "astropy" in backends
