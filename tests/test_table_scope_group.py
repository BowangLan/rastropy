"""Staged independent original-class differentials; NOT RUN during Pair timing."""

import asyncio
import contextvars
import inspect
import pickle
import threading
import warnings

import numpy as np
import pytest
from astropy.table import Column, MaskedColumn, QTable, Table
from astropy.table.groups import TableGroups
from astropy.units import Quantity

import rastropy.table as rt
from rastropy import accelerate_tables as original_grouping
from rastropy import capture_dispatch, use_backend

ORIGINAL = Table.__dict__["group_by"]
GROUPS_PROPERTY = Table.__dict__["groups"]


def array_state(value):
    a = np.asarray(value)
    chain = []
    current = a
    while isinstance(current, np.ndarray):
        if current.dtype.hasobject:
            references = []
            seen = {}
            for value in np.asarray(current).flat:
                ident = id(value)
                ordinal = seen.setdefault(ident, len(seen))
                if value is None:
                    payload = None
                elif type(value) in (str, int, bool):
                    payload = value
                elif type(value) is float:
                    payload = np.float64(value).tobytes()
                elif isinstance(value, np.generic) and value.dtype.kind in "biufcSU":
                    payload = (value.dtype.str, value.tobytes())
                else:
                    raise TypeError("unadmitted object-array payload: " + str(type(value)))
                references.append((type(value), ordinal, payload))
            stored = ("object_reference_slots", references)
        else:
            stored = np.ndarray.tobytes(current, order="C")
        chain.append(
            (
                type(current),
                current.dtype.str,
                current.shape,
                current.strides,
                tuple(
                    bool(current.flags[k])
                    for k in ("OWNDATA", "WRITEABLE", "C_CONTIGUOUS", "F_CONTIGUOUS", "ALIGNED")
                ),
                stored,
            )
        )
        current = current.base
    return chain


def input_state(table):
    raw = vars(table)
    return {
        "fields": tuple(sorted(raw)),
        "first_colname": raw.get("_first_colname", "ABSENT"),
        "groups_type": type(raw["_groups"]) if "_groups" in raw else None,
        "columns": [
            (
                name,
                type(col),
                tuple(sorted(vars(col))),
                array_state(col),
                array_state(col.mask) if isinstance(col, MaskedColumn) else None,
            )
            for name, col in raw["columns"].items()
        ],
    }


def table_state(table, grouped=False):
    cols = []
    for name, col in vars(table)["columns"].items():
        cols.append(
            (
                name,
                type(col),
                array_state(col),
                str(getattr(col, "unit", None)),
                getattr(col, "description", None),
                getattr(col, "format", None),
                dict(getattr(col, "meta", {})),
                array_state(col.mask) if isinstance(col, MaskedColumn) else None,
                array_state(np.asarray(col.fill_value)) if isinstance(col, MaskedColumn) else None,
            )
        )
    result = {"actual_type": type(table), "meta": table.meta, "columns": cols}
    if grouped:
        groups = vars(table)["_groups"]
        keys = vars(groups)["_keys"]
        key_state = (
            (type(keys), array_state(keys)) if isinstance(keys, np.ndarray) else table_state(keys)
        )
        result["groups"] = (
            type(groups),
            groups.parent_table is table,
            array_state(vars(groups)["_indices"]),
            key_state,
        )
        arrays = [np.asarray(c) for c in table.columns.values()]
        arrays += (
            [np.asarray(keys)]
            if isinstance(keys, np.ndarray)
            else [np.asarray(c) for c in keys.columns.values()]
        )
        result["alias_graph"] = [[np.shares_memory(a, b) for b in arrays] for a in arrays]
    return result


def fixture(cls=Table, n=8192, kind="i8", layout="normal"):
    size = 2 * n if layout in ("strided", "reversed") else n
    row = np.arange(size, dtype=np.int64)
    ids = (row * 17 % 131) - 65
    table = cls(
        {"id": ids, "row": row, "flux": np.where(row % 17 == 0, -0.0, row * 0.125)},
        meta={"catalog": ["fixed synthetic"]},
    )
    if kind == "u8":
        table["id"] = ids.astype(np.uint64) * np.uint64(6364136223846793005) + np.uint64(1 << 63)
    elif kind == "mixed":
        table["id"] = ids.astype(np.uint64) * np.uint64(6364136223846793005) + np.uint64(1 << 63)
        table["band"] = (row % 5).astype(np.uint8)
        table["flag"] = row % 3 == 0
    elif kind == "eight":
        for i in range(1, 8):
            table[f"k{i}"] = ((row // (i + 1)) % 7).astype(("i2", "u4", "i1")[i % 3])
    elif kind == "compressed":
        table["id"] = np.repeat(np.arange((size + 63) // 64), 64)[:size].astype(np.int64) - 15
    if cls is QTable:
        table["flux"] = Quantity(table["flux"], unit="m")
    else:
        table["flux"].unit = "m"
    table["flux"].description = "fixed input payload"
    table["flux"].meta = {"calibration": ["A"]}
    table["id"].format = "d"
    if layout == "strided":
        table = table[::2]
    if layout == "reversed":
        table = table[-1::-2]
    if layout == "bigendian":
        table["id"] = np.asarray(table["id"]).astype(">u8" if kind == "u8" else ">i8")
    if layout == "readonly":
        for col in table.columns.values():
            col.flags.writeable = False
    # Begin with genuinely fresh input length/groups caches.
    vars(table).pop("_first_colname", None)
    vars(table).pop("_groups", None)
    keys = (
        ["band", "id", "flag"]
        if kind == "mixed"
        else ["id", *[f"k{i}" for i in range(1, 8)]]
        if kind == "eight"
        else "id"
    )
    return table, keys


def evaluate(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            out, error = call(), None
        except Exception as e:
            out, error = (
                None,
                (
                    type(e),
                    str(e),
                    type(e.__cause__) if e.__cause__ else None,
                    str(e.__cause__) if e.__cause__ else None,
                ),
            )
    return out, error, [(w.category, str(w.message)) for w in caught]


def compare_pair(factory, expected_backend):
    expected_input, expected_keys = factory()
    actual_input, actual_keys = factory()
    assert input_state(actual_input) == input_state(expected_input)
    expected, ee, ew = evaluate(lambda: ORIGINAL(expected_input, expected_keys))
    with capture_dispatch() as routes, original_grouping() as scope:
        actual, ae, aw = evaluate(lambda: actual_input.group_by(actual_keys))
    assert scope.restored and scope.calls == 1 and scope.core_calls == 1
    assert (ae, aw) == (ee, ew)
    assert input_state(actual_input) == input_state(expected_input)
    if expected is not None:
        assert type(actual) is type(actual_input) is type(expected)
        assert type(vars(actual)["_groups"]) is TableGroups
        assert table_state(actual, True) == table_state(expected, True)
        for name in actual.colnames:
            assert np.shares_memory(actual[name], actual_input[name]) == np.shares_memory(
                expected[name], expected_input[name]
            )
        actual_pickle, ape, apw = evaluate(lambda: pickle.dumps(actual, protocol=5))
        expected_pickle, epe, epw = evaluate(lambda: pickle.dumps(expected, protocol=5))
        assert (ape, apw) == (epe, epw)  # local custom classes may be unpicklable on both paths
        if ape is None:
            assert actual_pickle == expected_pickle
            restored_actual = pickle.loads(actual_pickle)
            restored_expected = pickle.loads(expected_pickle)
            # Match reference serialization/cache policy without manufacturing groups.
            assert input_state(restored_actual) == input_state(restored_expected)
            assert table_state(restored_actual) == table_state(restored_expected)
            assert ("_groups" in vars(restored_actual)) == ("_groups" in vars(restored_expected))
            ga, ge = restored_actual.groups, restored_expected.groups
            assert type(ga) is type(ge) is TableGroups
            assert array_state(ga.indices) == array_state(ge.indices)
            assert vars(ga)["_keys"] is vars(ge)["_keys"] is None
    if expected_backend is not None:
        assert {backend for op, backend, reason in routes if op == "table.group_by"} == {
            expected_backend
        }
    return actual


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("n", [0, 4095, 4096, 4097, 8191, 8192])
@pytest.mark.parametrize("kind", ["i8", "u8", "mixed", "eight", "compressed"])
def test_original_classes_sizes_order_storage_and_serialization(cls, n, kind):
    compare_pair(lambda: fixture(cls, n, kind), "rust" if n >= 4096 else "astropy")


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("kind", ["i8", "u8", "mixed"])
@pytest.mark.parametrize("layout", ["strided", "reversed", "bigendian", "readonly"])
def test_layouts_with_original_storage(cls, kind, layout):
    compare_pair(lambda: fixture(cls, 4096, kind, layout), "rust")


@pytest.mark.parametrize(
    "problem",
    [
        "float",
        "string",
        "mask",
        "index",
        "external",
        "duplicate_names",
        "missing",
        "custom_table",
        "custom_column",
    ],
)
def test_reference_fallback_errors_warnings_and_input_state(problem):
    class CustomTable(Table):
        pass

    class CustomColumn(Column):
        pass

    def factory():
        t, k = fixture(CustomTable if problem == "custom_table" else Table, 4096)
        if problem == "float":
            t["id"] = np.asarray(t["id"], dtype=float)
        if problem == "string":
            t["id"] = np.asarray(t["id"]).astype(str)
        if problem == "mask":
            t = Table(t, masked=True)
            t["id"].mask[11] = True
        if problem == "index":
            t.add_index("id")
        if problem == "external":
            k = np.asarray(t["id"]).copy()
        if problem == "duplicate_names":
            k = ["id", "id"]
        if problem == "missing":
            k = ["missing"]
        if problem == "custom_column":
            t.replace_column("flux", CustomColumn(t["flux"]))
        vars(t).pop("_first_colname", None)
        return t, k

    # Custom Table bypasses core by design but still calls captured original.
    if problem == "custom_table":
        expected, _ = factory()
        actual, k = factory()
        e = ORIGINAL(expected, k)
        with original_grouping() as scope:
            a = actual.group_by(k)
        assert type(a) is CustomTable and scope.core_calls == 0 and scope.restored
        assert table_state(a, True) == table_state(e, True)
    else:
        compare_pair(factory, "astropy")


@pytest.mark.parametrize("cls", [Table, QTable])
def test_original_lazy_groups_descriptor_and_reference_aggregate(cls):
    table, keys = fixture(cls, 8192)
    with original_grouping() as scope:
        assert Table.__dict__["groups"] is GROUPS_PROPERTY
        assert "group_by" not in QTable.__dict__ and "groups" not in QTable.__dict__
        assert "_groups" not in vars(table)
        groups = table.groups
        assert type(groups) is TableGroups and table.groups is groups
        result = table.group_by(keys)
        assert table.groups is groups
        assert type(result.groups) is TableGroups
        assert type(result.groups).aggregate is TableGroups.aggregate
        with capture_dispatch() as dispatch:
            summary = result.groups.aggregate(np.sum)
        assert not dispatch and type(summary) is cls
    assert scope.restored and Table.__dict__["groups"] is GROUPS_PROPERTY


@pytest.mark.parametrize("disabled", ["backend", "environment"])
def test_disabled_backend_delegates_original(monkeypatch, disabled):
    if disabled == "environment":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    with use_backend("astropy" if disabled == "backend" else "auto"):
        compare_pair(lambda: fixture(Table, 4096), "astropy")


@pytest.mark.parametrize("fail", [False, True])
def test_metadata_copy_callback_cache_stages_and_failures(fail):
    def run(candidate):
        table, keys = fixture(Table, 8192)
        events = []

        class Probe:
            def __deepcopy__(self, memo):
                events.append(
                    (
                        "_first_colname" in vars(table),
                        "_groups" in vars(table),
                        tuple(sorted(vars(table))),
                    )
                )
                if fail:
                    raise RuntimeError("explicit metadata copy failure")
                return "copied metadata"

        table["id"].meta["probe"] = Probe()
        if candidate:
            with original_grouping() as scope:
                out, error, warns = evaluate(lambda: table.group_by(keys))
            assert scope.restored
        else:
            out, error, warns = evaluate(lambda: ORIGINAL(table, keys))
        return (
            error,
            warns,
            events,
            input_state(table),
            table_state(out, True) if out is not None else None,
        )

    assert run(True) == run(False)


def test_method_signature_classes_and_exact_restoration_on_body_error():
    assert inspect.signature(Table.group_by) == inspect.signature(ORIGINAL)

    class BodyError(Exception):
        pass

    with pytest.raises(BodyError):
        with original_grouping() as scope:
            assert inspect.signature(Table.group_by) == inspect.signature(ORIGINAL)
            raise BodyError("body")
    assert scope.restored and Table.group_by is ORIGINAL


def test_target_drift_restored_and_body_error_priority():
    with pytest.raises(RuntimeError, match="drift"):
        with original_grouping() as scope:
            Table.group_by = lambda *a, **k: None
    assert scope.restored and scope.issues and Table.group_by is ORIGINAL
    with pytest.raises(ValueError, match="primary"):
        with original_grouping() as scope:
            Table.group_by = lambda *a, **k: None
            raise ValueError("primary")
    assert scope.restored and scope.issues and Table.group_by is ORIGINAL


def test_nesting_and_background_admission_refused():
    with original_grouping():
        with pytest.raises(RuntimeError, match="nested"):
            original_grouping().__enter__()
    errors = []

    def worker():
        try:
            with original_grouping():
                pass
        except Exception as error:
            errors.append((type(error), str(error)))

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    assert errors and errors[0][0] is RuntimeError and "main-thread" in errors[0][1]
    assert Table.group_by is ORIGINAL


def test_helper_drift_refuses_call_and_restores_owned_descriptor():
    old = rt._group_by
    try:
        with pytest.raises(RuntimeError, match="helper drift"):
            with original_grouping() as scope:
                rt._group_by = lambda *a, **k: None
                table, keys = fixture(Table, 4096)
                table.group_by(keys)
        assert scope.restored
    finally:
        rt._group_by = old
    assert Table.group_by is ORIGINAL


@pytest.mark.parametrize("body_error", [False, True])
@pytest.mark.parametrize("copied_context", [False, True])
def test_idle_background_owner_native_nonowner_reference_and_late_alias(body_error, copied_context):
    ready = threading.Event()
    active_call = threading.Event()
    active_done = threading.Event()
    after_exit = threading.Event()
    results = {}
    failures = []

    def background(alias):
        try:
            table, keys = fixture(Table, 4096, "mixed")
            ready.set()
            if not active_call.wait(5):
                raise RuntimeError("owner did not release active barrier")
            with capture_dispatch() as routes:
                results["active"] = table.group_by(keys)
            results["active_dispatch"] = dict(routes)
            active_done.set()
            if not after_exit.wait(5):
                raise RuntimeError("owner did not release exit barrier")
            with capture_dispatch() as routes:
                results["late"] = alias(table, keys)
            results["late_dispatch"] = dict(routes)
        except BaseException as error:
            failures.append(error)
            ready.set()

    thread = None
    try:
        try:
            with original_grouping() as scope:
                alias = Table.group_by
                inherited = contextvars.copy_context()
                target = (
                    (lambda: inherited.run(background, alias))
                    if copied_context
                    else (lambda: background(alias))
                )
                thread = threading.Thread(target=target)
                thread.start()
                assert ready.wait(5) and not failures
                # Idle unrelated Python thread must not reject owner dispatch.
                table, keys = fixture(Table, 4096, "mixed")
                with capture_dispatch() as routes:
                    owner = table.group_by(keys)
                assert {backend for op, backend, reason in routes if op == "table.group_by"} == {
                    "rust"
                }
                active_call.set()
                assert active_done.wait(5) and not failures
                if body_error:
                    raise ValueError("owner body error")
        except ValueError as error:
            assert body_error and str(error) == "owner body error"
        assert scope.restored and Table.group_by is ORIGINAL
    finally:
        active_call.set()
        after_exit.set()
        if thread is not None:
            thread.join(10)
    assert not thread.is_alive() and not failures
    assert results["active_dispatch"] == results["late_dispatch"] == {}
    assert table_state(results["active"], True) == table_state(owner, True)
    assert table_state(results["late"], True) == table_state(owner, True)
    # Saved owner alias after scope also delegates; no stale native route/error.
    with capture_dispatch() as routes:
        late = alias(table, keys)
    assert not routes and table_state(late, True) == table_state(owner, True)


def test_asyncio_preexisting_context_child_inheritance_and_reset():
    from rastropy._table_scope import _CONTEXT

    async def observe():
        outside_ready = asyncio.Event()
        late_ready = asyncio.Event()

        async def call_when(event):
            table, keys = fixture(Table, 4096, "mixed")
            await event.wait()
            with capture_dispatch() as routes:
                out = table.group_by(keys)
            return table_state(out, True), dict(routes)

        # Task captures the outside context before scope installation.
        existing = asyncio.create_task(call_when(outside_ready))
        with original_grouping() as scope:
            outside_ready.set()
            outside = await existing
            inherited = asyncio.create_task(call_when(outside_ready))
            inside = await inherited
            late = asyncio.create_task(call_when(late_ready))
            assert _CONTEXT.get() is scope
        assert scope.restored and _CONTEXT.get() is None
        late_ready.set()
        after = await late
        assert outside[1] == after[1] == {}
        assert {backend for op, backend, reason in inside[1] if op == "table.group_by"} == {"rust"}
        assert outside[0] == inside[0] == after[0]
        with pytest.raises(ValueError, match="async body"):
            with original_grouping():
                raise ValueError("async body")
        assert _CONTEXT.get() is None and Table.group_by is ORIGINAL

    asyncio.run(observe())


@pytest.mark.parametrize(
    "args,kwargs",
    [
        ((), {}),
        ((None,), {}),
        ((None, "x", "y"), {}),
        ((None, "x"), {"keys": "y"}),
        ((None,), {"unexpected": 1}),
    ],
)
def test_argument_errors_delegate_exact_captured_function(args, kwargs):
    expected = evaluate(lambda: ORIGINAL(*args, **kwargs))
    with original_grouping():
        actual = evaluate(lambda: Table.group_by(*args, **kwargs))
    assert actual == expected


@pytest.mark.parametrize("aggregate", [False, True])
@pytest.mark.parametrize("foreign_context", ["copied", "preexisting"])
def test_foreign_exit_preserves_live_owner_and_owner_can_continue(aggregate, foreign_context):
    from rastropy import _table_scope as adapter
    from rastropy._table_scope import _CONTEXT

    outside = contextvars.Context()
    original_aggregate = TableGroups.aggregate
    with original_grouping(aggregate=aggregate) as scope:
        foreign = contextvars.copy_context() if foreign_context == "copied" else outside
        method = Table.group_by
        aggregate_method = TableGroups.aggregate
        with pytest.raises(RuntimeError, match="entering context"):
            foreign.run(scope.__exit__, None, None, None)
        assert scope.active and adapter._ACTIVE is scope and _CONTEXT.get() is scope
        assert Table.group_by is method and TableGroups.aggregate is aggregate_method
        table, keys = fixture(Table, 4096, "mixed")
        with capture_dispatch() as routes:
            out = table.group_by(keys)
        assert type(out) is Table and type(out.groups) is TableGroups
        assert {backend for op, backend, reason in routes if op == "table.group_by"} == {"rust"}
    assert scope.restored and not scope.active and adapter._ACTIVE is None
    assert _CONTEXT.get() is None and Table.group_by is ORIGINAL
    assert TableGroups.aggregate is original_aggregate


@pytest.mark.parametrize("aggregate", [False, True])
def test_inactive_and_double_exit_leave_all_shared_state_unchanged(aggregate):
    from rastropy import _table_scope as adapter
    from rastropy._table_scope import _CONTEXT

    scope = original_grouping(aggregate=aggregate)
    before = (Table.group_by, TableGroups.aggregate, adapter._ACTIVE, _CONTEXT.get())
    with pytest.raises(RuntimeError, match="not active"):
        scope.__exit__(None, None, None)
    assert (Table.group_by, TableGroups.aggregate, adapter._ACTIVE, _CONTEXT.get()) == before
    with scope:
        pass
    before = (Table.group_by, TableGroups.aggregate, adapter._ACTIVE, _CONTEXT.get())
    with pytest.raises(RuntimeError, match="not active"):
        scope.__exit__(None, None, None)
    assert (Table.group_by, TableGroups.aggregate, adapter._ACTIVE, _CONTEXT.get()) == before
