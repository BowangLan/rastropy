"""Tiny regressions for cached info eligibility, with original callback traces.

The reference receives the same Rastropy container class in a separate fixture,
so pre-existing Table/TableGroups subclass identity gaps are not mistaken for a
new info-guard failure. No aggregate operation or canonical-class equivalence is
claimed. Existing standalone audit counterexamples are not edited by this file.
"""

import warnings
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from astropy import table as reference
from astropy import units as u
from astropy.table.column import ColumnInfo, MaskedColumnInfo
from astropy.units.quantity import QuantityInfo
from rastropy_test_identity import (
    PACKAGE_ROOT,
    package_runtime_identity,  # noqa: F401
)

import rastropy
from rastropy import capture_dispatch, use_backend
from rastropy import table as fast

assert Path(rastropy.__file__).resolve().parent == PACKAGE_ROOT
assert Path(fast.__file__).resolve() == PACKAGE_ROOT / "table/__init__.py"

TRACE = []


def trace_get(self, name):
    TRACE.append(("get", name))
    return object.__getattribute__(self, name)


def trace_set(self, name, value):
    TRACE.append(("set", name))
    return object.__setattr__(self, name, value)


def modulo_sort(self):
    TRACE.append(("sortable-call",))
    return [np.asarray(self._parent) % 2]


class CustomInfo(ColumnInfo):
    __getattribute__ = trace_get
    __setattr__ = trace_set
    get_sortable_arrays = modulo_sort


class CustomMaskedInfo(MaskedColumnInfo):
    __getattribute__ = trace_get
    __setattr__ = trace_set
    get_sortable_arrays = modulo_sort


class CustomQuantityInfo(QuantityInfo):
    __getattribute__ = trace_get
    __setattr__ = trace_set


class PoisonInfo:
    def __getattribute__(self, name):
        TRACE.append(("poison-get", name))
        raise RuntimeError("poison info getter: " + name)


def install(column, method):
    canonical = MaskedColumnInfo if type(column) is reference.MaskedColumn else ColumnInfo
    custom = CustomMaskedInfo if canonical is MaskedColumnInfo else CustomInfo
    raw = object.__getattribute__(column, "__dict__")
    if method == "absent":
        raw.pop("info", None)
    elif method == "none":
        raw["info"] = None
    elif method == "ordinary_assignment":
        column.info = custom(bound=True)
        assert type(column.info) is canonical
    elif method == "reflection":
        column.info.__class__ = custom
        assert type(raw["info"]) is custom
    elif method == "private_injection":
        raw["info"] = custom(bound=True)
    elif method == "poison":
        raw["info"] = PoisonInfo()
    else:
        raise ValueError(method)


def fixture(method, masked=False, *, single64=False):
    key_class = reference.MaskedColumn if masked else reference.Column
    kwargs = {"mask": [False, False]} if masked else {}
    tables = []
    for side in ("left", "right"):
        columns = [key_class([0, 2], dtype="i8" if single64 else "i4", name="first", **kwargs)]
        if not single64:
            columns.append(reference.Column([7, 7], dtype="u1", name="second"))
        columns.append(
            reference.MaskedColumn(
                [10, 20] if side == "left" else [30, 40],
                name=side + "_payload",
                mask=[False, True],
                unit=u.Jy,
                fill_value=-100,
                meta={"side": side},
            )
        )
        table = fast.Table(columns, copy=False, meta={"same": "value"})
        install(table["first"], method)
        tables.append(table)
    return tables


def capture(call):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = call()
        except Exception as error:
            result, failure = None, (type(error), str(error))
        else:
            failure = None
    return result, failure, [(type(w.message), str(w.message)) for w in caught]


def table_equal(actual, expected, *, grouped=False):
    assert type(actual) is type(expected)
    assert actual.colnames == expected.colnames
    assert actual.meta == expected.meta
    assert actual.masked == expected.masked
    for name in expected.colnames:
        a, b = actual[name], expected[name]
        assert type(a) is type(b)
        assert a.dtype == b.dtype and a.shape == b.shape
        assert np.ndarray.tobytes(a) == np.ndarray.tobytes(b)
        assert a.unit == b.unit and a.info.meta == b.info.meta
        if isinstance(b, reference.MaskedColumn):
            assert a.mask.tobytes() == b.mask.tobytes()
    if grouped:
        # Same supported container class means both accessors attach the same
        # pre-existing NativeTableGroups wrapper. Compare keys/indices too.
        assert type(actual.groups) is type(expected.groups)
        assert actual.groups.indices.tolist() == expected.groups.indices.tolist()
        table_equal(actual.groups.keys, expected.groups.keys)


def exercise(monkeypatch, operation, factory, *, backend, single64=False):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    monkeypatch.setattr(fast, "_MIN_GROUP_ROWS", 1)
    key = ["first"] if single64 else ["first", "second"]
    attribute = {
        "join": "_REFERENCE_JOIN",
        "group_by": "_REFERENCE_GROUP_BY",
        "unique": "_REFERENCE_UNIQUE",
    }[operation]
    original = getattr(fast, attribute)

    def delegate(*args, **kwargs):
        # This must be the first event for any rejected custom-info fixture.
        assert TRACE == [], ("eligibility invoked a custom getter before reference", TRACE)
        TRACE.append(("reference-entry", operation))
        with use_backend("astropy"):
            return original(*args, **kwargs)

    monkeypatch.setattr(fast, attribute, delegate)

    def call_reference(tables):
        TRACE.append(("reference-entry", operation))
        with use_backend("astropy"):
            if operation == "join":
                return original(*tables, keys=key, join_type="outer")
            if operation == "group_by":
                return original(tables[0], key)
            return original(tables[0], keys=key)

    def call_candidate(tables):
        if operation == "join":
            return fast.join(*tables, keys=key, join_type="outer")
        if operation == "group_by":
            return tables[0].group_by(key)
        return fast.unique(tables[0], keys=key)

    expected_tables = factory()
    assert max(map(len, expected_tables)) <= 16
    TRACE.clear()
    expected, failure, warns = capture(lambda: call_reference(expected_tables))
    expected_trace = list(TRACE)
    tables = factory()
    assert max(map(len, tables)) <= 16
    before_columns = [table.colnames[:] for table in tables]
    before_meta = [deepcopy(table.meta) for table in tables]
    TRACE.clear()
    with capture_dispatch() as dispatch:
        actual, actual_failure, actual_warns = capture(lambda: call_candidate(tables))
    actual_trace = list(TRACE)
    assert actual_failure == failure
    assert actual_warns == warns
    assert [table.colnames for table in tables] == before_columns
    assert [table.meta for table in tables] == before_meta
    routes = {key[1] for key in dispatch if key[0] == "table." + operation}
    assert routes == {backend}, dispatch
    if backend == "astropy":
        assert actual_trace == expected_trace
        assert actual_trace[0] == ("reference-entry", operation)
    else:
        assert actual_trace == []
        assert expected_trace == [("reference-entry", operation)]
    if failure is None:
        table_equal(actual, expected, grouped=operation == "group_by")
    return actual, failure, actual_trace


@pytest.mark.parametrize("operation", ["join", "group_by", "unique"])
@pytest.mark.parametrize("masked", [False, True])
@pytest.mark.parametrize("installation", ["reflection", "private_injection"])
def test_custom_cached_info_falls_back_before_any_unknown_getter(
    monkeypatch, operation, masked, installation
):
    result, failure, trace = exercise(
        monkeypatch, operation, lambda: fixture(installation, masked), backend="astropy"
    )
    assert failure is None
    sortable_calls = sum(event == ("sortable-call",) for event in trace)
    if operation == "join":
        assert len(result) == 4 and sortable_calls == 2
    else:
        # For plain columns grouping copies keys and uses array argsort, not
        # this join-specific hook. The shared guard is conservative anyway.
        assert len(result) == 2 and sortable_calls == 0


@pytest.mark.parametrize("masked", [False, True])
@pytest.mark.parametrize("installation", ["reflection", "private_injection"])
def test_custom_info_also_protects_original_single_int64_join(monkeypatch, masked, installation):
    result, failure, trace = exercise(
        monkeypatch,
        "join",
        lambda: fixture(installation, masked, single64=True),
        backend="astropy",
        single64=True,
    )
    assert failure is None and len(result) == 4
    assert sum(event == ("sortable-call",) for event in trace) == 2


@pytest.mark.parametrize("operation", ["join", "group_by", "unique"])
@pytest.mark.parametrize("masked", [False, True])
@pytest.mark.parametrize("installation", ["absent", "none", "ordinary_assignment"])
def test_canonical_public_metadata_or_uninitialized_info_remains_native(
    monkeypatch, operation, masked, installation
):
    result, failure, trace = exercise(
        monkeypatch, operation, lambda: fixture(installation, masked), backend="rust"
    )
    assert failure is None and len(result) == 2 and trace == []


@pytest.mark.parametrize("operation", ["join", "group_by", "unique"])
def test_unknown_poison_info_fails_only_after_reference_entry(monkeypatch, operation):
    _, failure, trace = exercise(
        monkeypatch, operation, lambda: fixture("poison"), backend="astropy"
    )
    assert failure is not None
    assert trace[0] == ("reference-entry", operation)
    assert any(event[0] == "poison-get" for event in trace)


@pytest.mark.parametrize("operation", ["group_by", "unique"])
@pytest.mark.parametrize("custom", [False, True])
def test_quantity_payload_info_is_checked_before_table_indices(monkeypatch, operation, custom):
    def factory():
        table = fast.QTable(
            {
                "first": np.array([0, 2], dtype="i4"),
                "second": np.array([7, 7], dtype="u1"),
                "flux": np.array([1.0, 2.0]) * u.Jy,
            }
        )
        if custom:
            table["flux"].info.__class__ = CustomQuantityInfo
        else:
            table["flux"].info = CustomQuantityInfo(bound=True)
            assert type(table["flux"].info) is QuantityInfo
        return [table, table.copy()]

    # Quantity output metadata uses info fields, not Column .meta properties.
    # Its sorting hook is irrelevant for these ordinary integer key columns.
    exercise(monkeypatch, operation, factory, backend="astropy" if custom else "rust")
