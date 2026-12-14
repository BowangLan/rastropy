"""Original TableGroups aggregate result, state and dispatch differentials."""

import pickle
import threading

import astropy
import numpy as np
import pytest
from astropy.stats import mad_std
from astropy.table import MaskedColumn, QTable, Table
from astropy.table.groups import TableGroups
from astropy.units import Quantity
from test_table_scope_group import ORIGINAL, evaluate, input_state, table_state

from rastropy import _native, capture_dispatch, use_backend
from rastropy import accelerate_tables as original_grouping

ORIGINAL_AGGREGATE = TableGroups.__dict__["aggregate"]
FUNCTIONS = [np.mean, np.median, np.std, np.var, np.min, np.max, mad_std]


def fixture(cls=Table, dtype="f8", problem=None):
    n = 4096
    row = np.arange(n, dtype=np.int64)
    values = ((row % 31 - 15) * 0.5 + (row % 7) * 0.125).astype(dtype)
    table = cls({"id": row % 128, "flux": values}, meta={"catalog": ["original class"]})
    if cls is QTable:
        table["flux"] = Quantity(values, unit="m")
    else:
        table["flux"].unit = "m"
    table["flux"].meta = {"calibration": ["A"]}
    table["flux"].description = "fixed finite data"
    table["flux"].format = ".6f"
    if problem == "mask":
        table.replace_column("flux", MaskedColumn(values, mask=row % 101 == 0, name="flux"))
    if problem == "nan":
        table["flux"][31] = np.nan
    if problem == "inf":
        table["flux"][31] = np.inf
    if problem == "tiny":
        table["flux"][:] = np.finfo(dtype).tiny
    if problem == "overflow":
        table["flux"][:] = np.finfo(dtype).max
    if problem == "constant":
        table["flux"][:] = np.array(0.1, dtype=dtype)
    if problem == "bigendian":
        table["flux"] = values.astype(">f4" if dtype == "f4" else ">f8")
    return table


def paired(cls, dtype, func, problem=None, context=None):
    expected_input = fixture(cls, dtype, problem)
    actual_input = fixture(cls, dtype, problem)
    expected_groups = ORIGINAL(expected_input, "id")
    actual_groups = ORIGINAL(actual_input, "id")
    input_state(actual_groups)
    expected, ee, ew = evaluate(lambda: ORIGINAL_AGGREGATE(expected_groups.groups, func))
    with capture_dispatch() as routes, original_grouping(aggregate=True) as scope:
        assert type(actual_groups.groups) is TableGroups
        actual, ae, aw = evaluate(lambda: actual_groups.groups.aggregate(func))
    assert (
        scope.aggregate_calls == 1
        and scope.restored
        and TableGroups.aggregate is ORIGINAL_AGGREGATE
    )
    assert (ae, aw) == (ee, ew)
    assert input_state(actual_groups) == input_state(expected_groups)
    if expected is not None:
        assert type(actual) is type(expected) is cls
        assert table_state(actual) == table_state(expected)
        assert pickle.dumps(actual, protocol=5) == pickle.dumps(expected, protocol=5)
    return routes


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("func", FUNCTIONS)
def test_original_aggregate_class_dtype_bits_meta_state_warnings(cls, dtype, func):
    routes = paired(cls, dtype, func)
    native_supported = (
        cls is Table
        and func in (np.median, np.std, np.var, np.min, np.max)
        and (dtype == "f8" or (np.__version__ == "2.5.5" and np.getbufsize() == 8192))
    )
    if func is mad_std:
        native_supported = (
            cls is Table
            and astropy.__version__ == "7.2.4"
            and np.__version__ == "2.5.5"
            and np.getbufsize() == 8192
            and _native.short_stack_fp_supported()
        )
        assert routes["table.groups.aggregate", "rust", "mad_std"] == int(native_supported)
    assert (
        any(op == "table.groups.aggregate" and backend == "rust" for op, backend, reason in routes)
        == native_supported
    )


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("func", [np.median, np.std, np.var])
@pytest.mark.parametrize(
    "problem", ["mask", "nan", "inf", "tiny", "overflow", "constant", "bigendian"]
)
def test_numeric_rejections_or_acceptances_keep_existing_domain(dtype, func, problem):
    # Do not claim native for rejected guards; compare exact values/errors/warnings.
    paired(Table, dtype, func, problem)


def test_unsupported_callback_omission_and_late_none_error_order():
    def observe(candidate):
        table = ORIGINAL(fixture(), "id")
        seen = []

        def callback(values):
            seen.append((type(values), values.dtype.str, values.tobytes()))
            if len(seen) == 9:
                return None
            return np.mean(values)

        if candidate:
            with original_grouping(aggregate=True) as scope:
                out, error, warns = evaluate(lambda: table.groups.aggregate(callback))
            assert scope.restored
        else:
            out, error, warns = evaluate(lambda: ORIGINAL_AGGREGATE(table.groups, callback))
        return error, warns, seen, table_state(out) if out is not None else None, input_state(table)

    assert observe(True) == observe(False)


@pytest.mark.parametrize("policy", ["errors", "buffer", "disabled"])
def test_existing_context_guards_are_not_broadened(policy):
    old = np.getbufsize()
    try:
        if policy == "buffer":
            np.setbufsize(4096)
        with np.errstate(all="raise") if policy == "errors" else np.errstate(**np.geterr()):
            with use_backend("astropy" if policy == "disabled" else "auto"):
                routes = paired(Table, "f4", np.std)
        assert not any(
            backend == "rust" for op, backend, reason in routes if op == "table.groups.aggregate"
        )
    finally:
        np.setbufsize(old)


def test_optional_descriptor_restoration_drift_and_late_alias():
    table = ORIGINAL(fixture(), "id")
    with original_grouping() as scope:
        assert TableGroups.aggregate is ORIGINAL_AGGREGATE
    with original_grouping(aggregate=True) as scope:
        alias = TableGroups.aggregate
    assert scope.restored and TableGroups.aggregate is ORIGINAL_AGGREGATE
    with capture_dispatch() as routes:
        late = alias(table.groups, np.median)
    assert not routes and table_state(late) == table_state(
        ORIGINAL_AGGREGATE(table.groups, np.median)
    )
    with pytest.raises(RuntimeError, match="drift"):
        with original_grouping(aggregate=True) as scope:
            TableGroups.aggregate = lambda *a, **k: None
    assert scope.restored and TableGroups.aggregate is ORIGINAL_AGGREGATE


def test_nonowner_aggregate_stays_original_with_independent_table():
    errors = []
    results = {}
    ready = threading.Event()
    release = threading.Event()

    def worker():
        try:
            table = ORIGINAL(fixture(), "id")
            ready.set()
            assert release.wait(5)
            with capture_dispatch() as routes:
                result = table.groups.aggregate(np.median)
            results.update(state=table_state(result), dispatch=dict(routes))
        except BaseException as error:
            errors.append(error)
            ready.set()

    thread = None
    try:
        with original_grouping(aggregate=True):
            thread = threading.Thread(target=worker)
            thread.start()
            assert ready.wait(5)
            release.set()
            thread.join(10)
            assert not thread.is_alive() and not errors
    finally:
        release.set()
        if thread is not None:
            thread.join(10)
    expected = ORIGINAL_AGGREGATE(ORIGINAL(fixture(), "id").groups, np.median)
    assert results["dispatch"] == {} and results["state"] == table_state(expected)


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("fail", [None, "column", "table"])
def test_native_metadata_copy_stage_and_failure_match_original(dtype, fail):
    def observe(candidate):
        table = ORIGINAL(fixture(Table, dtype), "id")
        events = []

        class Probe:
            def __init__(self, label):
                self.label = label

            def __deepcopy__(self, memo):
                events.append(
                    (
                        self.label,
                        "_first_colname" in vars(table),
                        "_groups" in vars(table["flux"]),
                        input_state(table),
                    )
                )
                if self.label == fail:
                    raise RuntimeError("copy failed:" + self.label)
                return "copied:" + self.label

        table["flux"].meta["column_probe"] = Probe("column")
        table.meta["table_probe"] = Probe("table")
        if candidate:
            with original_grouping(aggregate=True) as scope:
                out, error, warns = evaluate(lambda: table.groups.aggregate(np.median))
            assert scope.restored
        else:
            out, error, warns = evaluate(lambda: ORIGINAL_AGGREGATE(table.groups, np.median))
        return (
            error,
            warns,
            events,
            input_state(table),
            table_state(out) if out is not None else None,
        )

    actual, expected = observe(True), observe(False)
    assert actual == expected and actual[2]
