"""Prepared source: cache source knowledge without retaining owners or data."""

import gc
import sys
import types
import weakref
from collections import Counter

import numpy as np
import pytest
from astropy import units as u
from astropy.time import Time
from astropy.timeseries import TimeSeries, aggregate_downsample, downsample

from rastropy import _binning_pipeline as p
from rastropy import _timeseries_gap_entry as gap


def fixture():
    result = TimeSeries(time=Time(2451545.0, np.arange(512) / 86400.0, format="jd", scale="tdb"))
    result["flux"] = np.arange(512, dtype=np.float64) % 17 * u.electron / u.s
    result["quality"] = np.arange(512, dtype=np.int32) % 3
    return result


def payload(table):
    result = []
    for name in table.colnames:
        value = table[name]
        if isinstance(value, Time):
            body = (value.jd1.tobytes(), value.jd2.tobytes(), value.format, value.scale)
        else:
            array = np.asarray(value)
            body = (
                array.dtype.str,
                array.shape,
                array.tobytes(),
                str(getattr(value, "unit", None)),
            )
        result.append((name, type(value), body))
    return type(table), result


def test_cold_build_then_warm_factory_elides_constructor_and_compilation(monkeypatch):
    monkeypatch.setattr(p, "_PREPARATION_CACHE", None)
    calls = Counter()
    targets = {
        gap.GapEntry.__init__.__code__: "GapEntry.__init__",
        p._compile_template.__code__: "template",
    }

    def observer(frame, event, arg):
        if event == "call" and frame.f_code in targets:
            calls[targets[frame.f_code]] += 1

    incoming = sys.getprofile()
    try:
        sys.setprofile(observer)
        cold = p.accelerate_binning_pipeline()
        cold_calls = dict(calls)
        calls.clear()
        warm = p.accelerate_binning_pipeline()
    finally:
        sys.setprofile(incoming)
    assert cold.unsupported_reason is warm.unsupported_reason is None
    assert cold_calls == {"GapEntry.__init__": 1, "template": 1}
    assert calls == {}
    assert not cold.preparation_cache_hit and warm.preparation_cache_hit
    assert cold.entry is warm.entry is p._PREPARATION_CACHE["anchor"]
    assert cold.installed_code is not warm.installed_code
    assert cold.helper is not warm.helper
    assert cold.helper in cold.installed_code.co_consts
    assert warm.helper not in cold.installed_code.co_consts
    table = fixture()
    expected = aggregate_downsample(table, time_bin_size=8 * u.s)
    with warm:
        assert warm.installed
        actual = aggregate_downsample(table, time_bin_size=8 * u.s)
    assert payload(actual) == payload(expected)


def test_cache_holds_sentinel_template_not_owner_helper_or_user_data(monkeypatch):
    monkeypatch.setattr(p, "_PREPARATION_CACHE", None)
    owner = p.accelerate_binning_pipeline()
    packet = p._PREPARATION_CACHE
    assert type(packet) is types.MappingProxyType
    assert type(packet["anchor"].bindings) is types.MappingProxyType
    assert "last" not in vars(packet["anchor"])
    template = packet["template"]
    assert template.co_consts[packet["position"]] == p.SENTINEL
    assert not any(type(value) is types.FunctionType for value in template.co_consts)
    with pytest.raises(TypeError):
        packet["proof"] = ()
    with pytest.raises(TypeError):
        packet["anchor"].bindings["np"] = None
    helper_code = owner.installed_code
    table = fixture()
    table_reference = weakref.ref(table)
    with owner:
        aggregate_downsample(table, time_bin_size=8 * u.s)
    reference = weakref.ref(owner)
    del owner, table
    gc.collect()
    assert reference() is None and table_reference() is None
    # An externally retained installed code keeps only the weak-owner helper.
    helper = next(value for value in helper_code.co_consts if type(value) is types.FunctionType)
    assert any(
        type(c.cell_contents) is weakref.ReferenceType and c.cell_contents() is None
        for c in helper.__closure__
    )
    assert p._PREPARATION_CACHE is packet and packet["template"] is template


@pytest.mark.parametrize(
    "drift", ["source_path", "function_binding", "function_code", "defaults", "anchor"]
)
def test_warm_cache_declines_changed_source_or_bindings_before_candidate_work(
    drift, monkeypatch, tmp_path
):
    monkeypatch.setattr(p, "_PREPARATION_CACHE", None)
    cold = p.accelerate_binning_pipeline()
    packet = cold.preparation
    calls = []

    def forbidden(*args, **kwargs):
        calls.append(1)
        raise AssertionError("changed cached anchor must never execute")

    if drift == "source_path":
        path = tmp_path / "changed-downsample.py"
        path.write_text("# changed source\n")
        monkeypatch.setattr(downsample, "__file__", str(path))
    elif drift == "function_binding":
        monkeypatch.setattr(downsample, "_to_relative_longdouble", forbidden)
    elif drift == "function_code":

        def different(*args, **kwargs):
            raise AssertionError("changed source helper must not execute")

        monkeypatch.setattr(downsample._to_relative_longdouble, "__code__", different.__code__)
    elif drift == "defaults":
        monkeypatch.setattr(
            aggregate_downsample,
            "__kwdefaults__",
            dict(aggregate_downsample.__kwdefaults__, aggregate_func=np.nanmean),
        )
    else:
        monkeypatch.setattr(packet["anchor"], "native_fn", forbidden)
    owner = p.accelerate_binning_pipeline()
    with owner:
        assert not owner.installed
        assert owner.unsupported_reason
    assert calls == [] and owner.snapshot()["records"] == []
    assert p._PREPARATION_CACHE is packet


def test_cold_class_code_drift_declines_before_modified_constructor(monkeypatch):
    monkeypatch.setattr(p, "_PREPARATION_CACHE", None)
    calls = []

    def replacement(*args, **kwargs):
        calls.append(1)
        raise AssertionError("modified constructor must not execute")

    monkeypatch.setattr(gap.GapEntry, "__init__", replacement)
    with p.accelerate_binning_pipeline() as owner:
        assert not owner.installed and owner.unsupported_reason
    assert calls == [] and p._PREPARATION_CACHE is None


def test_live_drift_after_cached_construction_uses_same_workpoint_literal(monkeypatch):
    monkeypatch.setattr(p, "_PREPARATION_CACHE", None)
    first = p.accelerate_binning_pipeline()
    second = p.accelerate_binning_pipeline()
    assert second.preparation_cache_hit and first.entry is second.entry
    table = fixture()
    expected = aggregate_downsample(table, time_bin_size=8 * u.s)
    with second:
        # Method replacement occurs after ownership entry; it must not be invoked.
        def forbidden(*args, **kwargs):
            raise AssertionError("cached class code drift must be rejected")

        monkeypatch.setattr(gap.GapEntry, "_gap", forbidden)
        actual = aggregate_downsample(table, time_bin_size=8 * u.s)
    assert payload(actual) == payload(expected)
    row = second.snapshot()["records"][0]
    assert row["counts"] == {} and row["fallbacks"]["callback_or_runtime_policy"] == 1


def test_warm_code_constant_foreign_frame_finishes_after_owner_collection(monkeypatch):
    import threading

    monkeypatch.setattr(p, "_PREPARATION_CACHE", None)
    cold = p.accelerate_binning_pipeline()
    owner = p.accelerate_binning_pipeline()
    assert owner.preparation_cache_hit and owner.entry is cold.entry
    table = fixture()
    expected = aggregate_downsample(table, time_bin_size=8 * u.s)
    entered, release = threading.Event(), threading.Event()
    genuine = downsample._to_relative_longdouble
    outputs, errors = [], []

    def blocked(*args, **kwargs):
        if not entered.is_set():
            entered.set()
            assert release.wait(10)
        return genuine(*args, **kwargs)

    def run():
        try:
            outputs.append(aggregate_downsample(table, time_bin_size=8 * u.s))
        except BaseException as error:
            errors.append(error)

    base = aggregate_downsample.__code__
    with owner:
        monkeypatch.setattr(downsample, "_to_relative_longdouble", blocked)
        thread = threading.Thread(target=run)
        thread.start()
        assert entered.wait(10)
    assert aggregate_downsample.__code__ is base
    reference = weakref.ref(owner)
    del owner
    gc.collect()
    assert reference() is None
    release.set()
    thread.join(10)
    assert not thread.is_alive() and errors == []
    assert payload(outputs[0]) == payload(expected)
    template = p._PREPARATION_CACHE["template"]
    assert template.co_consts[p._PREPARATION_CACHE["position"]] == p.SENTINEL
