"""Exact two-part date rows and observable Astropy frame behavior."""

import inspect
import pickle
import subprocess
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import erfa
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import GCRS, AltAz, EarthLocation, SkyCoord, get_sun
from astropy.time import Time
from astropy.utils import iers

import rastropy as r
from rastropy import _native, _observing
from rastropy.coordinates import get_sun as direct
from rastropy.coordinates.funcs import get_sun as deep
from rastropy.time import Time as LocalTime


def state(array):
    return (
        type(array),
        array.dtype,
        array.shape,
        array.strides,
        array.flags.num,
        array.base is None,
        np.asarray(array).tobytes(),
        np.asarray(array.mask).tobytes() if hasattr(array, "mask") else None,
    )


def unpack(x):
    return x if type(x) is tuple else (x,)


def observed(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = tuple(state(v) for v in unpack(fn(*args, **kwargs)))
        except (ValueError, TypeError, erfa.ErfaError, FloatingPointError) as exc:
            result = (type(exc), str(exc))
    return result, [(w.category, str(w.message)) for w in caught]


def sample(shape):
    n = int(np.prod(shape))
    days = np.resize(np.array([2415386.0, 2451545.0, 2487703.0, 2451545.0]), n).reshape(shape)
    parts = np.resize(np.array([-0.0, 0.0, -0.5, 0.5, 0.125, np.nextafter(0.125, 1.0)]), n).reshape(
        shape
    )
    return days, parts


@pytest.mark.parametrize("fn", _observing._NAMES)
@pytest.mark.parametrize(
    "shape", [(64,), (1, 64), (48, 1), (3, 5, 4), (1, 1, 31), (2, 3, 5), (128,), (4097,)]
)
def test_order_and_private_storage(fn, shape):
    original = getattr(erfa, fn)
    a, b = sample(shape)
    a.flags.writeable = b.flags.writeable = False
    expected = observed(original, a, b)
    before = state(a), state(b)
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        wrapped = getattr(erfa, fn)
        assert inspect.signature(wrapped) == inspect.signature(original)
        out = wrapped(a, b)
        assert (tuple(state(x) for x in unpack(out)), []) == expected
        for array in unpack(out):
            array.view(np.uint8).fill(0)
        assert observed(wrapped, a, b) == expected
        permuted = (a.ravel()[::-1].copy(), b.ravel()[::-1].copy())
        assert observed(wrapped, *permuted) == observed(original, *permuted)
        assert calls["observing." + fn, "rust", "subset"] == 1
        assert calls["observing." + fn, "rust", "reuse"] == 2
    assert (state(a), state(b)) == before
    assert getattr(erfa, fn) is original


@pytest.mark.parametrize("fn", _observing._NAMES)
def test_first_call_all_distinct_then_partial_overlap(fn):
    original = getattr(erfa, fn)
    day = np.full(80, 2451545.0)
    frac = np.arange(80) / 256
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        wrapped = getattr(erfa, fn)
        cold = wrapped(day, frac)
        assert tuple(state(x) for x in unpack(cold)) == observed(original, day, frac)[0]
        for array in unpack(cold):
            array.view(np.uint8).fill(255)
        day[17:56] += 1
        frac[2:4] = [-0.0, 0.0]
        assert observed(wrapped, day, frac) == observed(original, day, frac)
        assert observed(wrapped, day, frac) == observed(original, day, frac)
    assert calls["observing." + fn, "astropy", "cold"] == 1
    assert calls["observing." + fn, "rust", "subset"] == 1
    assert calls["observing." + fn, "rust", "reuse"] == 1


@pytest.mark.parametrize("fn", _observing._NAMES)
@pytest.mark.parametrize(
    "case",
    [
        "label",
        "tiny",
        "range",
        "inf",
        "nan",
        "low",
        "high",
        "broadcast",
        "rank",
        "metadata",
        "stride",
        "fortran",
        "float32",
        "endian",
        "signature",
        "shape",
        "errors",
        "off",
        "context",
        "unbound",
    ],
)
def test_literal_fallback(fn, case, monkeypatch):
    original = getattr(erfa, fn)
    a, b = sample((72,))
    kwargs = {}
    if case == "label":
        a[11] = 2451545.5
    elif case == "tiny":
        b[3] = np.nextafter(0.0, 1.0)
    elif case == "range":
        b[-1] = 0.50001
    elif case == "inf":
        # Invalid fractions can cause ERFA's angle normalization to overflow.
        b[-1] = np.inf
    elif case == "nan":
        b[-1] = np.nan
    elif case == "low":
        a[1::3] = 2300000.0
    elif case == "high":
        a[1::3] = 2700000.0
    elif case == "broadcast":
        a = a[:1]
    elif case == "rank":
        a = a.reshape(1, 1, 1, 72)
        b = b.reshape(a.shape)
    elif case == "metadata":
        b = b.view(np.dtype(float, metadata={"label": "jd2"}))
    elif case == "stride":
        a = a[::-1]
    elif case == "fortran":
        a = np.asfortranarray(a.reshape(3, 24))
        b = b.reshape(3, 24)
    elif case == "float32":
        a = a.astype("f4")
    elif case == "endian":
        a = a.astype(">f8")
    elif case == "signature":
        kwargs = {"bad": True}
    elif case == "shape":
        b = b[1:]
    expected = observed(original, a, b, **kwargs)
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        wrapped = getattr(erfa, fn)
        if case == "unbound":
            monkeypatch.setattr(_native, "epoch_rows", None)
        if case == "off":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        if case == "errors":
            with np.errstate(over="raise"):
                actual = observed(wrapped, a, b)
        elif case == "context":
            actual = Context().run(observed, wrapped, a, b)
        else:
            actual = observed(wrapped, a, b, **kwargs)
        assert actual == expected
        assert not any(key[1] == "rust" for key in calls)


def test_scope_lifecycle_and_backend(monkeypatch):
    a, b = sample((101,))
    names = _observing._NAMES
    original = tuple(getattr(erfa, k) for k in names)
    expected = observed(original[0], a, b)
    with pytest.raises(LookupError), r.capture_dispatch() as calls:
        with r.accelerate_observing():
            wrapped = erfa.epv00
            ctx = copy_context()
            with r.accelerate_observing():
                assert erfa.epv00 is wrapped
                assert observed(wrapped, a, b) == expected
            with r.use_backend("astropy"):
                assert observed(wrapped, a, b) == expected
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert pool.submit(ctx.run, observed, wrapped, a, b).result() == expected
                with pytest.raises(RuntimeError, match="main thread"):
                    pool.submit(lambda: r.accelerate_observing().__enter__()).result()
            raise LookupError
    assert tuple(getattr(erfa, k) for k in names) == original
    assert ctx.run(observed, wrapped, a, b) == expected
    assert calls == {("observing.epv00", "rust", "subset"): 1}
    with r.use_backend("astropy"), r.accelerate_observing():
        assert erfa.epv00 is original[0]
    marker = object()
    with monkeypatch.context() as patch:
        patch.setattr(erfa, "epv00", marker)
        with r.accelerate_observing():
            assert erfa.pnm06a is original[1]
    try:
        with r.accelerate_observing():
            erfa.pnm06a = marker
        assert erfa.pnm06a is marker
    finally:
        erfa.pnm06a = original[1]


def test_changed_ufunc_and_shared_arrays(monkeypatch):
    a, b = sample((64,))
    called = []
    original = erfa.ufunc.epv00

    def replaced(*args, **kwargs):
        called.append(args)
        return original(*args, **kwargs)

    with r.accelerate_observing(), r.capture_dispatch() as calls:
        erfa.epv00(a, b)
        monkeypatch.setattr(erfa.ufunc, "epv00", replaced)
        erfa.epv00(a, b)
    assert len(called) == 1 and called[0][0] is a and called[0][1] is b
    assert calls == {("observing.epv00", "rust", "subset"): 1}


def sky_state(c):
    frame = c.frame
    return (
        type(c),
        type(frame),
        type(frame.data),
        frame.representation_type,
        tuple(
            (k, state(getattr(frame.data, k)), str(getattr(frame.data, k).unit))
            for k in frame.data.components
        ),
        tuple(frame.cache["representation"]),
        frame.obstime.format,
        frame.obstime.scale,
        state(frame.obstime.jd1),
        state(frame.obstime.jd2),
        frame.obstime.precision,
        state(c.cartesian.xyz),
    )


def time_state(t):
    return (
        state(t.jd1),
        state(t.jd2),
        t.precision,
        t.scale,
        t.format,
        tuple(sorted((k, tuple(sorted(map(str, v)))) for k, v in t.cache.items())),
        state(t._delta_tdb_tt) if hasattr(t, "_delta_tdb_tt") else None,
    )


@pytest.mark.parametrize("clock", [Time, LocalTime])
@pytest.mark.parametrize("scale", ["tt", "tdb", "tai", "utc"])
@pytest.mark.parametrize("shape", [(96,), (8, 12), (4, 2, 12)])
def test_direct_and_scoped_sun(clock, scale, shape):
    def make():
        t = clock(
            np.resize(np.array([57400.125, 57600.0, 57754.0, 58000.625]), 96).reshape(shape),
            format="mjd",
            scale=scale,
            precision=7,
        )
        if scale == "tt":
            t.delta_tdb_tt = np.resize([0.0, 1e-3, 1e-3], 96).reshape(shape)
        return t

    ref = make()
    expected = sky_state(get_sun(ref)), time_state(ref)
    with r.capture_dispatch() as calls:
        for fn in (deep, direct):
            t = make()
            out = fn(t)
            assert (sky_state(out), time_state(t)) == expected
        with r.accelerate_observing():
            for fn in (get_sun, direct):
                t = make()
                assert (sky_state(fn(t)), time_state(t)) == expected
    assert calls["coordinates.get_sun", "rust", "distinct TDB dates"] == 2
    assert calls["observing.epv00", "rust", "reuse"] == 1


@pytest.mark.parametrize(
    "case", ["scalar", "masked", "tiny", "distinct", "strided", "old", "backend", "changed"]
)
def test_direct_delegates(case, monkeypatch):
    t = Time(np.resize([2451545.0, 2451546.0], 80), format="jd", scale="tdb")
    if case == "scalar":
        t = t[0]
    elif case == "masked":
        t[3] = np.ma.masked
    elif case == "tiny":
        t = t[:63]
    elif case == "distinct":
        t = Time(np.arange(80.0) + 2451545, format="jd", scale="tdb")
    elif case == "strided":
        t = t[::-1]
    elif case == "old":
        t = Time(np.full(80, 2300000.0), format="jd", scale="tdb")
    elif case == "changed":
        original = erfa.ab
        received = []

        def custom(*args):
            received.append(len(args[0]))
            return original(*args)

        monkeypatch.setattr(erfa, "ab", custom)

    def run(fn):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            position = fn(t)
            result = position.cartesian.xyz
            return str(result.unit), state(result), [(w.category, str(w.message)) for w in caught]

    with r.capture_dispatch() as calls, r.use_backend("astropy" if case == "backend" else "auto"):
        assert run(direct) == run(get_sun)
    assert not calls
    if case == "changed":
        assert received == [80, 80]


def test_solar_public_alias_and_pickle():
    assert direct is deep
    assert pickle.loads(pickle.dumps(deep)) is direct


@pytest.mark.parametrize("sites", [1, 2])
@pytest.mark.parametrize("shape", [(128,), (16, 8), (4, 8, 4)])
def test_leap_second_utc_locations_and_obstime(sites, shape):
    # Identical UTC labels at two sites can have different TDB corrections.
    index = np.arange(128).reshape(shape) % sites
    loc = EarthLocation.from_geodetic(254.18 - index * 100, 32.78 - index * 45, 2798.0)
    labels = np.resize(["2016-12-31T23:59:59", "2016-12-31T23:59:60", "2017-01-01T00:00:00"], shape)

    def run(func):
        times = Time(labels, scale="utc", location=loc)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = func(times)
        return (
            sky_state(result),
            time_state(times),
            time_state(times.tdb),
            result.obstime is times,
            state(result.obstime.location),
            [(w.category, str(w.message)) for w in caught],
        )

    with iers.conf.set_temp("auto_download", False):
        expected = run(get_sun)
        with r.capture_dispatch() as calls:
            assert run(direct) == expected
        assert calls["coordinates.get_sun", "rust", "distinct TDB dates"] == 1


@pytest.mark.parametrize("unique", [1, 2, 31, 32, 33, 64])
def test_direct_repetition_boundary_and_independent_rows(unique):
    # Include near-neighbours below one ulp of a summed date.
    rng = np.random.default_rng(82165)
    days = rng.integers(2415386, 2487704, size=unique).astype(float)
    parts = rng.uniform(-0.49, 0.49, size=unique)
    if unique > 1:
        days[1] = days[0]
        parts[1] = np.nextafter(parts[0], 0.0)
    idx = rng.permutation(np.arange(64) % unique)
    t = Time(days[idx], parts[idx], format="jd", scale="tdb")
    expected = get_sun(t)
    with r.capture_dispatch() as calls:
        out = direct(t)
    assert sky_state(out) == sky_state(expected)
    assert calls["coordinates.get_sun", "rust", "distinct TDB dates"] == int(unique <= 32)
    out.data.distance[0] = 0.0 * u.au
    assert np.array_equal(out.data.distance[1:], expected.data.distance[1:])


def test_first_import_during_scope():
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            """
import erfa
import numpy as np
import rastropy as r
with r.accelerate_observing():
    from rastropy.time import Time, _observer
    from rastropy.coordinates import get_sun
    r.reuse_ephemerides()
    r.reuse_precession_nutation()
    assert erfa.epv00 is not erfa.core.epv00
for k, (fn, uf) in zip(_observer._REQUIRED, _observer._ERFA, strict=True):
    assert getattr(erfa, k) is fn
with r.reuse_ephemerides(), r.reuse_precession_nutation():
    pass
with r.capture_dispatch() as calls:
    get_sun(Time(np.full(128, 2451545.), format="jd", scale="tdb"))
assert calls["coordinates.get_sun", "rust", "distinct TDB dates"] == 1
""",
        ],
        check=True,
    )


def test_retention_at_capacity_and_eviction():
    # Isolate retention from the cost of 65k matrix evaluations.
    cache = {}

    def matrix(d, p):
        return np.stack((d, p), axis=-1)

    day = np.full(65536, 2451545.0)
    frac = np.arange(day.size) / 262144

    def check():
        result = _observing._evaluate("pnm06a", matrix, day, frac, cache)
        assert state(result) == state(matrix(day, frac))
        result.fill(0)

    check()
    assert cache["pnm06a"][0].size == 65536
    day[::2] += 1
    check()
    assert cache["pnm06a"][0].size == 32768
    check()
    assert cache["pnm06a"][0].size == 65536
    check()


@pytest.mark.parametrize("mode", ["altaz", "gcrs", "sun", "return", "site"])
def test_coordinate_paths(mode):
    place = EarthLocation.from_geodetic(254.18, 32.78, 2798.0)

    def run():
        values = np.resize([57753.999, 57754.0, 58001.125, 58001.126], 192)
        t = Time(values, scale="utc", format="mjd")
        frame = AltAz(obstime=t, location=place, pressure=810 * u.hPa)
        coords = SkyCoord(np.arange(192), np.linspace(-80.0, 80.0, 192), unit="deg")
        if mode == "site":
            xyz = place.get_gcrs_posvel(t)
            result = tuple(state(item.xyz) for item in xyz)
        elif mode == "return":
            observed = coords.transform_to(frame)
            result = state(observed.icrs.cartesian.xyz)
        elif mode == "sun":
            result = sky_state(get_sun(t).transform_to(frame))
        else:
            result = sky_state(coords.transform_to(frame if mode == "altaz" else GCRS(obstime=t)))
        return result, time_state(t)

    with iers.conf.set_temp("auto_download", False):
        expected = run()
        with r.accelerate_observing(), r.capture_dispatch() as calls:
            assert run() == expected
            assert any(k[1] == "rust" for k in calls)


def test_native_input_guards_and_capacity():
    fn = _native.epoch_rows
    a = np.full(65537, 2451545.0)
    b = np.arange(65537) / 262144
    empty = np.array([])
    assert fn(a, b, empty, empty) is None
    first, labels = fn(a[:-1], b[:-1], empty, empty)
    np.testing.assert_array_equal(first, np.arange(65536))
    np.testing.assert_array_equal(labels, first)
    assert fn(a, b[1:], empty, empty) is None
    assert fn(a, b, empty, b) is None
    assert fn(a, b, a[:2], b[:2]) is not None
    offset = np.ndarray(a.shape, dtype=float, buffer=bytearray(a.nbytes + 1), offset=1)
    offset[:] = a
    with pytest.raises((TypeError, ValueError)):
        fn(offset, b, empty, empty)
    with pytest.raises((TypeError, ValueError)):
        fn(a[::-1], b, empty, empty)
