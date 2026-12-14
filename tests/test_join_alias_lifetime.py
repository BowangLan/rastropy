"""Weak-only helper observation and specified mask-failure translation."""

import weakref

import astropy.table as reference
import astropy.table.operations as operations
import numpy as np
import pytest
from astropy.table.column import MaskedColumnInfo
from rastropy_test_identity import package_runtime_identity  # noqa: F401
from test_join_metadata_state import MARKER
from test_multikey_join import assert_table

import rastropy.table as fast


class LifetimeProbe:
    def __init__(self, phase, state, events, fail=False):
        self.phase, self.state, self.events, self.fail = phase, state, events, fail

    def __deepcopy__(self, memo):
        alive = tuple(ref() is not None for ref in self.state["refs"])
        self.events.append((self.phase, alive))
        if self.fail:
            raise RuntimeError("injected payload metadata failure")
        return {"phase": self.phase, "alive": alive}


class PersistentLifetimeProbe(LifetimeProbe):
    def __deepcopy__(self, memo):
        alive = tuple(ref() is not None for ref in self.state["refs"])
        self.events.append((self.phase, alive))
        if self.fail and alive == (False, False):
            raise RuntimeError("injected output-sort metadata failure")
        return self


def fixture(duplicates, state, fail=False):
    lkeys = [1, 1, 2, 3] if duplicates else [0, 1, 2, 3]
    rkeys = [1, 2, 2, 4] if duplicates else [1, 2, 3, 4]
    left = reference.Table({"left_id": lkeys, "signal": np.arange(4, dtype=np.float32)})
    right = reference.Table({"right_id": rkeys, "error": np.ones(4, dtype=np.float32)})
    events = []
    left["signal"].meta["lifetime"] = LifetimeProbe("payload", state, events, fail)
    left.meta["lifetime"] = LifetimeProbe("table", state, events)
    return left, right, events


def helper_spy(monkeypatch, state):
    original = operations._join_keys_left_right

    def prepare(*args, **kwargs):
        left, right, names = original(*args, **kwargs)
        state["calls"] += 1
        state["refs"] = [weakref.ref(left), weakref.ref(right)]
        return left, right, names

    monkeypatch.setattr(operations, "_join_keys_left_right", prepare)


@pytest.mark.parametrize("duplicates", [False, True])
@pytest.mark.parametrize(
    "mode,keep",
    [
        ("inner", False),
        ("outer", False),
        ("left", False),
        ("right", False),
        ("inner", True),
        ("left", True),
        ("right", True),
    ],
)
def test_reference_retains_only_right_fake_through_payload_copy(
    monkeypatch, duplicates, mode, keep
):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    state = {"refs": [], "calls": 0}
    helper_spy(monkeypatch, state)
    observations = []
    for function in (reference.join, fast.join):
        state.update(refs=[], calls=0)
        left, right, events = fixture(duplicates, state)
        output = function(
            left, right, keys_left="left_id", keys_right="right_id", join_type=mode, keep_order=keep
        )
        assert state["calls"] == 1
        assert events and all(
            alive == (False, True) for phase, alive in events if phase == "payload"
        )
        assert all(alive == (False, False) for phase, alive in events if phase == "table")
        assert tuple(ref() is not None for ref in state["refs"]) == (False, False)
        assert MARKER not in left.colnames + right.colnames
        observations.append((output, events))
    assert_table(observations[1][0], observations[0][0])
    assert observations[1][1] == observations[0][1]


def test_constructor_failure_retains_right_fake_in_traceback(monkeypatch):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    state = {"refs": [], "calls": 0}
    helper_spy(monkeypatch, state)
    results = []
    for function in (reference.join, fast.join):
        state.update(refs=[], calls=0)
        left, right, events = fixture(False, state, fail=True)
        with pytest.raises(RuntimeError, match="injected payload metadata failure") as caught:
            function(left, right, keys_left="left_id", keys_right="right_id", keep_order=True)
        assert state["calls"] == 1
        assert MARKER not in left.colnames + right.colnames
        assert tuple(ref() is not None for ref in state["refs"]) == (False, True)
        results.append((type(caught.value), str(caught.value), list(events)))
        # This assertion concerns the live exception's frame. Clear it before
        # the next variant; do not count retained debugger frames as leakage.
        caught.value.__traceback__ = None
        del caught
    assert results[1] == results[0]


@pytest.mark.parametrize("mode", ["inner", "right"])
@pytest.mark.parametrize("fail_sort", [False, True])
def test_output_sort_copies_metadata_after_right_fake_drops(monkeypatch, mode, fail_sort):
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)
    state = {"refs": [], "calls": 0}
    helper_spy(monkeypatch, state)
    observations = []
    for function in (reference.join, fast.join):
        state.update(refs=[], calls=0)
        left, right, events = fixture(False, state)
        probe = PersistentLifetimeProbe("persistent", state, events, fail_sort)
        left["signal"].meta["persistent"] = probe
        try:
            output = function(
                left,
                right,
                keys_left="left_id",
                keys_right="right_id",
                join_type=mode,
                keep_order=True,
            )
        except Exception as error:
            assert fail_sort
            assert tuple(ref() is not None for ref in state["refs"]) == (False, False)
            failure = (type(error), str(error))
        else:
            assert not fail_sort
            assert output["signal"].meta["persistent"] is probe
            failure = None
        persistent = [alive for phase, alive in events if phase == "persistent"]
        assert (False, True) in persistent and (False, False) in persistent
        assert state["calls"] == 1
        assert MARKER not in left.colnames + right.colnames
        observations.append((failure, list(events)))
    assert observations[1] == observations[0]


@pytest.mark.parametrize("paired", [False, True])
def test_mask_value_fault_preserves_reference_error_cause_and_cleanup(monkeypatch, paired):
    """Explicit fault injection; not general global-monkeypatch equivalence."""
    monkeypatch.setattr(fast, "_MIN_JOIN_ROWS", 1)

    def fail_mask_value(self):
        raise RuntimeError("injected masking-value failure")

    monkeypatch.setattr(MaskedColumnInfo, "mask_val", property(fail_mask_value))
    errors = []
    for function in (reference.join, fast.join):
        left = reference.Table({"id": [0, 1], "signal": [1.0, 2.0]})
        right = reference.Table({"id": [1, 2], "error": [3.0, 4.0]})
        options = {"keys_left": "id", "keys_right": "id"} if paired else {"keys": "id"}
        with pytest.raises(NotImplementedError) as caught:
            function(left, right, join_type="left", keep_order=True, **options)
        cause = caught.value.__cause__
        errors.append((type(caught.value), str(caught.value), type(cause), str(cause)))
        assert MARKER not in left.colnames + right.colnames
    assert errors[1] == errors[0]
    assert errors[0][2:] == (RuntimeError, "injected masking-value failure")
