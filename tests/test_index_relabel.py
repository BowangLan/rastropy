"""Prepared real indexed-table state/reads/writes parity; Root owns execution."""

import cProfile
import sys
from contextvars import copy_context

import astropy.table.index as index_module
import numpy as np
import pytest
from astropy.table import Column, Table
from astropy.table.sorted_array import SortedArray
from astropy.time import Time

import rastropy._index_scope as p
from rastropy import use_backend

NATIVE = pytest.mark.skipif(not p._runtime(), reason="new native index helper required")


def typename(value):
    return type(value).__module__ + "." + type(value).__qualname__


def array_sig(value):
    array = np.asarray(value)
    return (
        typename(value),
        array.dtype.str,
        array.shape,
        array.strides,
        tuple(
            bool(array.flags[k])
            for k in ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
        ),
        None if array.base is None else typename(array.base),
        array.tobytes(),
    )


def column_sig(column):
    if isinstance(column, Time):
        return (
            typename(column),
            column.format,
            column.scale,
            column.precision,
            array_sig(column.jd1),
            array_sig(column.jd2),
            array_sig(column.mask),
        )
    return array_sig(column)


def table_sig(table):
    return (
        typename(table),
        tuple(table.colnames),
        table.meta,
        tuple(column_sig(table[key]) for key in table.colnames),
    )


def index_sig(table):
    rows = []
    for sliced in table.indices:
        engine = sliced.data
        rows.append(
            (
                typename(sliced),
                typename(sliced.index),
                typename(engine),
                sliced.original,
                sliced.start,
                sliced._stop,
                sliced.step,
                sliced._frozen,
                engine.unique,
                engine.num_cols,
                tuple(
                    tuple(col is table[name] for name in table.colnames) for col in sliced.columns
                ),
                array_sig(engine.row_index),
                table_sig(engine.data),
            )
        )
    return rows


def fixture(n=512, duplicate=False, multi=False):
    x = np.arange(n, dtype=np.int64)
    table = Table({"key": (x * 37) % n, "secondary": x % 11, "value": x.astype(">f8")})
    if duplicate:
        table["key"] %= 17
    table.meta = {"fixture": "indexed_gather", "nested": [1, "source"]}
    table.add_index(
        ["key", "secondary"] if multi else "key", engine=SortedArray, unique=not duplicate
    )
    return table


def query_sig(table, key):
    rows = table.loc_indices[key]
    selected = table.loc[key]
    return (array_sig(rows), table_sig(selected))


def test_actual_native_and_source_admission_are_required_not_all_skips():
    assert p._SOURCE_OK
    assert p._runtime() is (sys.version_info[:2] == (3, 12))
    fn = vars(p._NATIVE)["index_dense_relabel"]
    assert fn is p._EXPECTED_FUNCTION and fn.__self__ is p._NATIVE


@NATIVE
def test_public_indexed_slicing_context_reaches_original_table_classes():
    from rastropy import accelerate_indexed_slicing

    reference, candidate = fixture(), fixture()
    gather = np.arange(511, 31, -1, dtype=np.intp)
    expected = reference[gather]
    with accelerate_indexed_slicing() as scope:
        actual = candidate[gather]
    assert scope.counts["accepted"] == 1 and scope.restored
    assert table_sig(actual) == table_sig(expected) and index_sig(actual) == index_sig(expected)


@NATIVE
@pytest.mark.parametrize("duplicate", [False, True])
@pytest.mark.parametrize("multi", [False, True])
@pytest.mark.parametrize("pattern", ["reverse", "permute", "readonly", "boolean", "Column"])
def test_complete_table_gather_preserves_real_indices_and_input_state(duplicate, multi, pattern):
    reference, candidate = (
        fixture(duplicate=duplicate, multi=multi),
        fixture(duplicate=duplicate, multi=multi),
    )
    gather = np.arange(511, 31, -1, dtype=np.intp)
    if pattern == "permute":
        gather = np.roll(gather, 57)
    elif pattern == "readonly":
        gather.flags.writeable = False
    elif pattern == "boolean":
        gather = np.arange(512) % 5 != 0
    elif pattern == "Column":
        gather = Column(gather, name="ordinary_rows")
        vars(gather).pop("_meta", None)
    before = (table_sig(candidate), index_sig(candidate), gather.tobytes())
    expected = reference[gather]
    with p.accelerate_index_relabeling() as scope:
        actual = candidate[gather]
    assert table_sig(actual) == table_sig(expected) and index_sig(actual) == index_sig(expected)
    assert (table_sig(candidate), index_sig(candidate), gather.tobytes()) == before
    assert scope.counts["accepted"] > 0 and scope.restored
    assert index_module.SlicedIndex.replace_rows is p._EXPECTED_ORIGINAL
    # Engine objects and primary-key metadata survive the original slicing.
    assert actual.primary_key == expected.primary_key and len(actual.indices) == len(
        expected.indices
    )
    if multi:
        key = (actual["key"][0], actual["secondary"][0])
        assert array_sig(actual.indices[0].find(key)) == array_sig(expected.indices[0].find(key))
    else:
        for key in (actual["key"][0], actual["key"][len(actual) // 2]):
            assert query_sig(actual, key) == query_sig(expected, key)
        assert table_sig(actual.iloc[:13]) == table_sig(expected.iloc[:13])
        assert table_sig(actual.loc[:]) == table_sig(expected.loc[:])


@NATIVE
def test_subsequent_indexed_reads_writes_and_unique_failure_remain_original():
    reference, candidate = fixture(), fixture()
    gather = np.arange(511, 40, -1, dtype=np.intp)
    expected = reference[gather]
    with p.accelerate_index_relabeling() as scope:
        actual = candidate[gather]
    assert scope.counts["accepted"] > 0
    errors = []
    for table in (expected, actual):
        try:
            table["key"][0] = 1000000
        except Exception as error:
            errors.append((type(error), str(error)))
        else:
            errors.append(None)
    # The pinned reference gather's retained column links make this indexed
    # write fail. Preserve the failure and state rather than assuming success.
    assert errors[0] == errors[1] and errors[0] is not None
    assert table_sig(actual) == table_sig(expected) and index_sig(actual) == index_sig(expected)
    # Freeze/reload also retains the pinned reference's stale column links.
    for table in (expected, actual):
        with table.index_mode("freeze"):
            table["key"][0] = 1000000
            table["value"][0] = 99.0
    assert table_sig(actual) == table_sig(expected) and index_sig(actual) == index_sig(expected)
    missing = []
    for table in (expected, actual):
        try:
            table.loc_indices[1000000]
        except Exception as error:
            missing.append((type(error), str(error)))
        else:
            missing.append(None)
    assert missing[0] == missing[1] and missing[0] is not None
    removal = []
    for table in (expected, actual):
        try:
            table.remove_indices("key")
        except Exception as error:
            removal.append((type(error), str(error)))
        else:
            removal.append(None)
    assert removal[0] == removal[1] and removal[0] is not None
    assert table_sig(actual) == table_sig(expected) and index_sig(actual) == index_sig(expected)
    # The original source tables' indices remain mutable after the gather.
    # Exercise successful writes and a uniqueness failure on that live state.
    for table in (reference, candidate):
        table["key"][0] = 1000000
        table.loc[1000000]["value"] = 99.0
    assert table_sig(candidate) == table_sig(reference)
    assert index_sig(candidate) == index_sig(reference)
    assert query_sig(candidate, 1000000) == query_sig(reference, 1000000)
    expected_error, actual_error = None, None
    try:
        reference["key"][1] = reference["key"][2]
    except Exception as error:
        expected_error = (type(error), str(error))
    try:
        candidate["key"][1] = candidate["key"][2]
    except Exception as error:
        actual_error = (type(error), str(error))
    assert actual_error == expected_error and actual_error is not None
    assert table_sig(candidate) == table_sig(reference) and index_sig(candidate) == index_sig(
        reference
    )


@NATIVE
def test_original_Time_index_preserves_both_JD_parts_and_precision():
    tables = []
    for _ in range(2):
        time = Time(
            np.full(512, 2451545.0), np.arange(512) * 2**-40, format="jd", scale="tdb", precision=9
        )
        table = Table({"time": time, "value": np.arange(512)})
        table.add_index("time", engine=SortedArray)
        tables.append(table)
    gather = np.arange(511, 31, -1, dtype=np.intp)
    expected = tables[0][gather]
    with p.accelerate_index_relabeling() as scope:
        actual = tables[1][gather]
    assert scope.counts["accepted"] > 0
    assert table_sig(actual) == table_sig(expected) and index_sig(actual) == index_sig(expected)
    for position in (0, 100, len(actual) - 1):
        key = actual["time"][position]
        assert array_sig(actual.loc_indices[key]) == array_sig(expected.loc_indices[key])
    assert np.array_equal(actual["time"].jd1, expected["time"].jd1)
    assert actual["time"].jd2.tobytes() == expected["time"].jd2.tobytes()


@NATIVE
@pytest.mark.parametrize("case", ["duplicate", "negative", "empty", "list", "small", "strided"])
def test_unadmitted_gather_runs_whole_original_and_preserves_result_or_failure(case):
    reference, candidate = fixture(), fixture()
    gather = np.arange(511, 31, -1, dtype=np.intp)
    if case == "duplicate":
        gather[1] = gather[0]
    elif case == "negative":
        gather[1] = -1
    elif case == "empty":
        gather = gather[:0]
    elif case == "list":
        gather = gather.tolist()
    elif case == "small":
        gather = gather[:100]
    elif case == "strided":
        gather = np.repeat(gather, 2)[::2]

    def call(table):
        try:
            output = table[gather]
            return table_sig(output), index_sig(output), None
        except Exception as error:
            return None, None, (type(error), str(error))

    expected = call(reference)
    with p.accelerate_index_relabeling() as scope:
        actual = call(candidate)
    assert actual == expected and scope.counts["accepted"] == 0


@NATIVE
def test_engine_method_drift_custom_callback_keeps_original_call_sequence(monkeypatch):
    reference, candidate = fixture(), fixture()
    gather = np.arange(511, 31, -1, dtype=np.intp)
    original = SortedArray.replace_rows
    calls = []

    def callback(self, mapping):
        calls.append(tuple(mapping.items()))
        return original(self, mapping)

    with p.accelerate_index_relabeling() as scope:
        monkeypatch.setattr(SortedArray, "replace_rows", callback)
        expected = reference[gather]
        expected_calls = list(calls)
        calls.clear()
        actual = candidate[gather]
    assert calls == expected_calls and calls
    assert table_sig(actual) == table_sig(expected) and index_sig(actual) == index_sig(expected)
    assert scope.counts["accepted"] == 0


@NATIVE
def test_per_instance_coordinate_callback_retains_original_reach():
    reference, candidate = fixture(), fixture()
    gather = np.arange(511, 31, -1, dtype=np.intp)
    calls = []

    def callback(row):
        calls.append(int(row))
        return row

    for data in (reference, candidate):
        data.indices[0].orig_coords = callback
    expected = reference[gather]
    expected_calls = list(calls)
    calls.clear()
    with p.accelerate_index_relabeling() as scope:
        actual = candidate[gather]
    assert calls == expected_calls and calls
    assert table_sig(actual) == table_sig(expected) and index_sig(actual) == index_sig(expected)
    assert scope.counts["accepted"] == scope.counts["native_attempts"] == 0


@NATIVE
def test_lifecycle_context_backend_profiling_and_drift():
    original = index_module.SlicedIndex.replace_rows
    with p.accelerate_index_relabeling() as scope:
        with pytest.raises(p.ScopeError):
            p.accelerate_index_relabeling().__enter__()
        with pytest.raises(p.ScopeError):
            copy_context().run(scope.__exit__, None, None, None)
    assert scope.restored and index_module.SlicedIndex.replace_rows is original
    with pytest.raises(p.ScopeError):
        scope.__enter__()
    with use_backend("astropy"), p.accelerate_index_relabeling() as passive:
        assert not passive.installed
    profile = cProfile.Profile()
    profile.enable()
    try:
        with p.accelerate_index_relabeling() as passive:
            assert not passive.installed
    finally:
        profile.disable()
    with pytest.raises(p.ScopeError):
        with p.accelerate_index_relabeling():
            index_module.SlicedIndex.replace_rows = lambda *args: None
    assert index_module.SlicedIndex.replace_rows is original


@NATIVE
def test_plain_Column_gather_keeps_lazy_metadata_and_original_scalar_getter():
    reference, candidate = fixture(), fixture()
    gather = Column(np.arange(511, 31, -1, dtype=np.intp), name="rows")
    vars(gather).pop("_meta", None)
    before = dict(vars(gather))
    expected = reference[gather]
    expected_raw = dict(vars(gather))
    assert expected_raw.keys() == before.keys()
    with p.accelerate_index_relabeling() as scope:
        actual = candidate[gather]
    assert scope.counts["column_gathers"] > 0
    assert vars(gather).keys() == before.keys()
    assert all(vars(gather)[name] is value for name, value in before.items())
    assert table_sig(actual) == table_sig(expected) and index_sig(actual) == index_sig(expected)


@NATIVE
def test_nonoriginal_sliced_owner_and_frozen_owner_keep_literal_behavior():
    reference, candidate = fixture()[::2], fixture()[::2]
    gather = np.arange(255, 11, -1, dtype=np.intp)
    expected = reference[gather]
    with p.accelerate_index_relabeling() as scope:
        actual = candidate[gather]
    assert table_sig(actual) == table_sig(expected) and index_sig(actual) == index_sig(expected)
    assert not scope.counts["accepted"]
    owner = fixture().indices[0]
    owner._frozen = True
    rows_before = array_sig(owner.data.row_index)
    with p.accelerate_index_relabeling() as scope:
        assert owner.replace_rows(np.arange(512, dtype=np.intp)) is None
    assert array_sig(owner.data.row_index) == rows_before and not scope.counts["accepted"]
