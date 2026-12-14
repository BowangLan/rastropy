"""Differential behavior of observer positions and apparent sidereal time."""

import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import astropy
import erfa
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import EarthLocation, SkyCoord, solar_system_ephemeris
from astropy.coordinates.erfa_astrom import ErfaAstromInterpolator, erfa_astrom
from astropy.time import Time, TimeDelta
from astropy.utils import iers

import rastropy as r
from rastropy import _native
from rastropy.time import Time as Local
from rastropy.time import _observer, _scales

N = 4096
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


def site():
    return EarthLocation.from_geodetic(-70.402 * u.deg, -24.625 * u.deg, 2635 * u.m)


def dates(shape):
    a = np.array(
        [
            56000.0,
            56686.27,
            57753.0,
            57753.5,
            np.nextafter(57754.0, 0.0),
            57754.0,
            np.nextafter(57754.0, np.inf),
            59234.25556,
        ]
    )
    return np.resize(a, shape)


def sky(shape):
    if shape == ():
        return SkyCoord(350.23, -20.79, unit="deg")
    k = np.arange(np.prod(shape), dtype=float).reshape(shape)
    return SkyCoord((k * 2.75) % 360, (k * 1.123) % 180 - 90, unit="deg")


def image(a):
    return (
        type(a),
        type(a.base),
        a.shape,
        a.strides,
        a.dtype.str,
        a.flags.writeable,
        a.flags.owndata,
        np.asarray(a).tobytes(),
    )


def words(t):
    return (
        t.scale,
        t.format,
        t.precision,
        t.in_subfmt,
        t.out_subfmt,
        t.writeable,
        image(t.jd1),
        image(t.jd2),
        image(t.mask),
        tuple(vars(t)),
        tuple(
            (name, image(vars(t)[name]))
            for name in ("_delta_tdb_tt", "_delta_ut1_utc")
            if name in vars(t)
        ),
    )


def state(t):
    return (
        words(t),
        tuple((k, image(v) if isinstance(v, np.ndarray) else tuple(v)) for k, v in t.cache.items()),
        tuple(
            (k, value is t, value.location is t.location, words(value))
            for k, value in t.cache["scale"].items()
        ),
    )


def outcome(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            value = fn()
        except Exception as exc:
            value = (type(exc), exc.args, str(exc))
    return value, [(w.category, str(w.message)) for w in seen]


def api(cls):
    return r.accelerate_time_scales() if cls is Time else nullcontext()


def used(hits, op):
    return [k[2] for k in hits if k[:2] == ("time." + op, "rust")]


def compare(cls, run):
    with r.use_backend("astropy"):
        expected = run(Time)
    with api(cls), r.capture_dispatch() as hits:
        observed = run(cls)
    assert observed == expected
    return hits


@pytest.mark.parametrize("cls", [Local, Time])
@pytest.mark.parametrize("kind", ["barycentric", "heliocentric"])
@pytest.mark.parametrize("scale", ["utc", "tai", "tt", "tdb"])
@pytest.mark.parametrize("layout", ["vector", "scalar"])
def test_correction_trajectory(cls, kind, scale, layout):
    shape = (N + 3,) if layout == "vector" else (2, 4, 512)
    loc = site()
    explicit = layout == "scalar"
    raw = dates(shape)
    before = image(raw)

    def run(ctor):
        pos = sky(() if explicit else shape)
        t = ctor(raw, format="mjd", scale=scale, location=None if explicit else loc, precision=8)

        def call():
            return t.light_travel_time(
                pos,
                kind.upper(),
                location=loc if explicit else None,
                ephemeris="builtin" if explicit else None,
            )

        d, seen = outcome(call)
        assert isinstance(d, TimeDelta)
        assert d.writeable and d.shape == t.shape and d.scale == "tdb"
        assert not np.shares_memory(d.jd2, t.jd2)
        assert solar_system_ephemeris.get() == "builtin"
        if not explicit:
            assert d.jd2.flat[0] != d.jd2.flat[8]
        before_read = state(t)
        times = t.tdb + d
        assert times.__class__ is ctor
        return (
            seen,
            words(d),
            before_read,
            state(t),
            words(times),
            image(times.mjd),
            tuple(pos.cache),
            image(pos.ra),
            image(pos.dec),
        )

    hits = compare(cls, run)
    assert used(hits, "light_travel_time") == [kind]
    assert image(raw) == before


@pytest.mark.parametrize("cls", [Time, Local])
@pytest.mark.parametrize("kind", ["barycentric", "heliocentric"])
def test_leap_cache_and_repeated_access(cls, kind):
    def run(ctor):
        loc = EarthLocation.from_geocentric(0.0, 0.0, 0.0, u.m)
        values = np.resize(["2016-12-31T23:59:59", "2016-12-31T23:59:60", "2017-01-01T00:00:00"], N)
        t = ctor(values, format="isot", scale="utc", location=loc)
        t.format = "mjd"
        pos = sky((N,))
        cached = t.tdb
        first = t.light_travel_time(pos, kind)
        initial = words(first)
        first[0] = TimeDelta(0.0, format="sec", scale="tdb")
        again = t.light_travel_time(pos, kind)
        assert not np.shares_memory(first.jd2, again.jd2)
        assert words(again) == initial and cached is t.tdb
        assert not t.writeable
        with pytest.raises(ValueError, match="read-only"):
            t[0] = t[1]
        t.writeable = True
        t[0] = t[1]
        assert cached is not t.tdb
        return initial, words(t.light_travel_time(pos, kind)), state(t)

    hits = compare(cls, run)
    assert hits[("time.light_travel_time", "rust", kind)] == 3


@pytest.mark.parametrize("cls", [Local, Time])
@pytest.mark.parametrize("longitude", [None, "greenwich", "tio", 123.75, site()])
@pytest.mark.parametrize(
    ("model", "name"),
    [(None, "gst06a"), ("IAU2000A", "gst00a"), ("IAU2000B", "gst00b"), ("IAU1994", "gst94")],
)
def test_sidereal_all_models(cls, longitude, model, name):
    def run(ctor):
        values = dates((4, 1024))
        t = ctor(values, format="mjd", scale="utc", location=site())
        result = t.sidereal_time("apparent", longitude=longitude, model=model)
        return image(result), result.unit, image(np.asarray(result.wrap_angle.value)), state(t)

    hits = compare(cls, run)
    assert used(hits, "sidereal_time") == [name]


@pytest.mark.parametrize("cls", [Time, Local])
@pytest.mark.parametrize(
    "fault",
    [
        "model",
        "kind",
        "missing",
        "bad_site",
        "wrong_frame",
        "shape",
        "small",
        "range",
        "disabled",
        "distinct",
        "context",
        "numpy",
        "custom",
        "lack_longitude",
        "delta",
    ],
)
def test_reference_dispatch_failures_and_fallbacks(cls, fault):
    n = N - 1 if fault == "small" else N

    def run(ctor):
        raw = dates(n)
        if fault == "range":
            raw[-1] = 39000.0
        if fault == "distinct":
            raw = np.linspace(58000, 59000, n)
        t = ctor(raw, format="mjd", scale="utc")
        s = sky((n - 1,) if fault == "shape" else ())
        loc = site()
        if fault == "delta":
            t.delta_ut1_utc = np.linspace(-0.6, 0.5, n)

        def call():
            if fault == "model":
                return t.sidereal_time("apparent", "greenwich", "bad")
            if fault == "lack_longitude":
                return t.sidereal_time("apparent")
            if fault == "kind":
                return t.light_travel_time(s, "not supported")
            if fault == "missing":
                return t.light_travel_time(s)
            if fault == "wrong_frame":
                return t.light_travel_time(s.galactic, location=loc)
            return t.light_travel_time(s, location=object() if fault == "bad_site" else loc)

        cm = {
            "numpy": np.errstate(invalid="raise"),
            "disabled": r.use_backend("astropy"),
            "custom": erfa_astrom.set(ErfaAstromInterpolator(300 * u.s))
            if fault == "custom"
            else nullcontext(),
        }.get(fault, nullcontext())
        with cm:
            result, seen = outcome(lambda: Context().run(call) if fault == "context" else call())
        if isinstance(result, TimeDelta):
            result = words(result)
        return result, seen, state(t)

    hits = compare(cls, run)
    assert not used(hits, "light_travel_time") and not used(hits, "sidereal_time")


@pytest.mark.parametrize("cls", [Time, Local])
@pytest.mark.parametrize("operation", ["delay", "sidereal"])
def test_independent_cached_time_words(cls, operation):
    def run(ctor):
        t = ctor(dates(N), format="mjd", scale="utc", location=site())
        tt = t.tt
        tt.writeable = True
        tt.jd2[-1] += 0.005
        tt.writeable = False
        if operation == "delay":
            return words(t.light_travel_time(sky(()))), state(t)
        return image(t.sidereal_time("apparent", "greenwich")), state(t)

    hits = compare(cls, run)
    assert not used(hits, "light_travel_time") and not used(hits, "sidereal_time")


def test_methods_ownership_and_thread():
    t = Time(dates(N), format="mjd", scale="utc")
    binding = (Time.light_travel_time, Time._call_erfa)

    def replacement(*args):
        raise ValueError("foreign")

    def run():
        with r.capture_dispatch() as h:
            t.sidereal_time("apparent", "greenwich")
            return used(h, "sidereal_time")

    try:
        with r.accelerate_time_scales():
            assert run() == ["gst06a"]
            assert not Context().run(run)
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert not pool.submit(copy_context().run, run).result()
            Time.light_travel_time = replacement
            Time._call_erfa = replacement
        assert Time.light_travel_time is replacement and Time._call_erfa is replacement
    finally:
        Time.light_travel_time, Time._call_erfa = binding


@pytest.mark.parametrize("shape", [(1,), (1, 2, 2), (2, 2, 2, 2, 2, 128), (65536,)])
def test_native_subset_extremes(shape):
    n = np.prod(shape)
    a = np.full(shape, 2457000.0)
    b = np.linspace(-0.5, 0.5, n).reshape(shape)
    labels = np.arange(n, dtype=np.uint16)
    first = np.arange(n, dtype=np.intp)
    d, f = _native.exposure_subset(first, labels, a, b)
    assert image(d.copy()) == image(a.ravel().copy())
    assert f.tobytes() == b.tobytes()
    assert _native.exposure_subset(first[::-1].copy() + n, labels, a, b) is None
    assert _native.exposure_subset(-first - 1, labels, a, b) is None
    with pytest.raises(ValueError, match="subset dimensions"):
        _native.exposure_subset(first, labels[:-1], a, b)


def test_status_and_replacement(monkeypatch):
    t = Local(dates(N), format="mjd", scale="utc", location=site())

    def bad(*a, **kw):
        raise LookupError("observer changed")

    monkeypatch.setattr(EarthLocation, "get_itrs", bad)
    with pytest.raises(ValueError, match="valid .*get_itrs"):
        t.light_travel_time(sky(()))
    assert not _observer._standard_dependencies()
    monkeypatch.setattr(_native, "exposure_subset", bad)
    assert not _scales._grouping_enabled()


@pytest.mark.parametrize("cls", [Local, Time])
@pytest.mark.parametrize(
    "start,stop",
    [(a, b) for scale in ("utc", "tai", "tt") for a, b in ((scale, "ut1"), ("ut1", scale))],
)
@pytest.mark.parametrize("shape", [(4097,), (16, 256), (2, 2, 2, 2, 2, 129)])
def test_ut1_direction_and_state(cls, start, stop, shape):
    def run(ctor):
        t = ctor(dates(shape), format="mjd", scale=start, location=site())
        fmt = t.mjd
        orig = state(t)
        y = getattr(t, stop)
        assert y is getattr(t, stop)
        assert fmt is t.mjd
        assert not y.writeable and y._delta_ut1_utc.flags.writeable
        assert y.delta_ut1_utc is y._delta_ut1_utc
        out = words(y)
        assert not any(np.shares_memory(y._delta_ut1_utc, x) for x in (y.jd1, y.jd2))
        del t.cache
        other = getattr(t, stop)
        assert y is not other
        assert not np.shares_memory(y._delta_ut1_utc, other._delta_ut1_utc)
        return orig, out, state(t), words(other)

    hits = compare(cls, run)
    assert hits[("time.scale", "rust", start + stop)] == 2


@pytest.mark.parametrize("cls", [Time, Local])
@pytest.mark.parametrize(
    "which", ["before", "index", "small", "masked", "offset", "tweak", "backend"]
)
def test_ut1_rejected(cls, which, monkeypatch):
    values = dates(N)
    if which == "before":
        values[-1] = 40000.0
    if which == "index":
        values = np.linspace(57000, 58000, N)
    if which == "small":
        values = values[:-1]
    if which == "masked":
        values = np.ma.MaskedArray(values, mask=np.arange(N) % 7 == 0)
    if which == "tweak":
        fn = iers.IERS_Auto.ut1_utc
        monkeypatch.setattr(iers.IERS_Auto, "ut1_utc", lambda self, *a, **k: fn(self, *a, **k))

    def run(ctor):
        t = ctor(values, format="mjd", scale="utc")
        if which == "offset":
            t.delta_ut1_utc = np.linspace(-0.45, 0.41, N)
        with r.use_backend("astropy") if which == "backend" else nullcontext():
            result, seen = outcome(lambda: t.ut1)
        if isinstance(result, Time):
            result = (
                image(np.asarray(result.jd1)),
                image(np.asarray(result.jd2)),
                image(result.mask),
            )
        return result, seen

    assert "utcut1" not in used(compare(cls, run), "scale")


def test_distinct_input_exact_ties_and_bad_plan():
    a = np.full((32, 128), 2458000.0)
    b = np.zeros_like(a)
    b.flat[1::2] = -0.0
    first, labels = _native.exposure_index(a, b)
    assert first.tolist() == [0, 1]
    assert np.array_equal(labels, np.arange(a.size) % 2)
    d, f = _native.exposure_subset(first, labels, a, b)
    assert d.tolist() == [2458000.0, 2458000.0]
    assert f.view("u8").tolist() == [0, 1 << 63]
    for word in (-0.0, 2**-200, np.nan, np.inf, -np.inf):
        changed = b.copy()
        changed.flat[-2] = word
        assert _native.exposure_subset(first, labels, a, changed) is None
    labels[-1] = 65535
    assert _native.exposure_subset(first, labels, a, b) is None


@pytest.mark.parametrize("cls", [Local, Time])
@pytest.mark.parametrize(
    "fault", ["bad_date", "empty", "reverse", "mask", "site_array", "provider", "excess", "error"]
)
def test_observer_boundaries(cls, fault, monkeypatch):
    if fault == "provider":
        real = erfa.epv00
        monkeypatch.setattr(erfa, "epv00", lambda a, b: real(a, b))

    def run(ctor):
        place = site()
        raw = dates(N)
        if fault == "empty":
            raw = raw[:0]
        if fault == "bad_date":
            raw[-1] = 39100.0
        if fault == "mask":
            raw = np.ma.MaskedArray(raw, mask=np.arange(N) % 13 == 0)
        if fault == "excess":
            raw[: N // 4 + 1] = np.arange(N // 4 + 1) + 55000.0
        if fault == "site_array":
            place = EarthLocation.from_geodetic(np.linspace(11, 14, N) * u.deg, 25 * u.deg)
        t = ctor(raw, format="mjd", scale="utc", location=place)
        if fault == "reverse":
            t = t[::-1]
        pos = sky(())
        d, seen = outcome(
            lambda: t.light_travel_time(pos, kind="bad" if fault == "error" else "barycentric")
        )
        if fault == "error":
            assert d[0] is ValueError and "heliocentric" in d[2]
            assert t.writeable
        elif fault in ("provider", "excess", "reverse", "site_array"):
            assert type(d) is TimeDelta and not t.writeable
        if type(d) is TimeDelta:
            d = (
                image(np.asarray(d.jd1)),
                image(np.asarray(d.jd2)),
                image(d.mask),
                d.scale,
                d.format,
            )
        return d, seen, t.writeable, list(t.cache.get("scale", {}))

    assert not used(compare(cls, run), "light_travel_time")


@pytest.mark.parametrize("cls", [Local, Time])
@pytest.mark.parametrize("single", [False, True])
def test_official_table_and_same_epoch(cls, single):
    t0 = iers.IERS_B.open(iers.IERS_B_FILE)

    def run(ctor):
        t = ctor(np.full(N, 56687.125) if single else dates(N), format="mjd", scale="utc")
        with iers.earth_orientation_table.set(t0):
            d = t.light_travel_time(sky((N,)), location=site())
            z = t.sidereal_time("apparent", "greenwich")
        return words(d), image(z), state(t)

    hits = compare(cls, run)
    assert used(hits, "light_travel_time") == ["barycentric"]
    assert used(hits, "sidereal_time") == ["gst06a"]
