"""Differential traces for two-part Time searches on Astropy tables."""

import warnings
from contextlib import nullcontext
from contextvars import Context

import numpy as np
import pytest
from astropy import units as u
from astropy.table import Column, QTable, Table, index
from astropy.time import Time
from astropy.timeseries import BinnedTimeSeries, TimeSeries

import rastropy as r
from rastropy import _native
from rastropy.table import Table as LocalTable
from rastropy.table import _time_lookup
from rastropy.time import Time as LocalTime

FP = _native.short_stack_fp_supported()
BASE = 2454833.0
TINY = 1.0e-13
VALUES = [0.5, 0, -TINY, TINY, 0, 1, 0.5, 1.5, -0.25]


def make_table(cls, times):
    data = {"flux": np.arange(len(times)) * u.Jy}
    if cls is TimeSeries:
        return cls(data, time=times)
    if cls is BinnedTimeSeries:
        return cls(data, time_bin_start=times, time_bin_size=np.ones(len(times)) * u.s)
    t = cls({"epoch": times, **data})
    t.add_index("epoch")
    return t


def state(t):
    return (
        tuple(sorted(vars(t))),
        tuple((name, tuple(d)) for name, d in vars(t).get("cache", {}).items()),
        tuple((k, v is t) for k, v in vars(t).get("cache", {}).get("scale", {}).items()),
        id(t) in vars(t).get("_id_cache", {}),
        t.format,
        t.scale,
        tuple(
            (p.dtype.str, p.shape, p.strides, p.flags.num, p.tobytes())
            for p in (t._time.jd1, t._time.jd2)
        ),
    )


def outcome(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            value = fn()
        except Exception as exc:
            result = (type(exc), exc.args, str(exc))
        else:
            if isinstance(value, Table):
                result = (
                    type(value),
                    value.primary_key,
                    value.colnames,
                    state(value[value.colnames[0]]),
                    value["flux"].value.tobytes(),
                    str(value["flux"].unit),
                )
            elif isinstance(value, Column):
                result = (
                    type(value),
                    value.dtype,
                    value.shape,
                    value.strides,
                    value.flags.num,
                    value.tobytes(),
                    tuple(sorted(vars(value))),
                )
            elif isinstance(value, list):
                result = (list, tuple((type(i), int(i)) for i in value))
            else:
                result = (type(value), repr(value))
    return result, tuple((w.category, str(w.message)) for w in seen)


def trace(cls, time_cls, selector, scope, loc=False, scale="tdb"):
    t = make_table(cls, time_cls(BASE, VALUES, format="jd", scale=scale))
    t.meta["detector"] = ["A"]
    keys = []

    def q(v):
        key = time_cls(BASE, v, format="jd", scale=scale)
        keys.append(key)
        return key

    arg = selector(q)
    proxy = t.loc if loc else t.loc_indices
    c = t.indices[0].index.data
    snapshots = []
    with r.capture_dispatch() as counts, scope():
        for _ in range(2):
            res = outcome(lambda: proxy[arg])
            snapshots.append(
                (
                    res,
                    state(c.cols[0]),
                    state(t[t.colnames[0]]),
                    tuple(map(state, keys)),
                    c.row_index.tobytes(),
                    tuple(sorted(vars(c.row_index))),
                    t.primary_key,
                    t.meta.copy(),
                )
            )
    return snapshots, counts


@pytest.mark.parametrize("cls", [TimeSeries, BinnedTimeSeries, Table, QTable])
@pytest.mark.parametrize("time_cls", [Time, LocalTime])
@pytest.mark.parametrize(
    ("selector", "route"),
    [
        (lambda q: q(TINY), "points"),
        (lambda q: q(0), "points"),
        (lambda q: [q(0.5), q(-TINY), q(0), q(TINY), q(0)], "points"),
        (lambda q: slice(q(-TINY), q(0.5)), "window"),
        (lambda q: slice(q(0), q(0), -1), "window"),
        (lambda q: slice(q(1.75), None), "window"),
        (lambda q: slice(None, q(TINY / 2)), "window"),
        (lambda q: slice(q(1.0), q(0.5)), "window"),
        (lambda q: [q(0), q(TINY / 2), q(0.5)], None),
        (lambda q: q(3.0), None),
        (lambda q: q([0, 0.5]), None),
        (lambda q: [], None),
    ],
)
def test_points_windows_cache_and_failures(cls, time_cls, selector, route):
    ref, _ = trace(cls, time_cls, selector, nullcontext)
    actual, calls = trace(cls, time_cls, selector, r.accelerate_index_lookup)
    assert actual == ref
    assert calls == ({("table.time_lookup", "rust", route): 2} if FP and route else {})


@pytest.mark.parametrize("cls", [TimeSeries, BinnedTimeSeries])
@pytest.mark.parametrize("scale", ["tt", "tai", "utc", "tcg", "tdb", "tcb", "ut1"])
@pytest.mark.parametrize(
    "selector",
    [
        lambda q: [q(0), q(0.5), q(0)],
        lambda q: slice(q(0), q(TINY)),
        lambda q: q(TINY),
    ],
)
def test_actual_row_materialization(cls, selector, scale):
    ref, _ = trace(cls, Time, selector, nullcontext, True, scale)
    actual, calls = trace(cls, Time, selector, r.accelerate_index_lookup, True, scale)
    assert actual == ref
    assert sum(calls.values()) == 2 * FP


def test_local_and_leap_second_and_rebuilding_index():
    times = Time(["2017-01-01T00:00:00", "2016-12-31T23:59:60", "2016-12-31T23:59:59"])
    tables = [make_table(cls, times.copy()) for cls in (Table, LocalTable)]
    for op in ("initial", "remove", "rebuild", "sort"):
        results = []
        for t in tables:
            if op == "remove":
                t.remove_row(0)
            if op == "rebuild":
                t.remove_indices("epoch")
                t.add_index("epoch")
            if op == "sort":
                t.sort("epoch")
            with r.capture_dispatch() as calls:
                results.append(
                    outcome(lambda: t.loc_indices.with_index("epoch")[[times[2], times[1]]])
                )
        assert results[0] == results[1]
        if op == "initial":
            assert calls["table.time_lookup", "rust", "points"] == FP


@pytest.mark.parametrize(
    "case",
    [
        "disabled",
        "env",
        "context",
        "mixed",
        "view",
        "overridden",
        "patch",
        "meta",
        "unique",
        "invalid",
        "local",
    ],
)
def test_unsupported_calls_and_owner_guards(case, monkeypatch):
    calls = []
    if case == "patch":
        old = Time.__gt__

        def logged(self, other):
            calls.append(1)
            return old(self, other)

        monkeypatch.setattr(Time, "__gt__", logged)
    if case == "env":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
    results = []
    for scope in (nullcontext, r.accelerate_index_lookup):
        times = Time(np.arange(9) + BASE, format="jd", scale="local" if case == "local" else "tai")
        t = Table({"epoch": times})
        t.add_index("epoch", unique=case == "unique")
        k = times[3]
        if case == "mixed":
            k = k.tt
        if case == "view":
            t = t[1::2]
        if case == "overridden":
            k.cache["scale"]["tai"] = times[4]
        if case == "meta":
            t.indices[0].index.data.cols[0].info.meta = {"custom": ["label"]}
        key = slice(k, None) if case == "unique" else k
        proxy = t.loc_indices.with_index("missing") if case == "invalid" else t.loc_indices
        with (
            scope(),
            r.capture_dispatch() as cap,
            r.use_backend("astropy" if case == "disabled" else "auto"),
        ):
            invoke = Context().run if case == "context" else lambda fn: fn()
            results.append(outcome(lambda: invoke(lambda: proxy[key])))
        assert not cap
    assert results[0] == results[1]
    if case == "patch":
        assert calls


def test_native_buffers_and_tied_representations():
    days = np.array([BASE, BASE, BASE + 1])
    fracs = np.array([0.0, 0.5, -0.5])
    keys = np.array([[BASE, 0.5], [BASE, -0.0], [BASE, TINY]])
    search = _time_lookup._SEARCH
    if FP:
        np.testing.assert_array_equal(search(days, fracs, keys), [1, 3, 0, 1, 1, 1])
    assert search(days[:-1], fracs, keys) is None
    assert search(days, fracs, keys[:, :1].copy()) is None
    assert search(days, fracs[::-1], keys) is None
    assert search(days, fracs, np.array([[BASE, np.nan]])) is None


def test_scope_restores_after_error_and_never_replaces_classes():
    before = index.TableLoc._get_row_idxs_as_list
    with pytest.raises(KeyError), r.accelerate_index_lookup():
        t = TimeSeries(time=Time([BASE], format="jd"))
        t.loc[Time(BASE + 1, format="jd")]
    assert index.TableLoc._get_row_idxs_as_list is before


@pytest.mark.parametrize("fmt", sorted(_time_lookup._FORMATS))
def test_format_replication_and_cache_invalidation(fmt):
    results = []
    for cm in (nullcontext, r.accelerate_index_lookup):
        base = Time(["2015-01-01", "2016-01-01", "2017-01-01", "2018-01-01"])
        dates = base.replicate(format=fmt)
        series = TimeSeries(time=dates)
        keys = [dates[1], dates[0], dates[1]]
        # Pre-populate unrelated scale and format caches.
        _ = keys[0].tt, keys[0].jd
        snapshots = []
        with cm(), r.capture_dispatch() as calls:
            for k in (keys, slice(keys[1], keys[0])):
                snapshots.append((outcome(lambda: series.loc_indices[k]), tuple(map(state, keys))))
            keys[0][...] = dates[3]
            snapshots.append((outcome(lambda: series.loc_indices[keys]), tuple(map(state, keys))))
        results.append(snapshots)
    assert results[0] == results[1]
    assert calls["table.time_lookup", "rust", "window"] == FP
    assert calls["table.time_lookup", "rust", "points"] == 2 * FP


@pytest.mark.parametrize(
    "mode", ["nonfinite", "unaligned", "strided", "masked", "read_only", "freeze"]
)
def test_guarded_storage(mode):
    results = []
    for cm in (nullcontext, r.accelerate_index_lookup):
        times = Time(BASE, np.arange(12) / 128, format="jd")
        t = TimeSeries(time=times)
        q = [times[6], times[3]]
        c = t.indices[0].index.data.cols[0]
        a = c._time._jd2
        if mode == "nonfinite":
            a[6] = np.nan
        elif mode == "unaligned":
            v = np.ndarray(a.shape, buffer=bytearray(a.nbytes + 1), dtype=a.dtype, offset=1)
            v[:] = a
            c._time._jd2 = v
        elif mode == "strided":
            c._time._jd2 = np.repeat(a, 2)[::2]
        elif mode == "masked":
            q[0][...] = np.ma.masked
        elif mode == "read_only":
            a.flags.writeable = False
        scope = t.index_mode("freeze") if mode == "freeze" else nullcontext()
        with cm(), r.capture_dispatch() as calls, scope:
            results.append(outcome(lambda: t.loc_indices[q]))
    assert results[0] == results[1]
    assert sum(calls.values()) == int(FP and mode == "read_only")
