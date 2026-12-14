"""Source-prepared actual callback-order regressions; Root owns execution."""

import numpy as np
import pytest
from astropy.table import Column, Table
from astropy.table.sorted_array import SortedArray
from astropy.time import Time

import rastropy._index_scope as p


def owner(time=False):
    key = (
        Time(np.full(512, 2451545.0), np.arange(512) * 2**-40, format="jd", scale="tdb")
        if time
        else np.arange(512)
    )
    table = Table({"key": key})
    table.add_index("key", engine=SortedArray)
    return table, table.indices[0]


def state(sliced):
    engine = sliced.data
    key = engine.data["key"]
    values = (
        (key.jd1.dtype.str, key.jd1.tobytes(), key.jd2.dtype.str, key.jd2.tobytes())
        if isinstance(key, Time)
        else (key.dtype.str, key.tobytes())
    )
    return (
        type(sliced),
        type(sliced.index),
        type(engine),
        values,
        engine.row_index.dtype.str,
        engine.row_index.tobytes(),
    )


def reverse_labels(engine):
    # Use plain ndarray, avoiding recursive Column finalization in the callback.
    engine.row_index = np.ndarray.view(engine.row_index, type=np.ndarray)[::-1].copy()


def test_table_instance_new_from_slice_callback_uses_complete_original_mapping_order():
    _, ref = owner()
    _, actual = owner()
    events = []
    for label, sliced in (("reference", ref), ("actual", actual)):
        engine, data = sliced.data, sliced.data.data

        def callback(mask, engine=engine, data=data, label=label):
            events.append(label)
            reverse_labels(engine)
            return Table._new_from_slice(data, mask)

        data._new_from_slice = callback
    gather = np.arange(512, dtype=np.intp)
    p._EXPECTED_ORIGINAL(ref, gather)
    with p.accelerate_index_relabeling() as scope:
        assert actual.replace_rows(gather) is None
    assert events == ["reference", "actual"]
    assert state(actual) == state(ref)
    assert scope.counts["native_attempts"] == scope.counts["accepted"] == 0
    assert np.array_equal(actual.data.row_index, gather[::-1])


def test_Time_instance_apply_callback_declines_before_precomputed_rows():
    _, ref = owner(time=True)
    _, actual = owner(time=True)
    events = []
    genuine = Time._apply
    for label, sliced in (("reference", ref), ("actual", actual)):
        engine, key = sliced.data, sliced.data.data["key"]

        def callback(method, *args, engine=engine, key=key, label=label, **kwargs):
            events.append(label)
            reverse_labels(engine)
            return genuine(key, method, *args, **kwargs)

        key._apply = callback
    gather = np.arange(512, dtype=np.intp)
    p._EXPECTED_ORIGINAL(ref, gather)
    expected_events = list(events)
    events.clear()
    with p.accelerate_index_relabeling() as scope:
        actual.replace_rows(gather)
    assert events == ["actual"] * len(expected_events) and expected_events
    assert state(actual) == state(ref)
    assert scope.counts["native_attempts"] == scope.counts["accepted"] == 0


@pytest.mark.parametrize("target", ["Column", "Time"])
def test_live_slicing_method_rebinding_runs_original_callback_sequence(monkeypatch, target):
    _, ref = owner(time=target == "Time")
    _, actual = owner(time=target == "Time")
    originals = {Column: Column.__array_finalize__, Time: Time._apply}
    cls, method = (Column, "__array_finalize__") if target == "Column" else (Time, "_apply")
    events = []

    def callback(self, *args, **kwargs):
        events.append(target)
        return originals[cls](self, *args, **kwargs)

    gather = np.arange(512, dtype=np.intp)
    with p.accelerate_index_relabeling() as scope:
        monkeypatch.setattr(cls, method, callback)
        p._EXPECTED_ORIGINAL(ref, gather)
        expected_events = list(events)
        events.clear()
        actual.replace_rows(gather)
    assert events == expected_events and events
    assert state(actual) == state(ref)
    assert scope.counts["native_attempts"] == scope.counts["accepted"] == 0


def test_registered_format_rebinding_declines_before_keydata_constructor_callback(monkeypatch):
    from astropy.time.formats import TimeJD

    _, ref = owner(time=True)
    _, actual = owner(time=True)
    events, active = [], [None]

    class CallbackJD(TimeJD):
        name = "__rastropy201_review_format__"

        def __init__(self, *args, **kwargs):
            if active[0] is not None:
                events.append("format")
                reverse_labels(active[0])
            super().__init__(*args, **kwargs)

    try:
        monkeypatch.setitem(Time.FORMATS, "jd", CallbackJD)
        gather = np.arange(512, dtype=np.intp)
        active[0] = ref.data
        p._EXPECTED_ORIGINAL(ref, gather)
        expected_events = list(events)
        events.clear()
        active[0] = actual.data
        with p.accelerate_index_relabeling() as scope:
            actual.replace_rows(gather)
        active[0] = None
        assert events == expected_events and events
        assert state(actual) == state(ref)
        assert scope.counts["native_attempts"] == scope.counts["accepted"] == 0
    finally:
        active[0] = None
        Time.FORMATS.pop(CallbackJD.name, None)
