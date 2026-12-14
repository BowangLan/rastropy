"""Compare transformations across the TT/TDB boundary with unpatched Astropy."""

import itertools
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import astropy
import erfa
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import EarthLocation
from astropy.time import Time, core
from astropy.utils import iers

import rastropy as r
from rastropy import _native
from rastropy.time import Time as Local

N = 4096
PAIRS = [
    pair
    for left, right in itertools.product(("utc", "tai", "tt", "tcg"), ("tdb", "tcb"))
    for pair in [(left, right), (right, left)]
]
pytestmark = pytest.mark.skipif(
    sys.version_info[:2] != (3, 12)
    or astropy.__version__ != "7.2.4"
    or erfa.__version__ != "2.0.1.5"
    or erfa.version.erfa_version != "2.0.1"
    or np.__version__ != "2.5.5"
    or not _native.short_stack_fp_supported(),
    reason="outside the numerical contract",
)


@pytest.fixture(autouse=True)
def offline():
    with iers.conf.set_temp("auto_download", False):
        yield


def snapshot(a):
    return type(a), type(a.base), a.dtype, a.shape, a.strides, a.flags.num, a.tobytes()


def state(t):
    return (
        type(t),
        type(t._time),
        t.scale,
        t.shape,
        t.precision,
        t.in_subfmt,
        t.out_subfmt,
        t.format,
        t.writeable,
        repr(t.location),
        snapshot(t._time.jd1),
        snapshot(t._time.jd2),
        snapshot(t._delta_tdb_tt) if hasattr(t, "_delta_tdb_tt") else None,
        tuple((k, tuple(v)) for k, v in t.cache.items() if k == "scale"),
        np.asarray(t.mask).tobytes(),
    )


def observe(fn):
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            value = fn()
        except Exception as exc:
            value = type(exc), str(exc)
        return value, [(w.category, str(w.message), w.filename, w.lineno) for w in log]


def compare(fn, route=None, *, scope=True):
    with r.use_backend("astropy"):
        wanted = observe(fn)
    with r.capture_dispatch() as counts, r.accelerate_time_scales() if scope else nullcontext():
        got = observe(fn)
    assert got == wanted
    seen = {reason for key, backend, reason in counts if key == "time.scale" and backend == "rust"}
    assert seen == (set() if route is None else {route})
    return got


def site():
    return EarthLocation.from_geodetic(-155.92 * u.deg, 19.8 * u.deg, 4150 * u.m)


@pytest.mark.parametrize("start,end", PAIRS)
@pytest.mark.parametrize("cls", [Time, Local])
@pytest.mark.parametrize("located", [False, True])
def test_exposure_state(cls, start, end, located):
    a = np.resize([57753.99999, 57754.0, 57755.0, 56880.0815, 57754.0, 57000.5], N)
    x = cls(
        a.reshape(2, 16, 128),
        format="mjd",
        scale=start,
        precision=8,
        location=site() if located else None,
    )

    def exercise():
        t = x.replicate()
        before = state(t)
        y = getattr(t, end)
        assert y is getattr(t, end)
        assert y.location is t.location and not y.writeable
        assert not hasattr(t, "_delta_tdb_tt")
        assert not np.shares_memory(t._time.jd1, y._time.jd1)
        assert not np.shares_memory(y._time.jd2, y._delta_tdb_tt)
        res = before, state(t), state(y), snapshot(y.mjd), state(getattr(y, start))
        delta = y.delta_tdb_tt
        assert delta is y._delta_tdb_tt
        delta.flat[0] += 0.25
        del t.cache
        again = getattr(t, end)
        assert again is not y
        assert not np.shares_memory(delta, again.delta_tdb_tt)
        return res, state(again), state(y), state(t)

    (value, log) = compare(exercise, start + end, scope=cls is Time)
    assert len(value) == 4 and not log


@pytest.mark.parametrize(
    "fmt",
    [
        "mjd",
        "jd",
        "isot",
        "iso",
        "yday",
        "datetime64",
        "unix",
        "unix_tai",
        "gps",
        "cxcsec",
        "datetime",
        "fits",
    ],
)
@pytest.mark.parametrize("cls", [Time, Local])
def test_leap_boundaries_and_mutation(fmt, cls):
    t = cls(
        np.resize(
            [
                "2016-12-31T23:59:59.999999999",
                "2016-12-31T23:59:60",
                "2016-12-31T23:59:60.999999999",
                "2017-01-01T00:00:00",
            ],
            N,
        ),
        scale="utc",
        precision=9,
    )
    t.format = fmt

    def exercise():
        x = t.copy()
        first = x.tdb
        before = state(first)
        x[0] = x[1]
        second = x.tdb
        assert first is not second
        return before, state(second), state(x), state(first), second.isot.tobytes()

    value, log = compare(exercise, "utctdb", scope=cls is Time)
    assert len(value) == 5 and not log


@pytest.mark.parametrize("scale", ["utc", "tt", "tdb"])
def test_exact_pair_identity_all_leaps_and_neighbors(scale):
    leaps = erfa.leap_seconds.get()
    leaps = leaps[leaps["year"] >= 1973]
    _, mjd, _ = erfa.ufunc.cal2jd(leaps["year"], leaps["month"], 1)
    days = np.repeat(mjd + 2400000.0, 8)
    frac = np.tile(
        [
            0.0,
            -0.0,
            0.125,
            np.nextafter(0.125, 1.0),
            -0.5,
            0.5,
            0.5 - 1 / 86401,
            np.nextafter(0.5, 0.0),
        ],
        len(leaps),
    )
    i = np.random.default_rng(604).permutation(np.arange(8203)) % len(days)
    t = Time(days[i], format="jd", scale=scale)
    t._time.jd2[:] = frac[i]
    end = "utc" if scale == "tdb" else "tdb"
    value, log = compare(lambda: state(getattr(t.replicate(), end)), scale + end)
    assert value[2] == end and not log


@pytest.mark.parametrize(
    "case",
    [
        "short",
        "unique",
        "near",
        "array",
        "mask",
        "strided",
        "custom",
        "given",
        "cached",
        "dubious",
        "early",
        "nan",
        "badformat",
        "override",
        "hops",
        "erfa",
        "strict",
        "worker",
    ],
)
def test_delegate_and_warnings(case, monkeypatch):
    class Custom(Time):
        pass

    dates = np.full(N, 57100.0)
    location = None
    if case == "short":
        dates = dates[:-1]
    if case == "unique":
        dates += np.arange(N) * 1e-5
    if case == "near":
        dates[: N // 4 + 1] += np.arange(N // 4 + 1)
    if case == "array":
        location = EarthLocation.from_geocentric(np.full(N, 6378.0), 0.0, 0.0, unit=u.km)
    if case == "mask":
        dates = np.ma.array(dates, mask=np.arange(N) % 35 == 0)
    if case == "dubious":
        dates[-353:] = 70000.0
    if case == "early":
        dates[-1] = 40000.0
    t = (Custom if case == "custom" else Time)(dates, format="mjd", scale="tt", location=location)
    if case == "nan":
        t._time.jd2[-1] = np.nan
    if case == "strided":
        t = Time(np.full(N * 2, 57100.0), format="mjd", scale="tt")[::2]
    if case == "given":
        t.delta_tdb_tt = np.linspace(-1, 1, N) * u.s
    if case == "cached":
        _ = t.delta_tdb_tt
    if case == "badformat":
        t.format = "byear"
    if case == "override":
        monkeypatch.setattr(
            Time, "_get_delta_tdb_tt", lambda *_: (_ for _ in ()).throw(RuntimeError("user offset"))
        )
    if case == "hops":
        monkeypatch.setitem(core.MULTI_HOPS, ("tdb", "tt"), ("tai",))
    if case == "erfa":
        old = erfa.dtdb
        monkeypatch.setattr(erfa, "dtdb", lambda *args: old(*args) + 0.125)

    def exercise():
        def convert():
            return state(t.replicate().tdb)

        if case == "strict":
            with np.errstate(all="raise"):
                return convert()
        if case == "worker":
            with ThreadPoolExecutor(1) as pool:
                return pool.submit(copy_context().run, convert).result()
        return convert()

    value, log = compare(exercise)
    if case == "dubious":
        assert log and any("353" in w[1] for w in log)
    elif case == "override":
        assert value == (RuntimeError, "user offset")
    elif case != "hops":
        assert len(value) > 2


def test_raw_exact_matching_and_guard_limits():
    rng = np.random.default_rng(90)
    for n in (16, N, 8195, 262148):
        size = min(n // 4, 65536)
        keys = rng.permutation(np.arange(n) % size)
        days = 2451545.0 + (keys % 2)
        frac = (keys // 2) * 1e-9
        first, labels = _native.exposure_index(days, frac)
        np.testing.assert_array_equal(days[first][labels], days)
        np.testing.assert_array_equal(frac[first][labels], frac)
        assert len(first) == size and np.all(first[1:] > first[:-1])
        assert np.all(first[labels] <= np.arange(n))
        frac[-1] = 0.25
        assert _native.exposure_index(days, frac) is None
    a = np.full(N, 2451545.0)
    b = np.resize([0.0, -0.0, 0.125, np.nextafter(0.125, 1.0)], N)
    first, labels = _native.exposure_index(a, b)
    assert first.tolist() == [0, 1, 2, 3]
    assert b[first][labels].tobytes() == b.tobytes()
    for arr, bad in (
        (a, 2441319.0),
        (a, 2461406.0),
        (a, 2451545.125),
        (a, np.inf),
        (b, 0.50000001),
        (b, 2.0**-201),
        (b, np.nan),
    ):
        old = arr[-1]
        arr[-1] = bad
        assert _native.exposure_index(a, b) is None
        arr[-1] = old
    with pytest.raises(ValueError, match="dimensions"):
        _native.exposure_index(a, b[:-1])
    with pytest.raises(ValueError, match="dimensions"):
        _native.exposure_index(a, b.reshape(64, 64))


@pytest.mark.parametrize("name", ["mjd", "jd"])
@pytest.mark.parametrize("scale", [None, "tt", "utc", "tdb", "local"])
@pytest.mark.parametrize("dims", [(4096,), (4, 16, 64), (2, 2, 2, 2, 2, 130)])
def test_julian_input_words_and_state(name, scale, dims):
    rng = np.random.default_rng(227)
    count = int(np.prod(dims))
    base = rng.integers(-100000, 3000000, count).astype(float) + 0.5
    base[:8] = [0.0, -0.0, 0.5, -0.5, 2400000.0, -2400000.5, 2**41, -(2**41)]
    base[8::3] = np.nextafter(base[8::3], -np.inf)
    base[9::3] = np.nextafter(base[9::3], np.inf)
    base[10::3] = rng.uniform(-(2**40), 2**40, base[10::3].size)
    a = base.reshape(dims)
    a.flags.writeable = False
    before = snapshot(a)

    def convert(cls):
        t = cls(a, format=name, scale=scale, precision=4)
        assert not np.shares_memory(a, t._time.jd1)
        return state(t)[1:], snapshot(t.value), snapshot(t.jd), snapshot(t.mjd)

    expected = convert(Time)
    with r.capture_dispatch() as counts:
        got = convert(Local)
    assert got == expected and before == snapshot(a)
    assert counts["time.input", "rust", name] == 1


@pytest.mark.parametrize(
    "case",
    [
        "nan",
        "inf",
        "tiny",
        "huge",
        "second",
        "precision",
        "format",
        "scale",
        "mask",
        "short",
        "custom",
        "numeric",
        "method",
        "disabled",
        "policy",
    ],
)
def test_julian_input_delegation(case, monkeypatch):
    from astropy.time import formats

    opts = dict(format="mjd")
    a = np.full(N, 56789.0)
    if case in ("nan", "inf", "tiny", "huge"):
        a[-1] = {"nan": np.nan, "inf": np.inf, "tiny": 1e-75, "huge": 1e30}[case]
    elif case == "second":
        opts["val2"] = np.full(N, 1.0e-9)
    elif case == "precision":
        opts["precision"] = 10
    elif case == "format":
        opts["in_subfmt"] = "str"
    elif case == "scale":
        opts["scale"] = "bad"
    elif case == "mask":
        a = np.ma.array(a, mask=np.arange(N) % 11 == 0)
    elif case == "short":
        a = a[:-1]
    elif case == "custom":

        class Replacement(formats.TimeMJD):
            pass

        monkeypatch.setitem(Time.FORMATS, "mjd", Replacement)
    elif case == "numeric":
        opts["out_subfmt"] = "long"
    elif case == "method":
        old = formats.TimeMJD.set_jds
        monkeypatch.setattr(formats.TimeMJD, "set_jds", lambda self, x, y: old(self, x + 1.0, y))

    def call(cls):
        return state(cls(a, **opts))[1:]

    with np.errstate(invalid="raise" if case == "policy" else "warn"):
        expected = observe(lambda: call(Time))
        with (
            r.capture_dispatch() as counts,
            r.use_backend("astropy" if case == "disabled" else "auto"),
        ):
            actual = observe(lambda: call(Local))
    assert actual == expected and counts["time.input", "rust", "mjd"] == 0
