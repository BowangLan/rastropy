"""Metadata callbacks observe temporary input state, including failure cleanup."""

import warnings

import astropy.table as reference
import numpy as np
import pytest
from rastropy_test_identity import package_runtime_identity  # noqa: F401
from test_multikey_join import assert_table

import rastropy.table as fast
from rastropy import capture_dispatch

MARKER = "__astropy_table_keep_order_sort_index__"


class CopyProbe:
    def __init__(self, owner, label, events, fail=False):
        self.owner, self.label, self.events, self.fail = owner, label, events, fail

    def __deepcopy__(self, memo):
        state = {
            "label": self.label,
            "temporary_column": MARKER in self.owner.colnames,
            "columns": tuple(self.owner.colnames),
        }
        self.events.append(state)
        if self.fail:
            raise RuntimeError("metadata copy probe failed: " + self.label)
        return state


def fixture(scope, fail):
    left_ids = np.array([6, 3, 5, 0, 7, 2, 4, 1], dtype=np.int64)
    right_ids = np.array([8, 4, 11, 5, 7, 9, 6, 10], dtype=np.int64)
    left = reference.Table(
        {
            "id": left_ids,
            "band": (left_ids % 2).astype("u1"),
            "flux": np.arange(8, dtype=np.float32),
        }
    )
    right = reference.Table(
        {
            "id": right_ids,
            "band": (right_ids % 2).astype("u1"),
            "error": np.arange(8, dtype=np.float32) + np.float32(0.5),
        }
    )
    events = []
    side, kind = scope.split("_")
    owner = left if side == "left" else right
    probe = CopyProbe(owner, scope, events, fail)
    if kind == "table":
        owner.meta["probe"] = probe
    else:
        column = "id" if kind == "key" else "flux" if side == "left" else "error"
        owner[column].meta["probe"] = probe
    return left, right, events, probe


def observed(function, scope, fail, options):
    left, right, events, probe = fixture(scope, fail)
    original = [tuple(table.columns.values()) for table in (left, right)]
    payloads = [[np.ndarray.tobytes(col) for col in cols] for cols in original]
    with warnings.catch_warnings(record=True) as caught, capture_dispatch() as dispatch:
        warnings.simplefilter("always")
        try:
            out = function(left, right, **options)
        except Exception as error:
            out, failure = None, (type(error), str(error))
        else:
            failure = None
    for table, cols, stored in zip((left, right), original, payloads, strict=True):
        assert MARKER not in table.colnames
        assert tuple(table.colnames) == tuple(col.name for col in cols)
        assert all(a is b for a, b in zip(table.columns.values(), cols, strict=True))
        assert [np.ndarray.tobytes(col) for col in table.columns.values()] == stored
    return out, failure, [(item.category, str(item.message)) for item in caught], events, dispatch


@pytest.mark.parametrize("keys", [["id"], ["id", "band"]])
@pytest.mark.parametrize("mode", ["inner", "left", "right"])
@pytest.mark.parametrize(
    "scope", ["left_key", "right_key", "left_payload", "right_payload", "left_table", "right_table"]
)
def test_keep_order_matches_column_and_table_callback_state(monkeypatch, keys, mode, scope):
    # Input size only controls the performance threshold. Tiny tables make
    # every possible reference output finite and keep this state test bounded.
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    options = {"keys": keys, "join_type": mode, "keep_order": True}
    expected = observed(reference.join, scope, False, options)
    actual = observed(fast.join, scope, False, options)
    assert expected[1] is None and actual[1] is None
    assert_table(actual[0], expected[0])
    assert actual[2:4] == expected[2:4]
    assert actual[3]
    assert {backend for operation, backend, reason in actual[4]} == {"rust"}
    side, stage = scope.split("_")
    temporary_owner = "right" if mode == "right" else "left"
    assert all(
        event["temporary_column"] is (stage != "table" and side == temporary_owner)
        for event in actual[3]
    )


@pytest.mark.parametrize("keys", [["id"], ["id", "band"]])
@pytest.mark.parametrize("mode", ["inner", "left", "right"])
@pytest.mark.parametrize("scope", ["left_key", "right_payload", "left_table", "right_table"])
def test_callback_failure_preserves_exception_trace_and_input_cleanup(
    monkeypatch, keys, mode, scope
):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    options = {"keys": keys, "join_type": mode, "keep_order": True}
    expected = observed(reference.join, scope, True, options)
    actual = observed(fast.join, scope, True, options)
    assert expected[0] is None and actual[0] is None
    assert actual[1:4] == expected[1:4]
    assert actual[1] == (RuntimeError, "metadata copy probe failed: " + scope)


@pytest.mark.parametrize("scope", ["left_key", "right_payload", "left_table", "right_table"])
def test_disabled_ordering_has_no_temporary_input_state(monkeypatch, scope):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    options = {"keys": ["id", "band"], "join_type": "outer", "keep_order": False}
    expected = observed(reference.join, scope, False, options)
    actual = observed(fast.join, scope, False, options)
    assert expected[1] is None and actual[1] is None
    assert_table(actual[0], expected[0])
    assert actual[2:4] == expected[2:4]
    assert all(not event["temporary_column"] for event in actual[3])
