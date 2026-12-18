"""Prepared real indexed-table state/reads/writes parity; Root owns execution."""

import cProfile
import sys
import warnings
from contextlib import nullcontext
from contextvars import copy_context

import astropy.table.index as index_module
import numpy as np
import pytest
from astropy.table import Column, QTable, Table
from astropy.table.sorted_array import SortedArray
from astropy.time import Time

import rastropy._index_scope as p
from rastropy import (
    accelerate_index_lookup,
    accelerate_indexed_slicing,
    capture_dispatch,
    use_backend,
)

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


def _table_state(table):
    return (
        table_sig(table),
        table.primary_key,
        index_sig(table),
        tuple(
            (k, vars(c).get("_meta"), c.description, c.format, c.parent_table is table)
            for k, c in table.columns.items()
        ),
    )


@NATIVE
@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("indices", ["none", "single", "multi", "two"])
@pytest.mark.parametrize("kind", ["python", "numpy", "mixed"])
@pytest.mark.parametrize("count", [127, 128, 307, 308, 512])
def test_list_gather_thresholds_and_index_links(cls, indices, kind, count):
    def source():
        x = np.arange(512)
        target = cls(
            dict(
                k=(x * 37) % 512,
                band=(x % 7).astype("S1"),
                flux=x.astype(">f8"),
                pair=np.column_stack((x, -x)).astype(">i4"),
                flag=x % 3 == 0,
            ),
            meta={"run": [1]},
        )
        target["flux"].meta = {"filters": ["g", "r"]}
        target["flux"].description = "PSF flux"
        if indices != "none":
            target.add_index(["k", "band"] if indices == "multi" else "k")
        if indices == "two":
            target.add_index("band")
        return target

    order = np.random.default_rng(336).permutation(512)[:count].astype(np.intp)
    request = list(order)
    if kind == "python":
        request = order.tolist()
    elif kind == "mixed":
        request[::2] = order[::2].tolist()
    ids = list(map(id, request))
    left, right = source(), source()
    reference = left[request]
    before = (Table._new_from_slice, index_module.SlicedIndex.replace_rows)
    with accelerate_indexed_slicing() as scope, capture_dispatch() as calls:
        output = right[request]
    assert before == (Table._new_from_slice, index_module.SlicedIndex.replace_rows)
    assert (
        calls["table.gather", "rust", "positions"]
        == scope.counts["list_gathers"]
        == int(count >= 128)
    )
    assert (
        scope.counts["accepted"]
        == int(count > 0.6 * len(right)) * {"none": 0, "single": 1, "multi": 2, "two": 2}[indices]
    )
    assert ids == list(map(id, request))
    assert _table_state(left) == _table_state(right)
    assert _table_state(output) == _table_state(reference)
    for table, selected in ((left, reference), (right, output)):
        assert not np.shares_memory(selected["flux"], table["flux"])
        assert selected.meta["run"] is table.meta["run"]
        assert selected["flux"].meta["filters"] is not table["flux"].meta["filters"]
        selected["flux"][0] = -23
    assert _table_state(left) == _table_state(right)
    assert _table_state(output) == _table_state(reference)


@NATIVE
@pytest.mark.parametrize(
    "kind",
    [
        "repeat",
        "invalid",
        "negative",
        "bool",
        "extreme",
        "wide",
        "unit",
        "masked",
        "object",
        "view",
        "frozen",
        "metadata",
        "str",
    ],
)
def test_position_list_declines_and_duplicate_state(kind):

    def run(scope):
        t = fixture()
        request = list(np.arange(400, dtype=np.intp))
        if kind == "repeat":
            request[1:25] = [request[0]] * 24
        elif kind == "invalid":
            request[-1] = 512
        elif kind == "negative":
            request[0] = -1
        elif kind == "bool":
            request = [True] * 512
        elif kind == "extreme":
            request[-1] = 2**128
        elif kind == "wide":
            request[-1] = np.uint64(7)
        elif kind == "unit":
            t["value"].unit = "Jy"
        elif kind == "masked":
            t = Table(t, masked=True)
        elif kind == "object":
            t["value"] = np.arange(len(t), dtype=object)
        elif kind == "view":
            t = t[::-1]
        elif kind == "metadata":
            t["value"].meta["custom"] = np.arange(2)
        elif kind == "str":
            request[-1] = "name"
        with (
            scope() as owner,
            capture_dispatch() as calls,
            t.index_mode("freeze") if kind == "frozen" else nullcontext(),
        ):
            try:
                selected = t[request]
            except Exception as error:
                outcome = type(error), str(error)
            else:
                if kind == "object":
                    selected["value"] = selected["value"].astype(np.int64)
                    t["value"] = t["value"].astype(np.int64)
                if kind == "metadata":
                    del t["value"].meta["custom"]
                    del selected["value"].meta["custom"]
                outcome = _table_state(selected)
                if kind == "repeat":
                    assert len(selected) == 400 and len(selected.indices[0].data.row_index) == 376
                    assert selected.loc_indices[0] == 24
        if owner:
            assert calls["table.gather", "rust", "positions"] == int(kind == "repeat")
            assert owner.counts["accepted"] == 0
        return outcome, _table_state(t)

    assert run(nullcontext) == run(accelerate_indexed_slicing)


@NATIVE
@pytest.mark.parametrize("request_kind", ["direct", "loc", "loc_indices"])
def test_text_index_queries_and_writes_after_gather(request_kind):

    from rastropy import accelerate_index_lookup

    def run(fast):
        names = np.array([f"J{x:05}" for x in range(257)])
        t = Table(dict(name=np.repeat(names, 2), payload=np.arange(514)))
        t.add_index("name")
        order = np.random.default_rng(336).permutation(257)
        with (
            accelerate_indexed_slicing() if fast else nullcontext() as owner,
            accelerate_index_lookup() if fast else nullcontext(),
        ):
            if request_kind == "loc":
                out = t.loc[names[order]]
            elif request_kind == "loc_indices":
                out = t[t.loc_indices[names[order]]]
            else:
                out = t[list((order[:, None] * 2 + np.arange(2)).ravel())]
        if fast:
            assert owner.counts["accepted"] == 1
            assert owner.counts["list_gathers"] == int(request_kind != "loc")
            assert owner.counts["direct_gathers"] == int(request_kind == "loc")
        seen = [_table_state(out), query_sig(out, names[0])]
        for operation in (
            lambda: out["name"].__setitem__(0, "changed"),
            lambda: out.remove_rows([2, 7]),
            lambda: out.remove_indices("name"),
        ):
            with warnings.catch_warnings(record=True) as messages:
                warnings.simplefilter("always")
                try:
                    operation()
                except Exception as error:
                    seen.append((type(error), error.args, str(error)))
                seen.append([(w.category, str(w.message)) for w in messages])
            seen.append((_table_state(out), _table_state(t)))
        return seen

    assert run(False) == run(True)


def test_native_list_positions_never_coerces_foreign_or_invalid_values():
    pack = p._NATIVE.table_list_positions

    class Callback(int):
        def __index__(self):
            pytest.fail("unexpected index conversion")

    class Foreign:
        def __index__(self):
            pytest.fail("unexpected index conversion")

    class Request(list):
        def __iter__(self):
            pytest.fail("unexpected iteration")

    values = list(np.arange(256, dtype=np.intp))
    expected = np.arange(256, dtype=np.intp)
    for bad in (True, 0.0, "0", -1, 256, 2**200, Callback(0), Foreign(), np.int16(0), np.uint64(0)):
        assert pack([*values[:-1], bad], 256) is None
    for bad in (values[:127], Request(values), tuple(values), np.array(values)):
        assert pack(bad, 256) is None
    assert pack(values, 10_000_001) is None
    result = pack(values, 256)
    assert result.dtype is np.dtype(np.intp) and result.flags.c_contiguous
    np.testing.assert_array_equal(result, expected)
    result[0] = -1
    np.testing.assert_array_equal(values, expected)


@NATIVE
def test_gather_scope_restores_on_error_and_respects_context_and_new_owner(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from contextvars import Context

    table = fixture()
    key = list(np.arange(512))
    saved = Table._new_from_slice
    with pytest.raises(TypeError, match="lists"):
        accelerate_indexed_slicing(lists=1)
    with accelerate_indexed_slicing(lists=False) as control:
        assert Table._new_from_slice is saved
        table[key]
        assert not control.counts["list_gathers"]
    with pytest.raises(IndexError), accelerate_indexed_slicing() as scope:
        with use_backend("astropy"):
            table[key]
        with ThreadPoolExecutor(1) as pool:
            pool.submit(copy_context().run, table.__getitem__, key).result()
        Context().run(table.__getitem__, key)
        assert not scope.counts["list_gathers"]
        table[key]
        assert scope.counts["list_gathers"] == 1
        table[key + [512]]
    assert scope.restored and Table._new_from_slice is saved
    with monkeypatch.context() as mp:
        mp.setattr(Table, "_new_from_slice", saved)
        with accelerate_indexed_slicing() as scope:

            def foreign(self, item):
                assert item is key
                return "foreign"

            Table._new_from_slice = foreign
            assert table[key] == "foreign"
        assert Table._new_from_slice is foreign and not scope.restored and scope.issues
    assert Table._new_from_slice is saved


@NATIVE
@pytest.mark.parametrize(
    "kind", ["slice_indices", "get_slice", "native", "custom_table", "custom_column"]
)
def test_position_list_does_not_hide_custom_callbacks(kind, monkeypatch):
    values = list(range(256))
    seen = []

    class Child(Table):
        pass

    class ChildColumn(Column):
        def __getitem__(self, item):
            if item is values:
                seen.append(item)
            return super().__getitem__(item)

    t = fixture()
    if kind == "custom_table":
        t = Child(t)
    if kind == "custom_column":
        t["extra"] = ChildColumn(np.arange(len(t)))
    with accelerate_indexed_slicing() as scope:
        if kind == "slice_indices":
            orig = p._column.ColumnInfo.slice_indices

            def wrapped(info, column, item, n):
                seen.append(item)
                return orig(info, column, item, n)

            monkeypatch.setattr(p._column.ColumnInfo, "slice_indices", wrapped)
        if kind == "get_slice":
            orig = index_module.SlicedIndex.get_slice

            def get_slice(idx, col, item):
                seen.append(item)
                return orig(idx, col, item)

            monkeypatch.setattr(index_module.SlicedIndex, "get_slice", get_slice)
        if kind == "native":
            monkeypatch.setattr(
                p._NATIVE, "table_list_positions", lambda *args: pytest.fail("drift")
            )
        result = t[values]
    assert not scope.counts["list_gathers"] and len(result) == len(values)
    if kind in ("slice_indices", "get_slice", "custom_column"):
        assert seen and all(item is values for item in seen)


_RECORDS = ("table.gather.records", "rust", "packed")


def _catalog(n, *, padded=False, readonly=False, indexed=True):
    fields = [("flag", "u1"), ("id", ">i8"), ("flux", "<f8"), ("color", ">f4"), ("name", "S13")]
    dtype = np.dtype(fields, align=padded)
    a = np.empty(n, dtype=dtype)
    i = np.arange(n)
    a["id"] = i
    a["flag"] = i % 253
    a["flux"].view("u8")[:] = np.resize(
        np.array([0, 2**63, 2**63 - 1, 2**64 - 1, 0x7FF0000000000001], dtype="u8"), n
    )
    a["color"] = i / 3
    a["name"] = (i % 301).astype("S13")
    if readonly:
        a.flags.writeable = False
    table = Table(a, copy=False, meta={"exposures": [3, 5]})
    table["color"].meta = {"filters": ["u", "g"]}
    table["color"].description = "color"
    table["color"].format = "%.2f"
    if indexed:
        table.add_index("id")
    return table


def _full_state(t):
    return (
        _table_state(t),
        tuple(sorted(vars(t))),
        [
            (
                tuple(sorted(vars(c))),
                None
                if c.base is None
                else (type(c.base), c.base.dtype, c.base.shape, c.base.strides, c.base.flags.num),
                type(c.info),
                tuple(sorted(vars(c.info))) if hasattr(c.info, "__dict__") else (),
            )
            for c in t.itercols()
        ],
    )


@NATIVE
@pytest.mark.parametrize("mode", ["python", "numpy", "array"])
@pytest.mark.parametrize("count", [4095, 4096, 4915, 4916, 8192])
@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize("readonly", [False, True])
def test_record_gather_identity_and_index_boundaries(mode, count, indexed, readonly):
    positions = np.random.default_rng(347).permutation(8192)[:count].astype(np.intp)
    request = {
        "python": positions.tolist,
        "numpy": lambda: list(positions),
        "array": lambda: positions,
    }[mode]()
    left, right = (_catalog(8192, readonly=readonly, indexed=indexed) for _ in range(2))
    expected = left[request]
    with capture_dispatch() as calls, accelerate_indexed_slicing() as owner:
        actual = right[request]
    assert calls[_RECORDS] == owner.counts["record_gathers"] == int(count >= 4096)
    assert owner.counts["accepted"] == int(indexed and count > 0.6 * 8192)
    assert _full_state(actual) == _full_state(expected)
    assert _full_state(left) == _full_state(right)
    outcomes = []
    for original, result in ((left, expected), (right, actual)):
        assert result.meta["exposures"] is original.meta["exposures"]
        assert result["color"].meta["filters"] is not original["color"].meta["filters"]
        for c in result.itercols():
            assert c.parent_table is result and c.base.flags.owndata and c.flags.writeable
            assert not np.shares_memory(c, original[c.name])
        result["color"].meta["filters"].append("r")
        result["flux"][9] = 33.25
        # Astropy can reject updates to a copied, relabeled index. Compare the
        # exception and resulting state as well as the successful mutation.
        try:
            result["id"][0] = 10000
        except ValueError as exc:
            outcomes.append((type(exc), exc.args))
        else:
            outcomes.append(result.loc_indices[10000] if indexed else None)
    assert outcomes[0] == outcomes[1]
    if indexed and count <= 4915:
        assert outcomes[0] == 0
    assert _full_state(actual) == _full_state(expected)
    assert _full_state(left) == _full_state(right)
    np.testing.assert_array_equal(positions, request)


@NATIVE
@pytest.mark.parametrize(
    "case",
    [
        "reverse",
        "repeats",
        "negative",
        "invalid",
        "multi",
        "off",
        "metadata",
        "unit",
        "padded",
        "copy",
        "strided",
        "drift",
        "disabled",
    ],
)
def test_record_gather_declines_and_failures(case, monkeypatch):
    def run(enabled):
        t = _catalog(4800, padded=case == "padded")
        req = np.arange(4799, -1, -1)
        if case == "repeats":
            req[-1] = req[0]
        elif case == "negative":
            req[-1] = -1
        elif case == "invalid":
            req[-1] = 4800
        elif case == "multi":
            t.add_index(["flag", "name"])
        elif case == "metadata":
            t["flux"].meta["object"] = np.array(1)
        elif case == "unit":
            t["color"].unit = "mag"
        elif case == "copy":
            t = t.copy()
        elif case == "strided":
            req = np.repeat(req, 2)[::2]
        with (
            monkeypatch.context() as m,
            capture_dispatch() as calls,
            use_backend("astropy" if case == "disabled" else "auto"),
        ):
            if case == "drift":
                m.setattr(
                    p._NATIVE, "table_gather_records", lambda *a: pytest.fail("binding changed")
                )
            with (
                accelerate_indexed_slicing(records=case != "off") if enabled else nullcontext(),
                warnings.catch_warnings(record=True) as caught,
            ):
                warnings.simplefilter("always")
                try:
                    output = t[req]
                except Exception as exc:
                    result = (type(exc), exc.args)
                else:
                    result = _full_state(output)
            return (result, _full_state(t), [(w.category, str(w.message)) for w in caught]), calls

    reference, _ = run(False)
    actual, calls = run(True)
    assert actual == reference
    assert calls[_RECORDS] == int(case in ("reverse", "repeats"))


def test_record_gather_invalid_buffers_do_not_publish():
    kernel = p._NATIVE.table_gather_records
    indices = np.array([5, 3, 2, 1], dtype=np.intp)
    source = np.arange(64, dtype=np.uint8)
    a, b = np.full(16, 23, np.uint8), np.full(16, 25, np.uint8)
    locked = a.copy()
    locked.flags.writeable = False
    for cols in (
        [],
        [a, a],
        [a, source[:16]],
        [a, indices.view("u1")[:16]],
        [a, b[:-1]],
        [a, locked],
        [a, b[::2]],
    ):
        with pytest.raises(ValueError, match="record gather"):
            kernel(source, indices, cols)
        assert np.all(a == 23) and np.all(b == 25)
    for last in (-1, 8, np.iinfo(np.intp).max):
        indices[-1] = last
        with pytest.raises(ValueError, match="record gather"):
            kernel(source, indices, [a, b])
        assert np.all(a == 23) and np.all(b == 25)
    with pytest.raises(TypeError, match="records"):
        accelerate_indexed_slicing(records=1)


@NATIVE
@pytest.mark.parametrize("layout", ["fits", "detached", "reordered", "two_indices"])
def test_record_gather_fits_storage(tmp_path, layout):
    n = 4330
    path = tmp_path / "objects.fits"
    rows = np.arange(n)
    Table(dict(id=rows // 5, band=rows % 5, flux=rows / 3, name=rows.astype("S9"))).write(path)
    order = np.random.default_rng(347).permutation(n // 5)
    request = list((5 * order[:, None] + np.arange(5)).ravel())

    def select(enabled):
        t = Table.read(path)
        if layout == "detached":
            t.replace_column("flux", t["flux"].copy())
        if layout == "reordered":
            t.columns.move_to_end("id")
        t.add_index("id")
        if layout == "two_indices":
            t.add_index("name")
        with (
            capture_dispatch() as calls,
            accelerate_indexed_slicing() if enabled else nullcontext(),
        ):
            out = t[request]
        assert calls[_RECORDS] == int(enabled and layout in ("fits", "two_indices"))
        assert all(not np.shares_memory(out[k], t[k]) for k in t.colnames)
        dest = tmp_path / f"selected-{enabled}.fits"
        out.write(dest)
        return _full_state(t), _full_state(out), dest.read_bytes()

    assert select(False) == select(True)


@NATIVE
def test_packed_odd_scalar_types_and_repeated_positions():
    dtype = [
        ("flag", "?"),
        ("i", ">i2"),
        ("u", "u8"),
        ("flux", ">f2"),
        ("z", ">c16"),
        ("tag", "U7"),
        ("bytes", "S23"),
    ]
    raw = np.empty(4097, dtype=dtype)
    rng = np.random.default_rng(437)
    raw.view("u1")[:] = np.frombuffer(rng.bytes(raw.nbytes), dtype="u1")
    raw["tag"] = "α⭐"
    table = Table(raw, copy=False)
    req = rng.integers(0, len(raw), size=9001, dtype=np.intp)
    req.flags.writeable = False
    expected = table[req]
    with capture_dispatch() as calls, accelerate_indexed_slicing():
        result = table[req]
    assert calls[_RECORDS] == 1
    assert _full_state(result) == _full_state(expected)
    for name in table.colnames:
        assert result[name].tobytes() == expected[name].tobytes()


_DIRECT = ("table.index_lookup.rows", "rust", "array")


def _objects(bands=1, *, text=True):
    keys = np.arange(1024) if not text else np.array([f"J{i:08d}" for i in range(1024)])
    records = np.empty(len(keys) * bands, dtype=[("name", keys.dtype), ("flux", ">f4")])
    records["name"] = np.repeat(keys, bands)
    records["flux"] = np.arange(len(records), dtype="f4")
    table = Table(records, copy=False, meta={"input": ["dr7"]})
    table.add_index("name")
    return table, keys


@NATIVE
@pytest.mark.parametrize("size", [127, 128, 614, 615, 1024])
@pytest.mark.parametrize("bands", [1, 5])
@pytest.mark.parametrize("form", ["list", "array", "column", "integer"])
@pytest.mark.parametrize("order", ["lookup", "slicing"])
def test_direct_loc_reuses_native_positions(size, bands, form, order):
    def replay(mode):
        t, keys = _objects(bands, text=form != "integer")
        request = keys[np.random.default_rng(348).permutation(1024)[:size]]
        if form == "list":
            request = request.tolist()
        if form == "column":
            request = Column(request)
        proxy = t.loc.with_index("name") if order == "slicing" else t.loc
        search = accelerate_index_lookup(direct=mode == "direct")
        slicing = accelerate_indexed_slicing()
        contexts = (search, slicing) if order == "lookup" else (slicing, search)
        if mode == "astropy":
            contexts = nullcontext(), nullcontext()
        with capture_dispatch() as calls, contexts[0], contexts[1]:
            selected = proxy[request]
            public = t.loc_indices[request]
            private = proxy._get_row_idxs_as_list_or_int(request)
        take = mode == "direct" and size * bands >= 128
        assert calls[_DIRECT] == slicing.counts["direct_gathers"] == int(take)
        assert calls[_RECORDS] == int(mode != "astropy" and size * bands >= 4096)
        assert type(public) is type(private) is list
        assert all(type(p) is np.int64 for p in public + private)
        assert private == public
        assert all(not np.shares_memory(t[k], selected[k]) for k in t.colnames)
        before = _full_state(selected)
        selected["flux"][0] = -1.5
        selected.meta["input"].append("changed")
        assert selected.meta["input"] is t.meta["input"]
        return before, public, _full_state(t), _full_state(selected)

    assert replay("astropy") == replay("list") == replay("direct")


@NATIVE
@pytest.mark.parametrize(
    "case",
    [
        "empty",
        "scalar",
        "slice",
        "missing",
        "duplicates",
        "extension",
        "column",
        "frozen",
        "instance",
        "foreign",
        "disabled",
        "lists_off",
        "lookup_only",
        "stale",
        "repeat",
        "multi",
        "mutation",
    ],
)
def test_direct_loc_interactions_and_errors(case, monkeypatch):
    def replay(enabled):
        t, keys = _objects()
        req = keys[:300].copy()
        seen = []
        if case == "empty":
            req = []
        elif case == "scalar":
            req = keys[7]
        elif case == "slice":
            req = slice(keys[5], keys[190])
        elif case == "missing":
            req[47] = "Jmissing"
            req[88] = "Z"
        elif case == "duplicates":
            req[0] = req[-1]
        elif case == "extension":
            req = np.tile(req, 4)
        elif case == "column":
            t["flux"].unit = "Jy"
        elif case == "instance":
            original = t._new_from_slice

            def inspect(key):
                seen.append((type(key), type(key[0])))
                return original(key)

            t._new_from_slice = inspect
        elif case == "multi":
            t.add_index(["name", "flux"])
        proxy = t.loc
        if case == "stale":
            t.remove_indices("name")
        with (
            monkeypatch.context() as m,
            capture_dispatch() as calls,
            use_backend("astropy" if case == "disabled" else "auto"),
            accelerate_index_lookup() if enabled else nullcontext(),
            accelerate_indexed_slicing(lists=case != "lists_off")
            if enabled and case != "lookup_only"
            else nullcontext(),
            t.index_mode("freeze") if case == "frozen" else nullcontext(),
            warnings.catch_warnings(record=True) as caught,
        ):
            if case == "foreign":
                original_key = index_module.TableLoc._get_row_idxs_as_list_or_int

                def redirect(self, key):
                    seen.append("changed")
                    return original_key(self, key[::-1])

                m.setattr(index_module.TableLoc, "_get_row_idxs_as_list_or_int", redirect)
            warnings.simplefilter("always")
            try:
                out = proxy[req]
                if case == "repeat":
                    req[:] = req[::-1]
                    out = proxy[req]
                elif case == "mutation":
                    t["name"][7] = "Jchanged"
                    req[7] = "Jchanged"
                    out = proxy[req]
            except Exception as exc:
                value = type(exc), exc.args
            else:
                value = _full_state(out) if type(out) is Table else (type(out), tuple(out))
        if case == "instance":
            assert seen == [(list, np.int64)]
        if case == "missing":
            assert value[0] is KeyError and "Jmissing" in str(value[1])
        return (value, seen, _full_state(t), [(w.category, str(w.message)) for w in caught]), calls

    expected, _ = replay(False)
    actual, calls = replay(True)
    assert actual == expected
    assert calls[_DIRECT] == {
        "repeat": 2,
        "mutation": 2,
        "duplicates": 1,
        "stale": 1,
        "multi": 1,
    }.get(case, 0)


@NATIVE
def test_direct_loc_bindings_and_assignments(monkeypatch):
    cls = index_module.TableLoc
    original = cls.__getitem__
    with pytest.raises(TypeError, match="direct"):
        accelerate_index_lookup(direct=1)
    t, keys = _objects()
    with (
        capture_dispatch() as calls,
        accelerate_index_lookup(),
        accelerate_indexed_slicing(),
    ):
        saved = cls.__getitem__
        t.loc[keys[:150]] = [(keys[j], j + 2) for j in range(150)]
        assert calls[_DIRECT] == 0
        np.testing.assert_array_equal(t["flux"][:150], np.arange(150) + 2)
        assert copy_context().run(saved, t.loc, keys[:150]).colnames == t.colnames
        assert calls[_DIRECT] == 1
    assert cls.__getitem__ is original
    with capture_dispatch() as calls:
        assert len(saved(t.loc, keys[:150])) == 150
        assert not calls
    with monkeypatch.context() as patch:
        patch.setattr(cls, "__getitem__", original)
        with accelerate_index_lookup():

            def replacement(*args):
                return 42

            patch.setattr(cls, "__getitem__", replacement)
        assert cls.__getitem__ is replacement


@NATIVE
def test_direct_loc_preserves_custom_column_observations():
    def run(fast):
        seen = []

        class Probe(Column):
            def __getitem__(self, key):
                if isinstance(key, (list, np.ndarray)):
                    seen.append((type(key), type(key[0]), tuple(key)))
                return super().__getitem__(key)

        t, names = _objects()
        t["custom"] = Probe(np.arange(len(names)))
        assert type(t["custom"]) is Probe
        with (
            capture_dispatch() as calls,
            accelerate_indexed_slicing() if fast else nullcontext(),
            accelerate_index_lookup() if fast else nullcontext(),
        ):
            out = t.loc[names[::-2]]
        assert calls[_DIRECT] == 0
        assert len(seen) == 1 and seen[0][:2] == (list, np.int64)
        return _table_state(out), seen

    assert run(False) == run(True)


@NATIVE
def test_direct_loc_thread_and_context_boundaries():
    from concurrent.futures import ThreadPoolExecutor
    from contextvars import Context

    t, names = _objects()
    req = names[::-3]
    expected = _table_state(t.loc[req])

    def read():
        with capture_dispatch() as calls:
            state = _table_state(t.loc[req])
        return state, calls[_DIRECT]

    with ThreadPoolExecutor(max_workers=1) as pool:
        with accelerate_index_lookup(), accelerate_indexed_slicing() as owner:
            assert Context().run(read) == (expected, 0)
            assert pool.submit(copy_context().run, read).result() == (expected, 0)
            assert read() == (expected, 1)
            saved = copy_context()
        assert saved.run(read) == (expected, 0)
    assert owner.counts["direct_gathers"] == 1
