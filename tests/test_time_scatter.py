"""Keep Astropy time bins and handle missing observations in both numeric passes."""

import warnings
from functools import partial

import numpy as np
import pytest
from astropy import units as u
from astropy.table import Column
from astropy.time import Time
from astropy.timeseries import TimeSeries, aggregate_downsample, downsample
from test_timeseries_scope import capture, same_array, same_binned

import rastropy as rt
from rastropy import _timeseries_scope as scope
from rastropy.timeseries import aggregate_downsample as local

SUPPORTED = scope._runtime_supported()
OPS = (np.nanstd, np.nanvar)


def series(dtype):
    # One entirely empty time bin, two exactly coincident observations,
    # a reversed time axis, three different data representations.
    seconds = np.delete(np.arange(768), np.s_[160:168])
    seconds[3] = seconds[2]
    t = TimeSeries(time=Time(2460000.0, format="jd", scale="tdb") + seconds[::-1] * u.s)
    x = np.random.default_rng(412).normal(10, 2.3, seconds.size).astype(dtype)
    x[1::4] = np.nan
    t["flux"] = u.Quantity(x, u.electron / u.s, dtype=x.dtype)
    t["quality"] = np.arange(len(t), dtype=np.int32) % 4
    t["raw"] = x
    t["raw"].info.meta = {"test": ["split"]}
    t.meta = {"target": ["A"]}
    return t


@pytest.mark.parametrize("function", OPS)
@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_aggregate_preserves_time_edges_empty_bins_units_and_classes(function, dtype):
    t = series(dtype)
    opts = dict(time_bin_size=8 * u.s, n_bins=96, aggregate_func=function)
    before = tuple(
        np.asarray(x).tobytes() for x in (t.time.jd1, t.time.jd2, t["flux"], t["raw"], t["quality"])
    )
    original = downsample.reduceat
    expected = aggregate_downsample(t, **opts)
    with rt.accelerate_downsampling() as owner:
        actual = aggregate_downsample(t, **opts)
    same_binned(actual, expected)
    with rt.capture_dispatch() as events:
        other = local(t, **opts)
    same_binned(other, expected)
    assert downsample.reduceat is original
    assert owner.snapshot()["counts"][function.__name__] == 2 * int(SUPPORTED)
    assert (
        bool(
            sum(
                n
                for (op, backend, _), n in events.items()
                if op == "timeseries.aggregate_downsample" and backend == "rust"
            )
        )
        == SUPPORTED
    )
    assert before == tuple(
        np.asarray(x).tobytes() for x in (t.time.jd1, t.time.jd2, t["flux"], t["raw"], t["quality"])
    )


@pytest.mark.parametrize("function", OPS)
@pytest.mark.parametrize("dtype", ["f4", "f8", ">f4", ">f8"])
@pytest.mark.parametrize("column", [False, True])
def test_partition_cancellation_payloads_and_strides(function, dtype, column):
    lengths = np.resize([1, 7, 8, 9, 15, 16, 127, 128, 129, 257, 4095, 4096], 64)
    starts = np.r_[0, lengths.cumsum()[:-1]].astype(np.intp)
    raw = np.resize(
        [2.0**43, -1.0, np.nan, 0.1, -(2.0**43), 1.0, -0.0, 0.0], 2 * lengths.sum()
    ).astype(dtype)
    x = raw[1::2]
    x[::5] = np.nan
    x[starts] = 1
    if column:
        x = Column(x, name="measured", copy=False)
    before = x.tobytes(), starts.tobytes()
    expected = downsample.reduceat(x, starts, function)
    with rt.accelerate_downsampling() as owner:
        actual = downsample.reduceat(x, starts, function)
    same_array(actual, expected)
    assert not np.shares_memory(actual, x)
    assert before == (x.tobytes(), starts.tobytes())
    assert owner.counts[function.__name__] == int(SUPPORTED)
    assert owner.counts["column_original_groups"] == int(SUPPORTED and column)


@pytest.mark.parametrize("function", OPS)
@pytest.mark.parametrize(
    "case", ["empty", "inf", "integer", "few", "wide", "mask", "ddof", "indices"]
)
def test_fallback_warnings_order_and_error_text(function, case):
    width = 4097 if case == "wide" else 3
    groups = 63 if case == "few" else 64
    x = np.arange(groups * width, dtype=np.float32)
    starts = np.arange(0, x.size, width, dtype=np.intp)
    if case == "empty":
        x[-width:] = np.nan
        x[:width] = np.nan
    elif case == "inf":
        x[-1] = np.inf
    elif case == "integer":
        x = Column(x.astype("i4"))
    elif case == "mask":
        x = np.ma.array(x, mask=x % 2 == 0)
    elif case == "ddof":
        function = partial(function, ddof=1)
    elif case == "indices":
        starts[-1] = x.size + 10
    expected, exc, warn = capture(downsample.reduceat, x, starts, function)
    with rt.accelerate_downsampling() as owner:
        actual, error, seen = capture(downsample.reduceat, x, starts, function)
    assert (error, seen) == (exc, warn)
    assert owner.counts["accepted"] == int(case == "empty" and SUPPORTED)
    if exc is None:
        same_array(actual, expected)


@pytest.mark.parametrize("fn", OPS)
@pytest.mark.parametrize("cls", [np.asarray, Column])
@pytest.mark.parametrize("policy", ["always", "error", "once", "ignore"])
def test_empty_groups_warning_source_count_order_and_failure(fn, cls, policy):
    def run(enabled):
        x = cls(np.arange(256, dtype=np.float32))
        for j in (0, 1, 32, 63):
            x[4 * j : 4 * j + 4] = np.nan
        starts = np.arange(0, len(x), 4, dtype=np.intp)
        original = downsample.reduceat
        with warnings.catch_warnings(record=True) as log:
            warnings.simplefilter(policy)
            with (
                rt.accelerate_downsampling() as owner,
                rt.use_backend("auto" if enabled else "astropy"),
            ):
                try:
                    out = downsample.reduceat(x, starts, fn)
                except RuntimeWarning as exc:
                    result = (type(exc), exc.args)
                else:
                    result = (out.tobytes(), out.dtype, out.shape, out.flags.num)
        assert downsample.reduceat is original
        accepted = enabled and SUPPORTED and policy != "error"
        assert owner.counts["accepted"] == int(accepted)
        assert owner.counts["all_nan_original_groups"] == 4 * int(accepted)
        return result, [(m.category, str(m.message), m.filename, m.lineno) for m in log]

    assert run(False) == run(True)


@pytest.mark.parametrize("fn", OPS)
def test_user_warning_handler_can_change_later_samples(fn):
    def run(enabled):
        x = np.resize([np.nan, np.nan, 4.0, 7.0], 256)
        starts = np.arange(0, 256, 2, dtype=np.intp)

        def change(*args, **kwargs):
            x[-1] = 30.0

        with warnings.catch_warnings(), rt.use_backend("auto" if enabled else "astropy"):
            warnings.simplefilter("always")
            warnings.showwarning = change
            with rt.accelerate_downsampling() as owner:
                result = downsample.reduceat(x, starts, fn)
        assert x[-1] == 30.0 and not owner.counts["accepted"]
        return result.tobytes()

    assert run(False) == run(True)
