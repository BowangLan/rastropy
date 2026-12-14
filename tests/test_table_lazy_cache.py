"""Fresh Table cache transitions remain visible at reference callback stages.

The oracle always receives original Astropy Tables, including for unique: using
the local subclass there would dispatch its group_by back into the candidate.
No fixture calls Table.__len__, reads .indices/.info, or removes private caches.
"""

import warnings
import weakref
from types import MemberDescriptorType

import astropy.table as reference
import numpy as np
import pytest
from rastropy_test_identity import package_runtime_identity  # noqa: F401

import rastropy.table as fast
from rastropy import capture_dispatch


def raw(value):
    return object.__getattribute__(value, "__dict__")


def stored_value(value, owner):
    """Detach audited raw slot values without invoking info/property getters."""
    if type(value) in (str, bool, int, float, type(None)):
        return value
    if type(value) in (tuple, list):
        return (type(value), tuple(stored_value(item, owner) for item in value))
    if type(value) is dict:
        return tuple((key, stored_value(item, owner)) for key, item in value.items())
    if type(value) is weakref.ReferenceType:
        # Compare the owner relation, without dereferencing or retaining its
        # target. Independent fixtures naturally have different allocations.
        return (type(value), any(value is item for item in weakref.getweakrefs(owner)))
    raise AssertionError(f"unadmitted stored info value: {type(value)}")


def info_state(column):
    namespace = raw(column)
    if "info" not in namespace:
        return {"present": False}
    info = namespace["info"]
    slots = {}
    for cls in type(info).__mro__:
        for name, descriptor in vars(cls).items():
            if type(descriptor) is not MemberDescriptorType:
                continue
            try:
                value = descriptor.__get__(info, type(info))
            except AttributeError:
                slots[name] = {"present": False}
            else:
                slots[name] = {"present": True, "value": stored_value(value, column)}
    return {"present": True, "type": type(info), "slots": slots}


def cache_state(table):
    namespace = raw(table)
    return {
        "first_colname": (
            {"present": True, "value": namespace["_first_colname"]}
            if "_first_colname" in namespace
            else {"present": False}
        ),
        "column_info": {name: info_state(column) for name, column in namespace["columns"].items()},
    }


class CopyProbe:
    def __init__(self, label, pair, events, fail):
        self.label, self.pair, self.events, self.fail = label, pair, events, fail

    def __deepcopy__(self, memo):
        self.events.append(
            {"label": self.label, "inputs": tuple(cache_state(t) for t in self.pair)}
        )
        if self.fail == self.label:
            raise RuntimeError("fresh-cache metadata copy failed: " + self.label)
        return {"copied": self.label}


def fixture(size, alias, fail=None, key_dtype="i8"):
    # Unique array keys prove a linear output bound before either Table exists.
    left_ids = np.arange(size, dtype=key_dtype)
    right_ids = np.arange(size // 2, size + size // 2, dtype=key_dtype)
    if np.dtype(key_dtype).kind == "u":
        left_ids += np.uint64(1 << 63)
        right_ids += np.uint64(1 << 63)
    assert np.unique(left_ids).size == np.unique(right_ids).size == size
    left = reference.Table({"id": left_ids, "flux": np.arange(size, dtype=np.float32)})
    right_key = "catalog_id" if alias else "id"
    right = reference.Table({right_key: right_ids, "error": np.ones(size, dtype=np.float32)})
    pair = left, right
    assert all(type(table) is reference.Table for table in pair)
    constructor = tuple(cache_state(table) for table in pair)
    assert all(not state["first_colname"]["present"] for state in constructor)
    events = []
    for table, name, label in (
        (left, "id", "left_key"),
        (left, "flux", "left_payload"),
        (right, right_key, "right_key"),
    ):
        raw(table)["columns"][name].meta["probe_" + label] = CopyProbe(label, pair, events, fail)
    left.meta["table_probe"] = CopyProbe("left_table", pair, events, fail)
    return pair, constructor, events


def output_state(table, inputs):
    columns = raw(table)["columns"]
    return (
        type(table),
        tuple(
            (
                name,
                type(column),
                column.dtype.str,
                column.shape,
                np.ndarray.tobytes(column),
                column.mask.tobytes() if isinstance(column, reference.MaskedColumn) else None,
                column.unit,
                column.meta,
            )
            for name, column in columns.items()
        ),
        table.meta,
        tuple(
            (name, side, input_name, np.shares_memory(column, original))
            for name, column in columns.items()
            for side, input_table in enumerate(inputs)
            for input_name, original in raw(input_table)["columns"].items()
        ),
    )


def exception_chain(error):
    result, seen = [], set()
    while error is not None:
        assert id(error) not in seen
        seen.add(id(error))
        following = error.__cause__ if error.__cause__ is not None else error.__context__
        result.append(
            (
                type(error),
                str(error),
                error.__suppress_context__,
                "cause" if error.__cause__ is not None else "context" if following else None,
            )
        )
        error = following
    return tuple(result)


def observe(function, size, alias, options, *, operation="join", fail=None, key_dtype="i8"):
    pair, constructor, events = fixture(size, alias, fail, key_dtype)
    original_columns = tuple(tuple(raw(table)["columns"].values()) for table in pair)
    original_bytes = tuple(
        tuple(np.ndarray.tobytes(column) for column in columns) for columns in original_columns
    )
    before = tuple(cache_state(table) for table in pair)
    assert before == constructor
    assert before == tuple(cache_state(table) for table in pair)
    with warnings.catch_warnings(record=True) as caught, capture_dispatch() as routes:
        warnings.simplefilter("always")
        try:
            output = (
                function(*pair, **options) if operation == "join" else function(pair[0], **options)
            )
        except Exception as error:
            output, failure = None, (type(error), str(error))
            chain = exception_chain(error)
        else:
            failure = None
            chain = ()
    after = tuple(cache_state(table) for table in pair)
    for table, columns, payloads in zip(pair, original_columns, original_bytes, strict=True):
        current_columns = tuple(raw(table)["columns"].values())
        assert len(current_columns) == len(columns)
        assert all(a is b for a, b in zip(current_columns, columns, strict=True))
        assert tuple(np.ndarray.tobytes(column) for column in current_columns) == payloads
    grouped_state = None
    if output is not None and operation == "group_by":
        groups = output.groups
        grouped_state = (
            type(groups),
            groups.indices.dtype.str,
            groups.indices.tobytes(),
            output_state(groups.keys, pair),
        )
    return {
        "constructor": constructor,
        "before": before,
        "callbacks": events,
        "after": after,
        "failure": failure,
        "exception_chain": chain,
        "warnings": tuple((item.category, str(item.message)) for item in caught),
        "output": None if output is None else output_state(output, pair),
        "groups": grouped_state,
    }, routes


def join_options(alias, mode, keep):
    keys = {"keys_left": "id", "keys_right": "catalog_id"} if alias else {"keys": "id"}
    return {**keys, "join_type": mode, "keep_order": keep}


@pytest.mark.parametrize("size", [8, 4096])
@pytest.mark.parametrize("alias", [False, True], ids=["shared", "different-names"])
@pytest.mark.parametrize("mode,keep", [("inner", False), ("left", True), ("right", True)])
def test_native_join_preserves_fresh_cache_callback_order(monkeypatch, size, alias, mode, keep):
    if size == 8:
        monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    options = join_options(alias, mode, keep)
    expected, _ = observe(reference.join, size, alias, options)
    actual, routes = observe(fast.join, size, alias, options)
    assert actual == expected
    assert actual["failure"] is None and actual["callbacks"]
    assert {backend for operation, backend, reason in routes} == {"rust"}
    if alias:
        # Named-key preparation copies metadata before original-table len; only
        # the keep-order marker owner has its length cache at that stage.
        first = actual["callbacks"][0]["inputs"]
        expected_present = (keep and mode != "right", keep and mode == "right")
        assert tuple(state["first_colname"]["present"] for state in first) == expected_present


@pytest.mark.parametrize("alias", [False, True])
@pytest.mark.parametrize("mode,keep", [("inner", False), ("left", True), ("right", True)])
def test_small_join_fallback_does_not_pre_materialize_cache(alias, mode, keep):
    options = join_options(alias, mode, keep)
    expected, _ = observe(reference.join, 8, alias, options)
    actual, routes = observe(fast.join, 8, alias, options)
    assert actual == expected
    assert {backend for operation, backend, reason in routes} == {"astropy"}


@pytest.mark.parametrize("alias", [False, True])
@pytest.mark.parametrize("problem", ["missing-key", "invalid-mode"])
def test_join_validation_failure_preserves_fresh_input_cache(monkeypatch, alias, problem):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    options = join_options(alias, "inner", False)
    if problem == "missing-key":
        options["keys_left" if alias else "keys"] = "missing"
    else:
        options["join_type"] = "invalid"
    expected, _ = observe(reference.join, 8, alias, options)
    actual, _ = observe(fast.join, 8, alias, options)
    assert actual == expected
    assert actual["failure"] is not None


@pytest.mark.parametrize("alias", [False, True])
@pytest.mark.parametrize("mode,keep", [("inner", False), ("left", True), ("right", True)])
def test_metadata_failure_preserves_fresh_cache_and_marker_cleanup(monkeypatch, alias, mode, keep):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    options = join_options(alias, mode, keep)
    expected, _ = observe(reference.join, 8, alias, options, fail="left_key")
    actual, _ = observe(fast.join, 8, alias, options, fail="left_key")
    assert actual == expected
    expected_failure = (
        (ValueError, "unable to convert data to Column for Table")
        if alias
        else (RuntimeError, "fresh-cache metadata copy failed: left_key")
    )
    assert actual["failure"] == expected_failure


def grouping_function(operation, candidate):
    module = fast if candidate else reference
    return module.Table.group_by if operation == "group_by" else module.unique


@pytest.mark.parametrize("size", [8, 4096])
@pytest.mark.parametrize("key_dtype", ["i8", "u8"])
@pytest.mark.parametrize("operation", ["group_by", "unique"])
def test_native_grouping_copies_metadata_before_input_length_cache(
    monkeypatch, size, key_dtype, operation
):
    if size == 8:
        monkeypatch.setattr(fast, "_MIN_GROUP_ROWS", 1)
    expected, _ = observe(
        grouping_function(operation, False),
        size,
        False,
        {"keys": ["id"]},
        operation=operation,
        key_dtype=key_dtype,
    )
    actual, routes = observe(
        grouping_function(operation, True),
        size,
        False,
        {"keys": ["id"]},
        operation=operation,
        key_dtype=key_dtype,
    )
    assert actual == expected
    assert actual["failure"] is None and actual["callbacks"]
    assert {backend for op, backend, reason in routes} == {"rust"}
    assert all(not event["inputs"][0]["first_colname"]["present"] for event in actual["callbacks"])
    assert actual["after"][0]["first_colname"] == {"present": True, "value": "id"}


@pytest.mark.parametrize("key_dtype", ["i8", "u8"])
@pytest.mark.parametrize("operation", ["group_by", "unique"])
def test_grouping_metadata_failure_leaves_original_length_cache_absent(
    monkeypatch, key_dtype, operation
):
    monkeypatch.setattr(fast, "_MIN_GROUP_ROWS", 1)
    expected, _ = observe(
        grouping_function(operation, False),
        8,
        False,
        {"keys": ["id"]},
        operation=operation,
        key_dtype=key_dtype,
        fail="left_key",
    )
    actual, _ = observe(
        grouping_function(operation, True),
        8,
        False,
        {"keys": ["id"]},
        operation=operation,
        key_dtype=key_dtype,
        fail="left_key",
    )
    assert actual == expected
    assert actual["failure"] == (ValueError, "unable to convert data to Column for Table")
    assert not actual["after"][0]["first_colname"]["present"]


@pytest.mark.parametrize("operation", ["group_by", "unique"])
@pytest.mark.parametrize("problem", ["small-fallback", "missing-key"])
def test_grouping_fallback_preserves_original_cache_stages(monkeypatch, operation, problem):
    if problem == "missing-key":
        monkeypatch.setattr(fast, "_MIN_GROUP_ROWS", 1)
    options = {"keys": ["missing" if problem == "missing-key" else "id"]}
    expected, _ = observe(
        grouping_function(operation, False), 8, False, options, operation=operation
    )
    actual, routes = observe(
        grouping_function(operation, True), 8, False, options, operation=operation
    )
    assert actual == expected
    assert {backend for op, backend, reason in routes} == {"astropy"}
    assert (actual["failure"] is not None) is (problem == "missing-key")
