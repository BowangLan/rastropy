"""Differential checks of geocentric and site-specific solar-system observations."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context

import erfa
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import EarthLocation, get_body, get_body_barycentric_posvel, solar_system
from astropy.time import Time
from astropy.utils import iers

import rastropy as r
from rastropy import _bodies, _native
from rastropy.coordinates import get_body as direct
from rastropy.coordinates.solar_system import get_body as deep
from rastropy.time import Time as LocalTime


def array(a):
    return (
        type(a),
        str(getattr(a, "unit", "")),
        a.shape,
        a.strides,
        a.flags.num,
        a.dtype,
        np.asarray(a).tobytes(),
        a.mask.tobytes() if hasattr(a, "mask") else None,
    )


def vector(v):
    return type(v), tuple((k, array(getattr(v, k))) for k in v.components)


def time_state(t):
    return (
        type(t),
        t.scale,
        t.precision,
        t.format,
        t.writeable,
        array(t.jd1),
        array(t.jd2),
        tuple((k, tuple(v)) for k, v in t.cache.items()),
        tuple(
            (name, array(clock.jd1), array(clock.jd2))
            for name, clock in t.cache.get("scale", {}).items()
        ),
        tuple((k, array(v)) for k, v in vars(t).items() if k.startswith("_delta_")),
    )


def observed(fn, body, t, location=None, ephemeris=None):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            c = fn(body, t, location=location, ephemeris=ephemeris)
        except (ValueError, KeyError, TypeError, AttributeError, erfa.ErfaError) as exc:
            result = type(exc), exc.args
        else:
            result = (
                type(c),
                type(c.frame),
                c.frame.representation_type,
                tuple(c.frame._attr_names_with_defaults),
                tuple(c.frame.cache),
                vector(c.data),
                vector(c.obsgeoloc),
                vector(c.obsgeovel),
                c.obstime is t,
                time_state(c.obstime),
                array(c.cartesian.xyz),
                array(c.ra),
                array(c.dec),
                array(c.distance),
            )
    return result, time_state(t), [(w.category, str(w.message)) for w in seen]


def times(cls=Time, scale="utc", shape=(256,)):
    mjds = np.array([56686.27193256, 57600.0, 57753.999995, 57754.0, 57754.1])
    return cls(np.resize(mjds, shape), format="mjd", scale=scale, precision=7)


@pytest.mark.parametrize("clock", [Time, LocalTime])
@pytest.mark.parametrize("scale", ["utc", "tt", "tai", "tdb"])
@pytest.mark.parametrize("body", ["Moon", "SUN"])
@pytest.mark.parametrize("shape", [(257,), (16, 16), (11, 3, 8)])
def test_body_routes(clock, scale, body, shape):
    assert direct is deep and inspect.signature(get_body) == inspect.signature(direct)
    expected = observed(get_body, body, times(clock, scale, shape))
    for fn, scope, reason in [
        (direct, nullcontext, "geocentric"),
        (get_body, r.accelerate_observing, "light time"),
    ]:
        with r.capture_dispatch() as calls, scope():
            actual = observed(fn, body, times(clock, scale, shape), ephemeris="builtin")
        assert actual == expected
        assert calls["coordinates.get_body", "rust", reason] == 1


@pytest.mark.parametrize(
    "n,distinct,active",
    [
        (255, 1, False),
        (256, 1, True),
        (256, 128, True),
        (256, 129, False),
        (257, 128, True),
        (512, 512, False),
    ],
)
def test_date_thresholds(n, distinct, active):
    def make():
        return Time(np.resize(np.arange(distinct) / 65536, n) + 57000.0, format="mjd")

    expected = observed(get_body, "moon", make())
    with r.capture_dispatch() as calls:
        assert observed(direct, "moon", make()) == expected
    assert calls["coordinates.get_body", "rust", "geocentric"] == int(active)


@pytest.mark.parametrize("longitude", [-105.82, 149.066])
@pytest.mark.parametrize("location_kind", ["explicit", "clock"])
def test_site_and_velocity(longitude, location_kind):
    site = EarthLocation.from_geodetic(longitude, 32.78, 2788 * u.m)

    def compute(fn):
        t = times(shape=(13, 20))
        if location_kind == "clock":
            t = Time(t, location=site)
        return observed(fn, "moon", t, site if location_kind == "explicit" else None)

    with iers.conf.set_temp("auto_download", False):
        expected = compute(get_body)
        assert compute(direct) == expected
        with r.capture_dispatch() as calls, r.accelerate_observing():
            assert compute(get_body) == expected
        assert calls["coordinates.get_body", "rust", "light time"] == 1


@pytest.mark.parametrize(
    "kind",
    [
        "masked",
        "slice",
        "unique",
        "old",
        "future",
        "fraction",
        "custom_delta",
        "bad_body",
        "planet",
        "off",
        "fenv",
        "subclass",
        "axis",
        "clock_binding",
        "kernel",
        "corrupt_cache",
    ],
)
def test_fallback_preserves_observations(kind, monkeypatch):
    class Special(Time):
        pass

    def make():
        x = times()
        if kind == "masked":
            x[13] = np.ma.masked
        elif kind == "slice":
            x = x[::-1]
        elif kind == "unique":
            x = Time(58000.0 + np.arange(256) / 256, format="mjd")
        elif kind in ("old", "future"):
            x = Time(np.full(256, 39000.0 if kind == "old" else 69800.0), format="mjd")
        elif kind == "fraction":
            x = times(scale="tdb")
            x._time.jd2[0] = np.nextafter(0.0, 1.0)
        elif kind == "custom_delta":
            x = times(scale="tt")
            x.delta_tdb_tt = np.linspace(-0.001, 0.001, 256)
        elif kind == "corrupt_cache":
            x.tdb.writeable = True
            x.tdb._time.jd2[0] += 0.01
        elif kind == "subclass":
            x = Special(x)
        elif kind == "axis":
            x = x.reshape(4, 4, 4, 4)
        return x

    body = {"bad_body": "unknown", "planet": "saturn"}.get(kind, "moon")
    expected = observed(get_body, body, make())
    if kind == "off":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    if kind == "kernel":
        monkeypatch.setattr(_native, "epoch_rows", None)
    if kind == "clock_binding":
        fn = solar_system.get_jd12
        monkeypatch.setattr(solar_system, "get_jd12", lambda *a: fn(*a))
    with r.capture_dispatch() as calls, np.errstate(over="raise" if kind == "fenv" else "warn"):
        assert observed(direct, body, make()) == expected
        with r.accelerate_observing():
            assert observed(get_body, body, make()) == expected
    assert not any(k[0] == "coordinates.get_body" for k in calls)


def test_lunar_velocity_output_ownership():
    t = times()
    p, v = get_body_barycentric_posvel("moon", t)
    expected = vector(p), vector(v)
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        for _ in range(2):
            p, v = get_body_barycentric_posvel("moon", t)
            assert (vector(p), vector(v)) == expected
            p.x[0] = 0.0 * u.au
            v.y[-1] = 0.0 * u.au / u.day
    assert calls["observing.moon98", "rust", "subset"] == 1
    assert calls["observing.moon98", "rust", "reuse"] == 1


def test_context_and_restoration(monkeypatch):
    original = solar_system._get_apparent_body_position
    expected = observed(get_body, "moon", times())
    with pytest.raises(KeyError), r.capture_dispatch() as calls, r.accelerate_observing():
        with r.use_backend("astropy"):
            assert observed(direct, "moon", times()) == expected
        assert Context().run(observed, get_body, "moon", times()) == expected
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(observed, get_body, "moon", times()).result() == expected
        assert not calls
        assert observed(get_body, "moon", times()) == expected
        assert calls["coordinates.get_body", "rust", "light time"] == 1
        get_body("invalid", times())
    assert solar_system._get_apparent_body_position is original
    with monkeypatch.context() as patch:
        patch.setattr(solar_system, "_get_apparent_body_position", original)
        with r.accelerate_observing():
            solar_system._get_apparent_body_position = None
        assert solar_system._get_apparent_body_position is None
    assert _bodies._POSITION is original


@pytest.mark.parametrize(
    "day,active",
    [
        (2441318.0, False),
        (2441319.0, True),
        (2461241.0, True),
        (2462135.0, True),
        (2462136.0, False),
        (2462140.0, False),
    ],
)
def test_leap_table_admission(day, active):
    def make():
        return Time(np.full((1, 256, 1), day), format="jd")

    expected = observed(get_body, "moon", make())
    with r.capture_dispatch() as calls:
        assert observed(direct, "moon", make()) == expected
    assert calls["coordinates.get_body", "rust", "geocentric"] == int(active)


def test_leap_second_and_one_ulp_neighbors():
    iso = ["2016-12-31T23:59:59", "2016-12-31T23:59:60", "2017-01-01T00:00:00"]

    def make():
        t = Time(np.resize(iso, (8, 32)), format="isot", scale="utc")
        t._time.jd2[0, 0] = np.nextafter(t._time.jd2[0, 0], 0.0)
        return t

    expected = observed(get_body, "moon", make())
    assert observed(direct, "moon", make()) == expected
    with r.accelerate_observing():
        assert observed(get_body, "moon", make()) == expected


def test_ordinary_repeated_calls_and_mutation():
    import pickle

    assert pickle.loads(pickle.dumps(direct)) is direct
    source = times()
    reference = times()
    for fn, scope in [(direct, nullcontext), (get_body, r.accelerate_observing)]:
        first = get_body("moon", reference)
        with scope():
            out = fn("moon", source)
            assert vector(out.data) == vector(first.data)
            out.data.lon[0] = 30 * u.deg
            assert vector(fn("moon", source).data) == vector(first.data)
            assert not np.shares_memory(out.obstime.jd1, source.jd1)
        for t in (source, reference):
            assert not t.writeable
            with pytest.raises(ValueError, match="read-only"):
                t[4] = t[5]
            t.writeable = True
            t[4] = t[5]
        with scope():
            actual = observed(fn, "moon", source)
        assert actual == observed(get_body, "moon", reference)
