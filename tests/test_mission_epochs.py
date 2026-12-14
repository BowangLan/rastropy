"""Mission epoch and index parity in the optional Lightkurve profile."""

import importlib.util
import types

import astropy.time.formats as formats
import numpy as np
import pytest
from astropy.table import Table
from astropy.time import Time

from rastropy import _index_scope as index
from rastropy import _mission_epochs as epochs
from rastropy import accelerate_indexed_slicing

if importlib.util.find_spec("lightkurve") is None:
    pytest.skip("requires the Lightkurve integration profile", allow_module_level=True)

lightkurve = importlib.import_module("lightkurve")
mission = importlib.import_module("lightkurve.time")


def proof():
    value = epochs._lightkurve_epoch_formats()
    assert value is not None, "genuine released mission certificate must not silently skip"
    assert epochs._validated_lightkurve_formats(value) == (mission.TimeBKJD, mission.TimeBTJD)
    return value


def fixture(fmt):
    times = Time(2454833.0, np.arange(512, dtype=np.float64) * 2**-36, format="jd", scale="tdb")
    times.format = fmt
    table = Table({"time": times, "value": np.arange(512, dtype=np.float64)})
    table.add_index("time")
    return table


def table_sig(table):
    time = table["time"]
    sliced = table.indices[0]
    engine = sliced.data
    key = engine.data[engine.data.colnames[0]]
    return {
        "class": type(table),
        "columns": list(table.colnames),
        "meta": dict(table.meta),
        "time": (type(time), time.format, time.scale, time.jd1.tobytes(), time.jd2.tobytes()),
        "values": (table["value"].dtype.str, table["value"].tobytes()),
        "index_classes": (type(sliced), type(sliced.index), type(engine)),
        "index_rows": (
            np.asarray(engine.row_index).dtype.str,
            np.asarray(engine.row_index).tobytes(),
        ),
        "index_time": (key.format, key.scale, key.jd1.tobytes(), key.jd2.tobytes()),
    }


def gather_outcome(table, gather):
    try:
        return "ok", table_sig(table[gather])
    except Exception as error:
        return "error", type(error), str(error)


def test_genuine_functions_and_proof_are_present_no_stale_binary_skip():
    assert lightkurve.__version__ == "2.6.0"
    assert type(index._NATIVE.index_dense_relabel) is types.BuiltinFunctionType
    assert index._SOURCE_OK and epochs._validated_lightkurve_formats(proof()) is not None


def test_factory_does_not_evaluate_or_warm_epoch_property():
    descriptor = vars(formats.TimeFromEpoch)["_epoch"]
    cache = vars(descriptor)["_cache"]
    before = {key: id(value) for key, value in cache.items()}
    formats_before = dict(Time.FORMATS)
    value = proof()
    assert epochs._validated_lightkurve_formats(value) is not None
    assert before == {key: id(value) for key, value in cache.items()}
    assert all(Time.FORMATS[key] is item for key, item in formats_before.items())
    assert set(Time.FORMATS) == set(formats_before)


@pytest.mark.parametrize("fmt", ["bkjd", "btjd"])
def test_private_certified_index_gather_matches_original_full_precision_and_queries(fmt):
    reference, candidate = fixture(fmt), fixture(fmt)
    before = table_sig(candidate)
    gather = np.arange(511, 40, -1, dtype=np.intp)
    expected = reference[gather]
    with index.IndexRelabelScope(_epoch_proof=proof()) as scope:
        assert scope.installed
        actual = candidate[gather]
    assert scope.counts["accepted"] == scope.counts["native_attempts"] == 1
    assert scope.restored and not scope.active and scope.issues == []
    assert table_sig(actual) == table_sig(expected)
    assert table_sig(candidate) == before
    assert table_sig(actual.iloc[:]) == table_sig(expected.iloc[:])
    needle = actual["time"][17]
    assert (
        np.asarray(actual.loc_indices[needle]).tobytes()
        == np.asarray(expected.loc_indices[needle]).tobytes()
    )


@pytest.mark.parametrize("fmt", ["bkjd", "btjd"])
@pytest.mark.parametrize("available", [True, False])
def test_public_scope_requires_loaded_verified_mission_format(fmt, available, monkeypatch):
    reference, candidate = fixture(fmt), fixture(fmt)
    before = table_sig(candidate)
    gather = np.arange(511, 40, -1, dtype=np.intp)
    expected = reference[gather]
    if not available:
        monkeypatch.delitem(__import__("sys").modules, "lightkurve.time")
    with accelerate_indexed_slicing() as scope:
        actual = candidate[gather]
    assert scope.counts["accepted"] == scope.counts["native_attempts"] == int(available)
    assert sum(scope.fallbacks.values()) == int(not available)
    assert scope.restored and not scope.active and not scope.issues
    if not available:
        assert "lightkurve.time" not in __import__("sys").modules
    assert table_sig(actual) == table_sig(expected)
    assert table_sig(candidate) == before
    assert table_sig(actual.iloc[:]) == table_sig(expected.iloc[:])


def test_ordinary_jd_default_still_accepts_even_with_mission_registry_drift(monkeypatch):
    candidate = fixture("jd")
    monkeypatch.setitem(Time.FORMATS, "bkjd", object())
    with index.accelerate_index_relabeling() as scope:
        candidate[np.arange(512, dtype=np.intp)]
    assert scope.counts["accepted"] == 1


def test_proof_is_identity_issued_and_does_not_coerce_foreign_objects():
    value = proof()
    with pytest.raises(TypeError):
        type(value)()
    forged = object.__new__(type(value))
    assert epochs._validated_lightkurve_formats(forged) is None

    class Hook:
        def __getattribute__(self, name):
            raise AssertionError("foreign proof property must never be inspected")

    foreign = Hook()
    assert epochs._validated_lightkurve_formats(foreign) is None
    with index.IndexRelabelScope(_epoch_proof=foreign) as scope:
        assert not scope.installed
    assert scope.restored


def test_missing_optional_module_never_imports_it(monkeypatch):
    monkeypatch.delitem(__import__("sys").modules, "lightkurve.time")
    assert epochs._lightkurve_epoch_formats() is None
    assert "lightkurve.time" not in __import__("sys").modules


def test_live_source_hash_mismatch_declines_existing_and_new_proofs(tmp_path, monkeypatch):
    value = proof()
    changed = tmp_path / "time.py"
    changed.write_text("class TimeBKJD: pass\n")
    monkeypatch.setattr(mission, "__file__", str(changed))
    assert epochs._validated_lightkurve_formats(value) is None
    assert epochs._lightkurve_epoch_formats() is None


def test_replaced_validator_is_never_invoked_by_index_guard(monkeypatch):
    value, calls = proof(), []

    def replacement(*args):
        calls.append(args)
        raise AssertionError("replaced validator cannot run")

    monkeypatch.setattr(epochs, "_validated_lightkurve_formats", replacement)
    with index.IndexRelabelScope(_epoch_proof=value) as scope:
        assert not scope.installed
    assert calls == []


@pytest.mark.parametrize(
    "drift", ["field", "descriptor", "registry", "module", "version", "base_code"]
)
def test_live_drift_invalidates_existing_capability_before_properties(monkeypatch, drift):
    value = proof()
    candidate, reference = fixture("bkjd"), fixture("bkjd")
    gather = np.arange(512, dtype=np.intp)
    expected = reference[gather]
    calls = []

    class Hook:
        def __eq__(self, other):
            calls.append("eq")
            raise AssertionError("certificate must not coerce drift")

        def __get__(self, instance, owner):
            calls.append("get")
            raise AssertionError("certificate must not invoke descriptor drift")

    if drift == "field":
        monkeypatch.setattr(mission.TimeBKJD, "epoch_val", Hook())
    elif drift == "descriptor":
        monkeypatch.setattr(mission.TimeBKJD, "epoch", Hook(), raising=False)
    elif drift == "registry":
        monkeypatch.setitem(Time.FORMATS, "bkjd", Hook())
    elif drift == "module":
        monkeypatch.setattr(mission, "TimeBKJD", object())
    elif drift == "version":
        monkeypatch.setattr(lightkurve, "__version__", Hook())
    else:

        class Alternate:
            def to_value(self, parent=None, **kwargs):
                return super().to_value(parent=parent, **kwargs)

        monkeypatch.setattr(formats.TimeFromEpoch.to_value, "__code__", Alternate.to_value.__code__)
    assert epochs._validated_lightkurve_formats(value) is None
    with index.IndexRelabelScope(_epoch_proof=value) as scope:
        assert not scope.installed
    assert scope.counts.get("native_attempts", 0) == 0 and calls == []
    expected_drift = gather_outcome(reference, gather)
    expected_calls = list(calls)
    calls.clear()
    with index.IndexRelabelScope(_epoch_proof=value) as passive:
        actual_drift = gather_outcome(candidate, gather)
    assert not passive.installed and passive.counts.get("native_attempts", 0) == 0
    assert actual_drift == expected_drift and calls == expected_calls
    monkeypatch.undo()
    with index.IndexRelabelScope(_epoch_proof=value) as scope:
        actual = candidate[gather]
    assert scope.counts["accepted"] == 1 and table_sig(actual) == table_sig(expected)


@pytest.mark.parametrize("field", ["_jd1", "_scale", "to_value"])
def test_instance_shadow_or_nonscalar_callback_is_rejected_without_invocation(field):
    value = proof()
    candidate = fixture("bkjd")
    sliced = candidate.indices[0]
    time = sliced.data.data["time"]
    format_value = vars(time)["_time"]
    calls = []

    class Hook:
        def __getattribute__(self, name):
            calls.append(name)
            raise AssertionError("format shadow must not run")

    vars(format_value)[field] = Hook()
    assert index._domain(sliced, np.arange(512, dtype=np.intp), _epoch_proof=value) is None
    assert calls == []


def test_cached_authentication_rechecks_frontend_Time_binding(monkeypatch):
    import astropy.time as frontend

    value = proof()
    monkeypatch.setattr(frontend, "Time", object())
    assert epochs._validated_lightkurve_formats(value) is None
    assert epochs._lightkurve_epoch_formats() is None


def test_inherited_format_local_monitoring_invalidates_cached_proof():
    import sys

    from astropy.time.formats import TimeFromEpoch

    if not hasattr(sys, "monitoring"):
        pytest.skip("CPython monitoring requires Python 3.12+")
    value = proof()
    tool = next((i for i in range(6) if sys.monitoring.get_tool(i) is None), None)
    if tool is None:
        pytest.skip("no free CPython monitoring tool")
    code = TimeFromEpoch.set_jds.__code__
    sys.monitoring.use_tool_id(tool, "rastropy-mission-inherited-monitor")
    try:
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.LINE)
        assert epochs._validated_lightkurve_formats(value) is None
        assert epochs._lightkurve_epoch_formats() is None
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.free_tool_id(tool)
    assert epochs._validated_lightkurve_formats(value) is not None
