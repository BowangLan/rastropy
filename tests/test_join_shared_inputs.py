"""Default-key derivation and cleanup when both join inputs are one table."""

import warnings

import astropy.table as reference
import numpy as np
import pytest
from rastropy_test_identity import package_runtime_identity  # noqa: F401
from test_join_metadata_state import MARKER, CopyProbe
from test_multikey_join import assert_table

import rastropy.table as fast
from rastropy import capture_dispatch


class SharedCopyProbe(CopyProbe):
    """Deterministic fixture value; warning strings need no address rewriting."""

    def __repr__(self):
        return f"SharedCopyProbe({self.label!r})"

    def __eq__(self, other):
        if type(other) is not type(self):
            return NotImplemented
        if (
            self.label != other.label
            or type(self.owner) is not type(other.owner)
            or self.owner.colnames != other.owner.colnames
        ):
            return False
        return all(
            self.owner[name].dtype == other.owner[name].dtype
            and np.ndarray.tobytes(self.owner[name]) == np.ndarray.tobytes(other.owner[name])
            for name in self.owner.colnames
        )


def fixture(count, scope, duplicates=False, preexisting_marker=False):
    ids = np.array([6, 3, 5, 0, 7, 2, 4, 1], dtype=np.int64)
    if duplicates:
        ids[-1] = ids[0]
    fields = {"id": ids}
    specs = [
        ("band", "u1"),
        ("flag", "?"),
        ("tile", ">i2"),
        ("camera", "i1"),
        ("wide", ">u8"),
        ("small", "<u2"),
        ("negative", ">i4"),
    ]
    for name, dtype in specs[: count - 1]:
        fields[name] = (ids % 2).astype(dtype)
    table = reference.Table(fields)
    if preexisting_marker:
        table[MARKER] = np.arange(8, dtype=np.int64) + 100
    events = []
    probe = None
    if scope != "none":
        probe = SharedCopyProbe(table, scope, events)
        target = table.meta if scope == "table" else table["id"].meta
        target["probe"] = probe
    return table, events, probe


def run(function, count, scope, options, **fixture_options):
    table, events, probe = fixture(count, scope, **fixture_options)
    original = {name: column for name, column in table.columns.items() if name != MARKER}
    stored = {name: np.ndarray.tobytes(column) for name, column in original.items()}
    with warnings.catch_warnings(record=True) as warnings_seen, capture_dispatch() as dispatch:
        warnings.simplefilter("always")
        try:
            output = function(table, table, **options)
        except Exception as error:
            output, failure = None, (type(error), str(error))
        else:
            failure = None
    assert MARKER not in table.colnames
    assert tuple(table.colnames) == tuple(original)
    assert all(table[name] is column for name, column in original.items())
    assert {name: np.ndarray.tobytes(column) for name, column in table.columns.items()} == stored
    if output is not None and scope == "table":
        # Source metadata merge retains the right-hand original probe object.
        # Compare this relationship within each run, not process addresses.
        assert output.meta["probe"] is probe and probe.owner is table
    return output, failure, [(w.category, str(w.message)) for w in warnings_seen], events, dispatch


@pytest.mark.parametrize("count", [1, 2, 8])
@pytest.mark.parametrize("mode", ["inner", "left", "right"])
@pytest.mark.parametrize("scope", ["none", "key", "table"])
def test_default_shared_keys_include_temporary_marker(monkeypatch, count, mode, scope):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    options = {"keys": None, "join_type": mode, "keep_order": True}
    expected = run(reference.join, count, scope, options)
    actual = run(fast.join, count, scope, options)
    assert actual[1] is None and expected[1] is None
    assert_table(actual[0], expected[0])
    assert actual[2:4] == expected[2:4]
    assert len(actual[0]) == 8
    assert {backend for operation, backend, reason in actual[4]} == {"rust"}


@pytest.mark.parametrize("count", [1, 2])
@pytest.mark.parametrize("mode", ["inner", "left", "right"])
def test_explicit_keys_preserve_reference_sort_column_failure(monkeypatch, count, mode):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    options = {"keys": ["id"], "join_type": mode, "keep_order": True}
    expected = run(reference.join, count, "key", options)
    actual = run(fast.join, count, "key", options)
    assert actual[0] is None and expected[0] is None
    assert actual[1:4] == expected[1:4]
    assert actual[1][0] is ValueError


@pytest.mark.parametrize("count", [1, 2])
def test_duplicate_original_keys_delegate_before_reference_adds_ordinal(monkeypatch, count):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    options = {"keys": None, "join_type": "inner", "keep_order": True}
    expected = run(reference.join, count, "table", options, duplicates=True)
    actual = run(fast.join, count, "table", options, duplicates=True)
    assert actual[1] is None and expected[1] is None
    assert_table(actual[0], expected[0])
    assert actual[2:4] == expected[2:4]
    assert len(actual[0]) == 8
    assert {backend for operation, backend, reason in actual[4]} == {"astropy"}


def test_preexisting_marker_preserves_reference_input_column_removal(monkeypatch):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    options = {"keys": None, "join_type": "inner", "keep_order": True}
    expected = run(reference.join, 2, "table", options, preexisting_marker=True)
    actual = run(fast.join, 2, "table", options, preexisting_marker=True)
    assert actual[1] is None and expected[1] is None
    assert_table(actual[0], expected[0])
    assert actual[2:4] == expected[2:4]
    assert {backend for operation, backend, reason in actual[4]} == {"astropy"}


def test_default_key_materialization_fault_still_removes_temporary_marker(monkeypatch):
    """Fault injection checks cleanup, not arbitrary private-override parity."""
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    table, _, _ = fixture(2, "none")
    original = {name: np.ndarray.tobytes(column) for name, column in table.columns.items()}
    select_keys = fast._integer_group_keys

    class FaultingKeys(list):
        def __iter__(self):
            if MARKER in table.colnames:
                raise MemoryError("injected key materialization failure")
            return super().__iter__()

    def keys_with_fault(source, keys):
        selected = select_keys(source, keys)
        return FaultingKeys(selected) if selected is not None else None

    monkeypatch.setattr(fast, "_integer_group_keys", keys_with_fault)
    with pytest.raises(MemoryError, match="injected key materialization failure"):
        fast.join(table, table, keys=None, keep_order=True)
    assert MARKER not in table.colnames
    assert {name: np.ndarray.tobytes(column) for name, column in table.columns.items()} == original
