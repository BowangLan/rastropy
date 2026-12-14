"""Check timestamp ingestion through both public classes and an existing Time alias."""

import pickle
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import erfa
import numpy as np
import pytest
from astropy.time import Time as Reference
from astropy.time import conf
from astropy.time.formats import TimeDatetime64, TimeString
from rastropy_storage_test_helpers import backend_count, outcome, same_array, snapshot

import rastropy as r
from rastropy.time import Time

INPUT = "time.datetime64_input"
UNITS = ("D", "m", "s", "ms", "us", "ns")


def compare(x, scoped, *, active=True, **kwargs):
    before = snapshot(x)
    expected, fail, warns = outcome(lambda: Reference(x, **kwargs))
    cls = Reference if scoped else Time
    with r.accelerate_datetime64() if scoped else nullcontext(), r.capture_dispatch() as log:
        actual, error, messages = outcome(lambda: cls(x, **kwargs))
    assert (fail, warns) == (error, messages)
    assert snapshot(x) == before
    assert backend_count(log, INPUT, "rust") == int(active and np.__version__ == "2.5.5")
    if error:
        return None, None
    assert type(actual) is cls
    assert actual.format == expected.format and actual.scale == expected.scale
    assert actual.precision == expected.precision and actual.shape == expected.shape
    assert actual.in_subfmt == expected.in_subfmt and actual.out_subfmt == expected.out_subfmt
    assert list(actual.cache) == list(expected.cache)
    for a, b in zip((actual.jd1, actual.jd2), (expected.jd1, expected.jd2), strict=True):
        same_array(a, b)
        assert not np.shares_memory(a, x)
    assert not np.shares_memory(actual.jd1, actual.jd2)
    assert np.array_equal(actual.mask, expected.mask)
    return actual, expected


@pytest.mark.parametrize("scoped", [True, False])
@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("scale", ["utc", "tai", "tt", "tdb", "tcg", "tcb", "ut1", "local"])
def test_exact_input_units_scale_and_public_storage(unit, scale, scoped):
    start = np.datetime64("2016-12-31", unit)
    rng = np.random.default_rng(761)
    per_day = int(np.timedelta64(1, "D") / np.timedelta64(1, unit))
    v = rng.integers(-per_day, per_day * 2, 512)
    v[:7] = [-1, 0, 1, per_day // 2, per_day - 1, per_day, per_day + 1]
    x = (start + v).reshape((16, 32))
    x.flags.writeable = False
    got, want = compare(
        x, scoped, scale=scale, precision=9, format="datetime64" if scoped else None
    )
    assert (np.abs(got.jd2) <= 0.5).all()
    same_array(got.isot, want.isot)
    assert got.isot is got.isot
    saved = got.isot
    got.precision = want.precision = 4
    assert got.isot is not saved
    same_array(got.isot, want.isot)
    same_array(pickle.loads(pickle.dumps(got)).jd2, pickle.loads(pickle.dumps(want)).jd2)


@pytest.mark.parametrize("scoped", [False, True])
@pytest.mark.parametrize("n", [0, 1, 255, 256, 257, 4097])
def test_admission_threshold(n, scoped):
    x = np.arange(n).astype("timedelta64[m]") + np.datetime64("2000-01-01T00:00")
    compare(x, scoped, format="datetime64", active=n >= 256)


@pytest.mark.parametrize("scale", ["utc", "tai"])
@pytest.mark.parametrize("unit", UNITS)
def test_midnight_parity_and_half_integer_normalization(scale, unit):
    x = np.arange("1972-01-01", "2026-01-01", dtype="M8[D]").astype(f"M8[{unit}]")
    # Include leap days and every UTC leap second through 2025.
    z, w = compare(x, False, scale=scale)
    assert np.all(z.jd1 % 2 == 0) and np.all(np.abs(w.jd2) == 0.5)
    assert np.all(z.jd1 + z.jd2 == 2440587.5 + x.astype("M8[D]").astype(float))


@pytest.mark.parametrize("unit", ["s", "ms", "us", "ns"])
@pytest.mark.parametrize("scoped", [True, False])
def test_subsecond_edges_every_utc_leap(unit, scoped):
    entries = erfa.leap_seconds.get()
    days = [
        np.datetime64(f"{v['year']:04}-{v['month']:02}-01", unit)
        for v in entries
        if v["year"] >= 1972
    ]
    d = np.array(days[1:])
    offsets = np.array([-10000, -120, -60, -31, -2, -1, 0, 1, 2, 29, 60, 999, 1000, 1003])
    x = (d[:, None] + offsets).reshape(-1)
    assert len(x) > 256
    compare(x, scoped, scale="utc", precision=9)


@pytest.mark.parametrize("unit", UNITS)
def test_non_utc_before_epoch_and_negative_ticks(unit):
    rng = np.random.default_rng(8)
    x = np.arange("1810-01-01", "1975-01-01", dtype="M8[D]").astype(f"M8[{unit}]")
    x = x[rng.integers(0, len(x), 4096)] - rng.integers(0, 1000, 4096)
    compare(x, False, scale="tt")


@pytest.mark.parametrize(
    "kind",
    [
        "NaT",
        "strided",
        "fortran",
        "hour",
        "month",
        "year",
        "step",
        "big",
        "misaligned",
        "dubious",
        "drift",
        "errorpolicy",
        "metadata",
        "val2",
        "subfmt",
        "erfa",
        "disabled",
    ],
)
@pytest.mark.parametrize("scoped", [False, True])
def test_delegated_warnings_and_exceptions(kind, scoped, monkeypatch):
    x = np.arange(1024) + np.datetime64("2000-02-29T00:00:00.123456789")
    opts = dict(format="datetime64")
    if kind == "NaT":
        x[3] = np.datetime64("NaT", "ns")
    if kind == "strided":
        x = x[::2]
    if kind == "fortran":
        x = np.asfortranarray(x.reshape(32, 32))
    if kind == "hour":
        x = x.astype("M8[h]")
    if kind == "month":
        x = x.astype("M8[M]")
    if kind == "year":
        x = x.astype("M8[Y]")
    if kind == "step":
        x = x.astype("M8[10ms]")
    if kind == "big":
        x = x.astype(">M8[ns]")
    if kind == "misaligned":
        v = np.ndarray(x.shape, dtype=x.dtype, buffer=bytearray(x.nbytes + 1), offset=1)
        v[:] = x
        x = v
    if kind == "dubious":
        x[:] = np.datetime64("2130-02-01")
    if kind == "drift":
        x[:] = np.datetime64("1966-04-01")
    if kind == "metadata":
        x = x.view(np.dtype("M8[ns]", metadata={"test": "ok"}))
    if kind == "val2":
        opts["val2"] = x
    if kind == "subfmt":
        opts["in_subfmt"] = "date"
    if kind == "erfa":
        old = erfa.dtf2d
        monkeypatch.setattr(erfa, "dtf2d", lambda *args: old(*args))
    if kind == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    with np.errstate(invalid="raise" if kind == "errorpolicy" else "warn"):
        compare(x, scoped, active=False, **opts)


@pytest.mark.parametrize(
    "fmt,stamp",
    [
        ("iso", "2017-03-16 11:47:26"),
        ("isot", "2017-03-16T11:47:26"),
        ("yday", "2017:075:11:47:26"),
    ],
)
@pytest.mark.parametrize("mode", ["True", "force", "False"])
@pytest.mark.parametrize("bad", [False, True])
def test_reference_parser_settings_whole_result_or_failure(fmt, stamp, mode, bad):
    x = np.array([stamp + f".{i:09}" for i in range(513)])
    if bad:
        x[-1] = stamp + "Z"
    with conf.set_temp("use_fast_parser", mode):
        a, e, w = outcome(lambda: Reference(x, format=fmt))
        b, f, v = outcome(lambda: Time(x, format=fmt))
        assert (e, w) == (f, v)
        if not e:
            same_array(b.jd1, a.jd1)
            same_array(b.jd2, a.jd2)
    assert vars(Time.FORMATS[fmt])["_fast_parser"] is vars(Reference.FORMATS[fmt])["_fast_parser"]


@pytest.mark.parametrize("mode", ["iso", "isot", "yday"])
def test_original_class_scope_nested_cache_restoration(mode):
    x = np.datetime64("2000-04-18T13:05:04.001") + np.arange(256)
    expected = Reference(x)
    original = TimeDatetime64.set_jds, TimeString.value
    with pytest.raises(ZeroDivisionError), r.accelerate_datetime64(format_strings=True):
        with r.accelerate_datetime64(), r.capture_dispatch() as log:
            actual = Reference(x)
            published = getattr(actual, mode)
        assert type(actual) is Reference and type(actual._time) is TimeDatetime64
        assert backend_count(log, INPUT, "rust") == int(np.__version__ == "2.5.5")
        assert backend_count(log, "time.format", "rust") == 1
        raise ZeroDivisionError()
    assert (TimeDatetime64.set_jds, TimeString.value) == original
    same_array(published, getattr(expected, mode))
    assert getattr(actual, mode) is published
    published[0] = "changed"
    assert getattr(actual, mode)[0] == "changed"
    actual.precision = expected.precision = 0
    same_array(getattr(actual, mode), getattr(expected, mode))


def test_existing_alias_backend_thread_and_context():
    x = np.datetime64("2011-06-07T06:41:24.119") + np.arange(256)

    def evaluate():
        with r.capture_dispatch() as log:
            t = Reference(x)
            t.isot
        return sum(n for (_, b, _), n in log.items() if b == "rust")

    with r.accelerate_datetime64(format_strings=True):
        context = copy_context()
        # Formatting is independent of the version-pinned input conversion.
        assert evaluate() == 1 + int(np.__version__ == "2.5.5")
        with r.use_backend("astropy"):
            assert evaluate() == 0
        assert Context().run(evaluate) == 0
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(context.run, evaluate).result() == 0
            with pytest.raises(RuntimeError, match="main thread"):
                pool.submit(r.accelerate_datetime64().__enter__).result()
    with r.accelerate_datetime64(format_strings=True):
        assert context.run(evaluate) == 0


def test_protect_replaced_properties(monkeypatch):
    def foreign(*args):
        raise AssertionError()

    orig = TimeDatetime64.set_jds
    with monkeypatch.context() as mp:
        mp.setattr(TimeString, "value", property(foreign))
        with pytest.raises(RuntimeError, match="already"):
            with r.accelerate_datetime64(format_strings=True):
                pass
        assert TimeDatetime64.set_jds is orig
    with monkeypatch.context() as mp:
        mp.setattr(TimeDatetime64, "set_jds", orig)
        with r.accelerate_datetime64():
            mp.setattr(TimeDatetime64, "set_jds", foreign)
        assert TimeDatetime64.set_jds is foreign
    assert TimeDatetime64.set_jds is orig


def test_native_buffer_bounds():
    x = np.arange(300, dtype=np.int64)
    f = r._native.datetime64_parts
    assert f(x, 2, 0, np.array([])) is None
    assert f(x, 86400, 1, np.array([86400.0])) is None
    assert f(x, 86400, 0, np.array([86399.0])) is None
    assert f(x, 86400, 0, np.array([np.nan])) is None
    assert f(np.array([-(1 << 63)]), 86400000000000, 0, np.array([])) is None
    with pytest.raises(ValueError, match="aligned"):
        f(x[::2], 86400, 0, np.array([]))
