"""Prepared202 same-Function alias, ownership and literal-workpoint obligations."""

import contextvars
import gc
import threading
import weakref

import numpy as np
import pytest
from astropy import units as u
from astropy.time import Time
from astropy.timeseries import TimeSeries, aggregate_downsample, downsample

# Bind the genuine alias BEFORE loading the candidate owner.
HELD = aggregate_downsample
from rastropy import _binning_pipeline as p  # noqa: E402


def fixture():
    table = TimeSeries(time=Time(2451545.0, np.arange(512) / 86400.0, format="jd", scale="tdb"))
    table["flux"] = (np.arange(512, dtype=np.float64) % 17) * u.electron / u.s
    table["quality"] = np.arange(512, dtype=np.int32) % 3
    return table


def signature(table):
    result = []
    for name in table.colnames:
        value = table[name]
        if isinstance(value, Time):
            data = (value.jd1.tobytes(), value.jd2.tobytes(), value.format, value.scale)
        else:
            array = np.asarray(value)
            data = (
                array.dtype.str,
                array.shape,
                array.tobytes(),
                str(getattr(value, "unit", None)),
            )
            if hasattr(value, "mask"):
                data += (np.asarray(value.mask).tobytes(),)
        result.append((name, type(value), data))
    return type(table), result


def test_same_prebound_function_identity_code_restore_and_default_reducer():
    table = fixture()
    code, defaults, kwdefaults, namespace = (
        HELD.__code__,
        HELD.__defaults__,
        HELD.__kwdefaults__,
        HELD.__globals__,
    )
    expected = HELD(table, time_bin_size=8 * u.s)
    with p.accelerate_binning_pipeline() as owner:
        assert HELD is downsample.aggregate_downsample
        assert HELD.__code__ is not code
        assert HELD.__defaults__ is defaults and HELD.__kwdefaults__ is kwdefaults
        assert HELD.__globals__ is namespace and p.LOCAL not in namespace
        actual = HELD(table, time_bin_size=8 * u.s)
    assert (
        HELD.__code__ is code
        and HELD.__defaults__ is defaults
        and HELD.__kwdefaults__ is kwdefaults
    )
    assert HELD.__globals__ is namespace and p.LOCAL not in namespace
    assert signature(actual) == signature(expected)
    snapshot = owner.snapshot()
    assert snapshot["counts"]["reached_workpoints"] == 1
    assert snapshot["records"][0]["reducer"] == "original_nanmean_reduceat"
    assert snapshot["reduction_scope_installed_by_this_owner"] is True
    assert snapshot["reduction_counts_delta"]["default_mean_accepted"] == 1
    assert snapshot["restored"] and not snapshot["active"]


def test_unknown_callback_uses_literal_gap_before_runtime_queries(monkeypatch):
    table = fixture()
    calls = []

    def reducer(part):
        calls.append(np.asarray(part).tobytes())
        return np.nanmean(part)

    expected = HELD(table, time_bin_size=8 * u.s, aggregate_func=reducer)
    expected_calls = list(calls)
    calls.clear()
    with p.accelerate_binning_pipeline() as owner:

        def forbidden(*args, **kwargs):
            raise AssertionError("unknown callback must choose literal gap before runtime queries")

        monkeypatch.setattr(owner, "_source_guard", forbidden)
        actual = HELD(table, time_bin_size=8 * u.s, aggregate_func=reducer)
    assert signature(actual) == signature(expected) and calls == expected_calls
    record = owner.snapshot()["records"][0]
    assert record["reducer"] == "unrecognized_callable"
    assert record["fallbacks"]["callback_or_runtime_policy"] == 1


def test_foreign_empty_context_forwards_literal_before_any_guard(monkeypatch):
    table = fixture()
    expected = HELD(table, time_bin_size=8 * u.s)
    with p.accelerate_binning_pipeline() as owner:

        def forbidden(*args, **kwargs):
            raise AssertionError("foreign context must not query runtime/native")

        monkeypatch.setattr(owner, "_source_guard", forbidden)
        actual = contextvars.Context().run(HELD, table, time_bin_size=8 * u.s)
    assert signature(actual) == signature(expected)
    assert owner.snapshot()["records"] == []


def test_foreign_frame_reaches_gap_after_exit_without_global_helper_or_owner(monkeypatch):
    table = fixture()
    expected = HELD(table, time_bin_size=8 * u.s)
    entered, release = threading.Event(), threading.Event()
    genuine = downsample._to_relative_longdouble
    outputs, errors = [], []

    def blocked(*args, **kwargs):
        if not entered.is_set():
            entered.set()
            assert release.wait(10), "Root-controlled test timed out waiting for release"
        return genuine(*args, **kwargs)

    def run():
        try:
            outputs.append(HELD(table, time_bin_size=8 * u.s))
        except BaseException as error:
            errors.append(error)

    owner = p.accelerate_binning_pipeline()
    before = HELD.__code__
    with owner:
        monkeypatch.setattr(downsample, "_to_relative_longdouble", blocked)
        thread = threading.Thread(target=run)
        thread.start()
        assert entered.wait(10)
    assert HELD.__code__ is before and owner.restored
    owner_reference = weakref.ref(owner)
    del owner
    gc.collect()
    assert owner_reference() is None
    release.set()
    thread.join(10)
    assert not thread.is_alive() and not errors
    assert signature(outputs[0]) == signature(expected)


def test_lifecycle_nested_context_exception_and_code_drift_restore():
    before = HELD.__code__
    owner = p.accelerate_binning_pipeline()
    with owner:
        with pytest.raises(p.ScopeError):
            p.accelerate_binning_pipeline()
        with pytest.raises(p.ScopeError):
            contextvars.copy_context().run(owner.__exit__, None, None, None)
    assert HELD.__code__ is before
    with pytest.raises(p.ScopeError):
        owner.__enter__()
    with pytest.raises(ValueError):
        with p.accelerate_binning_pipeline():
            raise ValueError("body")
    assert HELD.__code__ is before
    foreign_code = before.replace(co_name="foreign_owned_code")
    drift_owner = p.accelerate_binning_pipeline()
    try:
        with pytest.raises(p.ScopeError, match="foreign code preserved"):
            with drift_owner:
                HELD.__code__ = foreign_code
        assert HELD.__code__ is foreign_code and not drift_owner.restored
        with pytest.raises(ValueError, match="body preserved"):
            with p.accelerate_binning_pipeline() as passive:
                assert not passive.installed
                raise ValueError("body preserved")
    finally:
        HELD.__code__ = before


def test_source_binding_drift_rejects_native_gap_without_restarting_prior_work(monkeypatch):
    table = fixture()
    calls = []
    genuine = downsample._to_relative_longdouble

    def counted(*args, **kwargs):
        calls.append(1)
        return genuine(*args, **kwargs)

    with p.accelerate_binning_pipeline() as owner:
        monkeypatch.setattr(downsample, "_to_relative_longdouble", counted)
        result = HELD(table, time_bin_size=8 * u.s)
    assert len(calls) == 3 and len(result) > 0
    record = owner.snapshot()["records"][0]
    assert record["fallbacks"]["callback_or_runtime_policy"] == 1
    assert record["counts"] == {}


@pytest.mark.parametrize("policy", ["disable", "backend", "seterr", "source", "numpy_binding"])
def test_unsupported_entry_is_passive_and_preserves_original_calls(policy, monkeypatch):
    from contextlib import nullcontext

    from rastropy import use_backend

    table = fixture()
    expected = HELD(table, time_bin_size=8 * u.s)
    owner = p.accelerate_binning_pipeline()
    code = HELD.__code__
    context = nullcontext()
    if policy == "disable":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    elif policy == "backend":
        context = use_backend("astropy")
    elif policy == "seterr":
        context = np.errstate(invalid="raise")
    elif policy == "source":
        monkeypatch.setattr(owner.reduction_module, "_SOURCE_OK", False)
    else:
        monkeypatch.setattr(np, "nanmedian", object())
    with context, owner:
        assert not owner.installed and HELD.__code__ is code
        actual = HELD(table, time_bin_size=8 * u.s)
    assert signature(actual) == signature(expected)
    assert owner.snapshot()["records"] == [] and owner.restored


def test_construct_on_unsupported_original_source_enters_passive(monkeypatch):
    genuine = HELD.__code__
    monkeypatch.setattr(HELD, "__code__", genuine.replace(co_name="unsupported"))
    with p.accelerate_binning_pipeline() as owner:
        assert not owner.installed and owner.unsupported_reason
        assert HELD.__code__ is not genuine
    assert owner.restored


def test_subclass_rejected_and_reload_does_not_replace_lifecycle_globals():
    import importlib

    class CustomOwner(p.BinningPipelineScope):
        pass

    with pytest.raises(p.ScopeError, match="exact pipeline"):
        CustomOwner()
    lock, context = p._LOCK, p._CONTEXT
    with pytest.raises(RuntimeError, match="cannot be reloaded"):
        importlib.reload(p)
    assert p._LOCK is lock and p._CONTEXT is context


def test_own_class_method_binding_drift_enters_passive_without_callback(monkeypatch):
    def callback(*args):
        raise AssertionError("replaced private method must not execute")

    monkeypatch.setattr(p.BinningPipelineScope, "_source_guard_impl", callback)
    with p.accelerate_binning_pipeline() as owner:
        assert not owner.installed
        assert owner.unsupported_reason


def test_owned_code_drift_preserves_original_body_exception():
    before = HELD.__code__
    foreign_code = before.replace(co_name="foreign_with_body_error")
    owner = p.accelerate_binning_pipeline()
    try:
        with pytest.raises(ValueError, match="body"):
            with owner:
                HELD.__code__ = foreign_code
                raise ValueError("body")
        assert HELD.__code__ is foreign_code and not owner.restored
        assert "foreign code preserved" in owner.issues[-1]
    finally:
        HELD.__code__ = before
