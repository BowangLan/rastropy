"""Differential checks for the original Time/TimeDelta classes and local Time."""

import datetime as dt
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import erfa
import numpy as np
import pytest
from astropy.time import Time, TimeDelta, formats
from rastropy_storage_test_helpers import (
    backend_count,
    base_chain,
    outcome,
    same_array,
    snapshot,
)

import rastropy as r
from rastropy.time import Time as LocalTime
from rastropy.time import _objects as bridge

UTC = dt.timezone.utc
NEPAL = dt.timezone(dt.timedelta(hours=5, minutes=45))
SHAPES = [(0,), (1,), (255,), (256,), (257,), (1, 16, 16, 1), (2, 2, 2, 2, 2, 8), (1,) * 6 + (256,)]


def route(log, label, expected):
    assert backend_count(log, "time." + label, "rust") == int(
        expected and bridge._scales._enabled()
    )


def equal_objects(a, b):
    assert base_chain(a) == base_chain(b)
    np.testing.assert_array_equal(np.ma.getmaskarray(a), np.ma.getmaskarray(b))
    for x, y in zip(np.asarray(a).flat, np.asarray(b).flat, strict=True):
        assert type(x) is type(y) and x == y
        if isinstance(x, dt.datetime):
            assert x.fold == y.fold and x.tzinfo is y.tzinfo
            assert x.replace(tzinfo=None) == y.replace(tzinfo=None)
            assert x.utcoffset() == y.utcoffset()


def same_parts(a, b):
    assert (a.format, a.scale, a.precision, a.shape) == (b.format, b.scale, b.precision, b.shape)
    assert (a.in_subfmt, a.out_subfmt) == (b.in_subfmt, b.out_subfmt)
    assert list(a.cache) == list(b.cache)
    np.testing.assert_array_equal(a.mask, b.mask)
    same_array(a.jd1, b.jd1)
    same_array(a.jd2, b.jd2)


def check_in(cls, values, *, active=True, **kwargs):
    before = snapshot(values)
    ref = Time if cls is LocalTime else cls
    want, error, warns = outcome(lambda: ref(values, **kwargs))
    with (
        r.capture_dispatch() as log,
        nullcontext() if cls is LocalTime else r.accelerate_datetime(),
    ):
        got, failure, messages = outcome(lambda: cls(values, **kwargs))
    assert (error, warns) == (failure, messages)
    assert snapshot(values) == before
    route(log, "timedelta_input" if cls is TimeDelta else "datetime_input", active)
    if not error:
        assert type(got) is cls
        same_parts(got, want)
        assert not np.shares_memory(got.jd1, got.jd2)
        assert not np.shares_memory(got.jd1, values)
        assert not np.shares_memory(got.jd2, values)
    return got


def check_out(x, *, local=False, active=True, **kwargs):
    y = LocalTime(x) if local else x
    before = (snapshot(y.jd1), snapshot(y.jd2))
    want, error, warns = outcome(lambda: x.to_datetime(**kwargs))
    with r.capture_dispatch() as log, nullcontext() if local else r.accelerate_datetime():
        got, failure, messages = outcome(lambda: y.to_datetime(**kwargs))
    assert (error, warns) == (failure, messages)
    assert before == (snapshot(y.jd1), snapshot(y.jd2))
    route(log, "timedelta" if type(x) is TimeDelta else "datetime", active)
    if not error:
        equal_objects(got, want)
        if not x.masked:
            assert len(set(map(id, got.flat))) == got.size
    return got


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("cls", [Time, LocalTime, TimeDelta])
def test_threshold_dimensions_read_only(cls, shape):
    n = int(np.prod(shape))
    active = 256 <= n and len(shape) <= 6
    x = (TimeDelta if cls is TimeDelta else Time)(
        np.linspace(2451545, 2451546, n).reshape(shape), format="jd"
    )
    x.writeable = False
    out = check_out(x, local=cls is LocalTime, active=active)
    out.flags.writeable = False
    check_in(cls, out, format="datetime", active=active)


@pytest.mark.parametrize("scale", ["utc", "tai", "tt", "ut1", "tcg", "tdb", "tcb", "local"])
@pytest.mark.parametrize("cls", [Time, LocalTime])
def test_calendar_roundtrip(scale, cls):
    array = np.array(
        [
            dt.datetime(2016, 12, 31, 23, 59, 59, us, tzinfo=z, fold=1)
            for us in [0, 1, 500000, 999999]
            for z in [None, UTC]
        ]
        * 64
    )
    got = check_in(cls, array, scale=scale, precision=9)
    ref = Time(array, scale=scale)
    check_out(ref, local=cls is LocalTime)
    saved = pickle.loads(pickle.dumps(got))
    restored = pickle.loads(pickle.dumps(ref))
    same_array(saved.jd1, restored.jd1)
    same_array(saved.jd2, restored.jd2)


@pytest.mark.parametrize("local", [False, True])
@pytest.mark.parametrize("zone", [UTC, NEPAL, dt.timezone(-dt.timedelta(hours=8)), "New_York"])
def test_zone_fold_preserves_both_local_instants(local, zone):
    if zone == "New_York":
        try:
            zone = ZoneInfo("America/New_York")
        except ZoneInfoNotFoundError:
            pytest.skip("No system zoneinfo data")
    x = Time(np.tile(["2023-11-05T05:30:00.000001", "2023-11-05T06:30:00.000001"], 128))
    result = check_out(x, local=local, timezone=zone)
    if type(zone) is ZoneInfo:
        assert [result[0].fold, result[1].fold] == [0, 1]
    check_in(LocalTime if local else Time, result, active=zone is UTC)


@pytest.mark.parametrize("policy", ["raise", "warn", "silent", "bad"])
@pytest.mark.parametrize("zone", [None, UTC])
def test_leap_after_partial_batch(policy, zone):
    x = Time(["2016-12-31T23:59:59"] * 255 + ["2016-12-31T23:59:60.123456"])
    check_out(x, timezone=zone, leap_second_strict=policy, active=False)


@pytest.mark.parametrize("cls", [Time, TimeDelta])
def test_cache_mutation_and_invalidation(cls):
    def exercise():
        t = cls(np.full(256, 2451545.0), format="jd")
        first = t.datetime
        first[10] = None
        assert first is t.datetime and first is t.to_value("datetime")
        direct = t.to_datetime()
        assert direct[10] is not None and t.datetime[10] is None
        t.precision = 4
        second = t.datetime
        assert second is not first and second[10] is not None
        t[0] = cls(2451546.0, format="jd")
        last = t.datetime
        assert last is not second and last[0] != second[0]
        return t, direct, second, last

    stock = exercise()
    with r.accelerate_datetime():
        candidate = exercise()
    same_parts(stock[0], candidate[0])
    for a, b in zip(stock[1:], candidate[1:], strict=True):
        equal_objects(a, b)


@pytest.mark.parametrize("scale", [None, "tai", "tt", "tcg", "tdb", "tcb", "ut1", "local"])
def test_duration_ties_adjacent_floats_large_days_and_extrema(scale):
    a = np.arange(-128, 128, dtype=float) + 0.5
    half = a / 1e6 / 86400
    b = np.concatenate([np.nextafter(half, -np.inf), half, np.nextafter(half, np.inf)])
    check_out(TimeDelta(np.resize([-1234.0, 0.0, 1.0], b.size), b, format="jd", scale=scale))
    v = np.array(
        [
            dt.timedelta.min,
            dt.timedelta.max,
            dt.timedelta(microseconds=-1),
            dt.timedelta(seconds=43200),
        ]
        * 64
    )
    check_in(TimeDelta, v, scale=scale)
    check_out(TimeDelta(v, scale=scale))


@pytest.mark.parametrize("day", [-1e9, 1e9])
def test_overflow_in_last_element(day):
    check_out(TimeDelta(np.r_[np.ones(255), day], format="jd"), active=False)


def test_warn_failure_and_custom_protocol():
    class Date(dt.datetime):
        pass

    class Delta(dt.timedelta):
        pass

    class CustomZone(dt.tzinfo):
        def utcoffset(self, value):
            return dt.timedelta(hours=1)

        def dst(self, value):
            return dt.timedelta(0)

    t = Time(np.full(256, 2451545.0), format="jd")
    check_out(t, timezone=CustomZone(), active=False)
    check_out(t.tai, timezone=UTC, active=False)
    check_out(Time(np.full(256, 1000000.0), format="jd"), active=False)
    check_out(Time(np.full(256, 2400000.0), format="jd"), active=False)
    check_in(Time, np.full(256, Date(2000, 1, 1)), active=False)
    check_in(TimeDelta, np.full(256, Delta(days=1)), active=False)
    check_in(Time, np.full(256, dt.datetime(1800, 1, 1)))
    for cls, val in [(Time, dt.datetime(2020, 3, 1)), (TimeDelta, dt.timedelta(hours=1))]:
        a = np.full(256, val)
        check_in(cls, a, format="datetime", val2=a, active=False)
        a[-1] = "bad"
        check_in(cls, a, format="datetime", active=False)


@pytest.mark.parametrize("cls", [Time, TimeDelta])
def test_layout_mask_and_backend(cls):
    v = np.full((32, 32), 2451545.0)
    t = cls(v, format="jd")
    check_out(t[:, ::2], active=False)
    check_out(t.T, active=False)
    masked = cls(np.ma.array(v, mask=np.eye(32, dtype=bool)), format="jd")
    check_out(masked, active=False)
    with r.use_backend("astropy"):
        check_out(t, active=False)
    with np.errstate(invalid="raise"):
        check_out(t, active=False)


@pytest.mark.parametrize("change", ["kernel", "missing", "erfa", "zone", "split"])
def test_replaced_dependencies(monkeypatch, change):
    t = Time(np.full(256, 2451545.0), format="jd")
    if change == "kernel":
        monkeypatch.setattr(r._native, "time_objects", lambda *args: pytest.fail("unexpected"))
    elif change == "missing":
        monkeypatch.delattr(r._native, "time_fields")
    elif change == "erfa":
        monkeypatch.setattr(erfa, "d2dtf", lambda *a, stock=erfa.d2dtf: stock(*a))
    elif change == "zone":
        monkeypatch.setattr(formats, "TimezoneInfo", lambda: UTC)
    else:
        monkeypatch.setattr(formats, "day_frac", lambda *a, stock=formats.day_frac: stock(*a))
    check_out(t, timezone=UTC, active=False)


def test_scope_ownership_restore_and_background():
    t = Time(np.full(256, 2451545.0), format="jd")
    before = bridge._interfaces()

    def exercise():
        with r.capture_dispatch() as calls:
            t.to_datetime()
        return calls

    def other_thread():
        with r.accelerate_datetime():
            pytest.fail("unexpected")

    with pytest.raises(ZeroDivisionError), r.accelerate_datetime():
        with r.accelerate_datetime(), r.accelerate_time_scales():
            route(exercise(), "datetime", True)
        saved = copy_context()
        route(Context().run(exercise), "datetime", False)
        with ThreadPoolExecutor(1) as pool:
            route(pool.submit(saved.run, exercise).result(), "datetime", False)
            with pytest.raises(RuntimeError, match="main thread"):
                pool.submit(other_thread).result()
        raise ZeroDivisionError
    assert before == bridge._interfaces()
    with r.accelerate_datetime():
        route(saved.run(exercise), "datetime", False)


def test_native_declines_invalid_buffers_and_releases_objects():
    native = r._native
    a = np.ones(256)
    misaligned = np.ndarray(256, dtype="f8", buffer=bytearray(2049), offset=1)
    assert native.delta_objects(misaligned, a) is None
    assert native.delta_objects(a, a[:-1]) is None
    assert native.delta_objects(a[::-1], a) is None
    year = np.full(256, 2017, dtype=np.int32)
    month = np.ones_like(year)
    clock = np.zeros((256, 4), dtype=np.int32)
    assert native.time_objects(year, month, month, clock[:, :-1], True) is None
    clock[-1, 2] = 60
    value = dt.datetime(2017, 1, 1, tzinfo=UTC)
    array = np.full(256, value)
    assert native.time_fields(array[::-1]) is None and native.delta_fields(array) is None
    counts = (sys.getrefcount(UTC), sys.getrefcount(value))
    for _ in range(10):
        assert native.time_objects(year, month, month, clock, True) is None
        native.time_fields(array)
    assert counts == (sys.getrefcount(UTC), sys.getrefcount(value))
