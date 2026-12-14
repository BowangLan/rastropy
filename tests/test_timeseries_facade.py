"""Public/deep imports and complete original-class downsampling behavior."""

import importlib
from concurrent.futures import ThreadPoolExecutor

import astropy.timeseries as reference
import numpy as np
import pytest
from astropy import units as u
from astropy.time import Time

import rastropy
import rastropy.timeseries as actual
from rastropy import capture_dispatch, use_backend


def series():
    data = np.arange(4096, dtype=np.float64)
    return reference.TimeSeries(
        time_start="2024-01-01T00:00:00",
        time_delta=1 * u.s,
        data={"flux": (1 + np.sin(data / 17)) * u.Jy},
        meta={"source": "deterministic test", "labels": ["flux"]},
    )


def same(left, right):
    assert type(left) is type(right) is reference.BinnedTimeSeries
    assert left.colnames == right.colnames and left.meta == right.meta
    for key in left.colnames:
        a, b = left[key], right[key]
        assert type(a) is type(b)
        if isinstance(a, Time):
            assert (a.format, a.scale, a.precision) == (b.format, b.scale, b.precision)
            assert a.jd1.tobytes() == b.jd1.tobytes()
            assert a.jd2.tobytes() == b.jd2.tobytes()
        else:
            assert a.unit is b.unit
            x, y = np.asarray(a), np.asarray(b)
            assert x.dtype == y.dtype and x.shape == y.shape and x.strides == y.strides
            assert x.tobytes() == y.tobytes()
            for flag in ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED"):
                assert x.flags[flag] == y.flags[flag]
            assert type(x.base) is type(y.base)
        assert a.info.description == b.info.description
        assert a.info.format == b.info.format and a.info.meta == b.info.meta


def test_shared_classes_and_canonical_downsampling_imports():
    original_module = importlib.import_module("astropy.timeseries.downsample")
    before = (original_module.__spec__, original_module.__name__, original_module.__package__)
    local_module = importlib.import_module("rastropy.timeseries.downsample")
    assert actual is not reference and local_module is not original_module
    assert actual.TimeSeries is reference.TimeSeries
    assert actual.BinnedTimeSeries is reference.BinnedTimeSeries
    assert local_module.aggregate_downsample is actual.aggregate_downsample
    assert actual.aggregate_downsample.__wrapped__ is reference.aggregate_downsample
    assert local_module.nanmean_reduceat is original_module.nanmean_reduceat
    assert (
        original_module.__spec__,
        original_module.__name__,
        original_module.__package__,
    ) == before


@pytest.mark.parametrize("function", [np.nanmean, np.nanmedian])
def test_complete_public_result_and_explicit_scope_composition(function):
    data = series()
    original = reference.aggregate_downsample(data, time_bin_size=4 * u.s, aggregate_func=function)
    with capture_dispatch() as dispatch:
        result = actual.aggregate_downsample(data, time_bin_size=4 * u.s, aggregate_func=function)
    same(result, original)
    assert any(key[1] == "rust" for key in dispatch), dispatch
    module = importlib.import_module("astropy.timeseries.downsample")
    original_helper = module.reduceat
    with rastropy.accelerate_downsampling() as scope:
        combined = actual.aggregate_downsample(data, time_bin_size=4 * u.s, aggregate_func=function)
        assert scope.counts["accepted"] >= 1
    same(combined, original)
    assert module.reduceat is original_helper and scope.restored


def test_optimized_default_skips_optional_scope(monkeypatch):
    import rastropy._timeseries_scope as scope_module

    def forbidden():
        raise AssertionError("already optimized default must keep original reduceat")

    monkeypatch.setattr(scope_module, "accelerate_downsampling", forbidden)
    data = series()
    same(
        actual.aggregate_downsample(data, time_bin_size=4 * u.s),
        reference.aggregate_downsample(data, time_bin_size=4 * u.s),
    )


def test_disabled_and_background_calls_keep_original_entry():
    data = series()
    kwargs = dict(time_bin_size=4 * u.s, aggregate_func=np.nanmedian)
    original = reference.aggregate_downsample(data, **kwargs)
    with use_backend("astropy"):
        same(actual.aggregate_downsample(data, **kwargs), original)
    with ThreadPoolExecutor(max_workers=1) as executor:
        threaded = executor.submit(actual.aggregate_downsample, data, **kwargs).result(timeout=45)
    same(threaded, original)


def test_rebound_reference_entry_is_forwarded_once(monkeypatch):
    calls, token = [], object()

    def replacement(*args, **kwargs):
        calls.append((args, kwargs))
        return token

    monkeypatch.setattr(reference, "aggregate_downsample", replacement)
    assert actual.aggregate_downsample("input", aggregate_func=np.nanmedian) is token
    assert calls == [(("input",), {"aggregate_func": np.nanmedian})]
