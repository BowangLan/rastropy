"""Observable scale transitions, exact Julian parts and live leap-table behavior."""

import itertools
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
from astropy.coordinates import EarthLocation
from astropy.time import Time, TimeDelta, core, formats, utils
from astropy.utils import iers

import rastropy as r
from rastropy import _native
from rastropy.time import Time as Local

PAIRS = list(itertools.permutations(("utc", "tai", "tt"), 2))
N = 4096
pytestmark = pytest.mark.skipif(
    sys.version_info[:2] != (3, 12)
    or astropy.__version__ != "7.2.4"
    or erfa.__version__ != "2.0.1.5"
    or erfa.version.erfa_version != "2.0.1"
    or np.__version__ != "2.5.5"
    or not _native.short_stack_fp_supported(),
    reason="runtime outside numerical contract",
)


@pytest.fixture(autouse=True)
def offline():
    with iers.conf.set_temp("auto_download", False):
        yield


def snapshot(x):
    return (type(x), x.dtype, x.shape, x.strides, x.flags.num, type(x.base), x.tobytes())


def state(t):
    f = t._time
    return (
        type(t),
        type(f),
        t.scale,
        t.format,
        t.precision,
        t.in_subfmt,
        t.out_subfmt,
        t.writeable,
        t.shape,
        snapshot(f.jd1),
        snapshot(f.jd2),
        np.asarray(t.mask).tobytes(),
        repr(t.location),
        tuple(
            (k, snapshot(v) if isinstance(v, np.ndarray) else tuple(v)) for k, v in t.cache.items()
        ),
    )


def observation(f):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            result = f()
            error = None
        except Exception as exc:
            result = None
            error = (type(exc), str(exc))
        return result, error, [(w.category, str(w.message), w.filename, w.lineno) for w in seen]


def check(f, scoped=True):
    with r.use_backend("astropy"):
        wanted = observation(f)
    with r.capture_dispatch() as counts, r.accelerate_time_scales() if scoped else nullcontext():
        got = observation(f)
    assert got == wanted
    return counts, got


def reached(counts):
    return {
        reason for (key, backend, reason) in counts if key == "time.scale" and backend == "rust"
    }


@pytest.mark.parametrize("start,end", PAIRS)
@pytest.mark.parametrize("cls", [Time, Local])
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
def test_two_part_state_and_caching(start, end, cls, fmt):
    loc = EarthLocation.from_geodetic(10 * u.deg, -22 * u.deg, 1200 * u.m)
    x = cls(
        np.linspace(57752, 57755, N).reshape(64, 64),
        format="mjd",
        scale=start,
        location=loc,
        precision=7,
    )
    x.format = fmt

    def convert():
        t = x.replicate()
        before = state(t)
        y = getattr(t, end)
        assert y is getattr(t, end) and y is not t
        assert not y.writeable and t.writeable
        assert y.location is t.location
        assert not np.shares_memory(t._time.jd1, y._time.jd1)
        assert not np.shares_memory(t._time.jd2, y._time.jd2)
        res = (before, state(y), state(t), snapshot(y.jd), state(getattr(y, start)))
        del t.cache
        again = getattr(t, end)
        assert again is not y
        return res, state(again), state(t)

    counts, (_, err, ws) = check(convert, cls is Time)
    assert err is None and not ws
    assert reached(counts) == {start + end, end + start}


@pytest.mark.parametrize("start,end", PAIRS)
def test_boundary_parts_all_leaps_and_neighbors(start, end):
    changes = erfa.leap_seconds.get()
    years = changes["year"] >= 1973
    _, days, _ = erfa.ufunc.cal2jd(changes["year"][years], changes["month"][years], 1)
    targets = np.array([0.0, -0.0, -0.5, 0.5, 0.5 - 1 / 86401, 0.5 - 0.5 / 86401, 0.125, -0.25])
    shifts = (
        np.r_[0.0, 32.184, changes["tai_utc"][years], 32.184 + changes["tai_utc"][years]] / 86400
    )
    frac = np.r_[targets, shifts, -shifts, -0.5 + shifts, 0.5 - shifts]
    frac = np.r_[frac, np.nextafter(frac, -1), np.nextafter(frac, 1)]
    frac = frac[np.abs(frac) <= 0.5]
    noon = np.repeat((days + 2400000.0)[:, None] + np.arange(-1, 3), len(frac)).ravel()
    t = Time(noon, np.resize(frac, noon.size), format="jd", scale=start)

    def convert():
        return state(getattr(t.replicate(), end))

    counts, (_, err, _) = check(convert)
    assert err is None and reached(counts) == {start + end}


@pytest.mark.parametrize("cls", [Local, Time])
def test_leap_second_failure_and_recovery(cls):
    labels = [
        "2016-12-31T23:59:59.9",
        "2016-12-31T23:59:60",
        "2016-12-31T23:59:60.9",
        "2017-01-01T00:00:00",
    ]
    x = cls(np.resize(labels, N), format="isot", scale="utc", precision=9)

    def convert():
        a = x.replicate().tai
        b = a.utc
        strict = observation(lambda: b.to_datetime())
        assert strict[1][0] is ValueError
        return (
            state(a),
            state(b),
            strict,
            snapshot(b.isot),
            snapshot(b.to_datetime(leap_second_strict="silent")[:4].astype(str)),
        )

    counts, (_, err, _) = check(convert, cls is Time)
    assert err is None and reached(counts) == {"utctai", "taiutc"}


def test_live_leap_seconds_not_frozen():
    old = erfa.leap_seconds.get()
    expiration = erfa.leap_seconds._expires
    try:
        cases = []
        for table in (old, old[old["year"] < 2017], old):
            erfa.leap_seconds.set(table)

            def convert():
                t = Time(np.linspace(57753, 57755, N), format="mjd", scale="utc")
                return snapshot(t.tai.jd2), snapshot(t.tai.utc.jd2)

            counts, (result, error, _) = check(convert)
            assert error is None and reached(counts) == {"utctai", "taiutc"}
            cases.append(result)
        assert cases[0] == cases[2] and cases[0] != cases[1]
    finally:
        erfa.leap_seconds.set(old)
        erfa.leap_seconds._expires = expiration


@pytest.mark.parametrize("unit", ["s", "d", "h", "ms"])
@pytest.mark.parametrize("size", [4095, 4096, 65537])
def test_time_delta_plus_epoch_and_difference(unit, size):
    a = np.linspace(-502000.0, 502000.0, size) * u.Unit(unit)

    def convert():
        origin = Time(51910.0, 0.00074287037037037, format="mjd", scale="tt")
        delta = TimeDelta(a)
        tt = origin + delta
        return (
            state(tt),
            state(tt.utc),
            snapshot((tt - origin).sec),
            snapshot(delta.jd1),
            snapshot(delta.jd2),
        )

    counts, (_, err, _) = check(convert)
    assert err is None
    if size >= N:
        assert counts["time.day_frac", "rust", "1"]
    else:
        assert counts["time.day_array", "rust", "divide"]
        assert not any(op == "time.scale" or op == "time.day_frac" for op, _, _ in counts)


@pytest.mark.parametrize(
    "mode",
    [
        "mask",
        "old",
        "future",
        "strided",
        "fortran",
        "small",
        "err",
        "disabled",
        "other",
        "local",
        "invalid",
    ],
)
def test_fallback_and_failures(mode, monkeypatch):
    array = np.linspace(57500, 57540, 2 * N)
    if mode == "small":
        array = array[: N - 1]
    if mode == "old":
        array[-1] = 35000.0
    if mode == "future":
        array[-1] = 101000.0
    if mode == "mask":
        array = np.ma.array(array, mask=array > 57530)
    t = Time(array, format="mjd", scale="local" if mode == "local" else "utc")
    if mode == "strided":
        t = t[::2]
    if mode == "fortran":
        t = t.reshape(128, -1).T
    if mode == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")

    def convert():
        a = t.replicate()
        with np.errstate(over="raise") if mode == "err" else nullcontext():
            if mode == "invalid":
                return a._set_scale("bogus")
            return state(getattr(a, "tdb" if mode == "other" else "tai"))

    counts, (_, err, ws) = check(convert)
    assert not reached(counts)
    assert (err is not None) == (mode in ("local", "invalid"))
    if mode == "future":
        assert ws and ws[0][0] is erfa.ErfaWarning


@pytest.mark.parametrize("divisor", [None, 1.0, 86400.0, 1.1])
@pytest.mark.parametrize(
    "kind",
    [
        "same",
        "scalar",
        "float",
        "negative",
        "subnormal",
        "overflow",
        "nan",
        "view",
        "f32",
        "factor",
        "shape",
    ],
)
def test_exact_day_fraction(divisor, kind):
    a = np.linspace(-1e8, 1e8, N)
    b = np.linspace(-0.51, 0.51, N)
    if kind == "scalar":
        b = np.array(-0.0)
    if kind == "float":
        b = 0.0
    if kind == "negative":
        a[:] = np.resize([-0.0, 0.0, -1.0, 1.0], N)
        b[:] = -0.0
    if kind == "subnormal":
        b[-1] = np.nextafter(0.0, 1.0)
    if kind == "overflow":
        a[-1] = 1e305
    if kind == "nan":
        b[-1] = np.nan
    if kind == "view":
        a = a[::-1]
    if kind == "f32":
        b = b.astype("f4")
    if kind == "shape":
        b = b[:-1]

    def convert():
        return tuple(
            snapshot(x)
            for x in utils.day_frac(a, b, factor=3.0 if kind == "factor" else None, divisor=divisor)
        )

    counts, (_, err, _) = check(convert)
    assert (err is not None) == (kind == "shape")
    if kind in ("same", "scalar", "float", "negative"):
        if divisor == 1.1:
            assert counts == {("time.day_array", "rust", "divide"): 1}
        else:
            assert counts == {("time.day_frac", "rust", str(int(divisor or 0))): 1}
    elif kind == "factor" and divisor is None:
        assert counts == {("time.day_array", "rust", "multiply"): 1}
    else:
        assert not counts


def test_scope_lifetime_and_cached_mutation():
    t = Time(np.linspace(57300, 57400, N), format="mjd", scale="tai")

    def convert():
        a = t.copy()
        b = a.utc
        bad = observation(lambda: b.__setitem__(0, b[1]))
        a[0] = a[2]
        c = a.utc
        assert b is not c and c is a.utc
        return state(a), state(b), state(c), bad

    counts, (_, err, _) = check(convert)
    assert err is None and reached(counts) == {"taiutc"}


def test_owner_and_external_replacement(monkeypatch):
    old = (Time._set_scale, core.day_frac, formats.day_frac, utils.day_frac)
    t = Time(np.linspace(57750, 57758, N), format="mjd")

    def lookup():
        with r.capture_dispatch() as log:
            t.replicate().tt
            return log

    with pytest.raises(RuntimeError, match="intentional"), r.accelerate_time_scales():
        saved = Time._set_scale
        assert saved is not old[0]
        with r.accelerate_time_scales():
            assert reached(lookup()) == {"utctt"}
            with r.use_backend("astropy"):
                assert not lookup()
            with ThreadPoolExecutor(1) as pool:
                assert not pool.submit(copy_context().run, lookup).result()
            assert Time._set_scale is saved
        ctx = copy_context()
        raise RuntimeError("intentional")
    assert (Time._set_scale, core.day_frac, formats.day_frac, utils.day_frac) == old
    assert "_set_scale" not in vars(Time)
    with r.capture_dispatch() as seen:
        ctx.run(saved, t.replicate(), "tai")
    assert not seen
    with monkeypatch.context() as patch:

        def custom(*args):
            return None

        with r.accelerate_time_scales():
            patch.setattr(core, "day_frac", custom)
        assert core.day_frac is custom
    # monkeypatch restores the temporarily captured wrapper. Restore the original.
    core.day_frac = old[1]


def test_custom_converter_and_disabled_dispatch(monkeypatch):
    old = erfa.taiutc
    seen = []

    def custom(a, b):
        seen.append(a.size)
        return old(a, b)

    monkeypatch.setattr(erfa, "taiutc", custom)
    t = Time(np.linspace(57750, 57758, N), format="mjd", scale="tai")
    counts, (_, err, _) = check(lambda: state(t.replicate().utc))
    assert seen == [N, N] and err is None and not reached(counts)


def test_with_calendar_accelerator():
    def convert():
        with r.accelerate_datetime64(format_strings=True):
            t = Time(np.datetime64("2016-12-31T23:59:59.000") + np.arange(N))
            return state(t), state(t.tai), snapshot(t.tai.isot)

    counts, (_, err, _) = check(convert)
    assert err is None and reached(counts) == {"utctai"}
    assert len(counts) >= 3


@pytest.mark.parametrize(
    "invalid",
    ["day", "date", "seconds", "length", "index", "frac", "infinite", "route", "shape", "stride"],
)
def test_invalid_private_inputs(invalid):
    a = np.full(N, 2457754.0)
    b = np.zeros(N)
    seconds = np.array([36.0, 36.0, 37.0, 37.0])
    first = 2457753
    route = "utctai"
    if invalid == "day":
        a[-1] += 0.25
    if invalid == "date":
        a[-1] = 2457750.0
    if invalid == "seconds":
        seconds[-1] = 43.0
    if invalid == "length":
        seconds = seconds[:3]
    if invalid == "index":
        first = -(2**31)
    if invalid == "frac":
        b[-1] = 0.5001
    if invalid == "infinite":
        b[1] = np.inf
    if invalid == "route":
        route = "invalid"
    if invalid == "shape":
        b = b[:-2]
    if invalid == "stride":
        a = a[::-1]
    if invalid in ("route", "shape", "stride"):
        with pytest.raises(ValueError):
            _native.time_scale(a, b, first, seconds, route)
    else:
        assert _native.time_scale(a, b, first, seconds, route) is None


@pytest.mark.parametrize("cls", [Time, Local])
@pytest.mark.parametrize("order", ["<", ">"])
@pytest.mark.parametrize("unit", [u.s, u.d, u.min, u.h, u.ms])
@pytest.mark.parametrize("scale", ["tai", "tt", "tdb", "ut1", "tcg", "tcb"])
def test_scalar_epoch_half_day_boundaries_and_state(cls, order, unit, scale):
    # Values at and on either side of ties with both signs, packed read-only.
    day = u.d.to(unit)
    ties = (np.arange(-11, 12, dtype=float) + 0.5) * day
    vals = np.concatenate(
        [
            ties,
            np.nextafter(ties, np.inf),
            np.nextafter(ties, -np.inf),
            [-0.0, 0.0, 2.0**-200, np.nextafter(2.0**43, 0)],
        ]
    )
    raw = np.resize(vals, (32, 128)).astype(order + "f8")
    raw.flags.writeable = False

    def run():
        epoch = cls(2451545.0, format="jd", scale=scale, precision=7)
        epoch.info.name = "arrival"
        epoch.info.meta = {"obs": [1]}
        epoch._delta_ut1_utc = np.asarray(0.125)
        epoch._delta_tdb_tt = np.asarray(0.0625)
        cached = epoch.mjd
        delta = u.Quantity(raw, unit, copy=False)
        result = [state(epoch)]
        for out in (epoch + delta, epoch - delta):
            assert not np.shares_memory(out._time.jd1, raw)
            assert not np.shares_memory(out._time.jd2, raw)
            assert not {"_delta_ut1_utc", "_delta_tdb_tt"}.intersection(vars(out))
            result.append((sorted(vars(out)), state(out), out.info.name, repr(out.info.meta)))
            out[0, 0] = out[-1, -1]
            result.extend([state(out), state(epoch), epoch.mjd is cached])
        return result, snapshot(np.asarray(delta)), sorted(vars(delta)), repr(epoch.info.meta)

    counts, (_, error, warnings_seen) = check(run, cls is Time)
    assert error is None and not warnings_seen
    assert counts["time.offset", "rust", "add"] == counts["time.offset", "rust", "subtract"] == 1


@pytest.mark.parametrize(
    "shape", [(4095,), (4096,), (65537,), (1, 1, 1, 2, 8, 256), (1, 1, 1, 1, 2, 8, 256)]
)
@pytest.mark.parametrize("kind", ["little", "big", "reversed", "f32", "unaligned", "column"])
def test_offset_dimensions_and_storage(shape, kind):
    a = np.linspace(-7200, 7200, int(np.prod(shape))).reshape(shape)
    if kind == "big":
        a = a.astype(">f8")
    if kind == "reversed":
        a = a[..., ::-1]
    if kind == "f32":
        a = a.astype("f4")
    if kind == "unaligned":
        a = np.frombuffer(b"x" + a.tobytes(), offset=1, dtype="f8").reshape(shape)

    def run():
        from astropy.table import Column

        b = u.Quantity(a, u.s, copy=False)
        if kind == "column":
            b = Column(a, unit=u.s, copy=False)
        t = Time(51910.0, 0.00074287037037037, format="mjd", scale="tt")
        return state(t + b), state(t - b), snapshot(np.asarray(b))

    calls, (_, err, _) = check(run)
    assert err is None
    native = kind in ("little", "big") and len(shape) <= 6 and a.size >= N
    assert (
        calls["time.offset", "rust", "add"]
        == calls["time.offset", "rust", "subtract"]
        == int(native)
    )


@pytest.mark.parametrize(
    "case",
    [
        "nan",
        "inf",
        "tiny",
        "huge",
        "bad_unit",
        "utc",
        "location",
        "masked",
        "subclass",
        "other_unit",
        "vector",
        "errstate",
    ],
)
def test_offset_declines_without_partial_changes(case):
    class OtherTime(Time):
        pass

    def run():
        a = np.linspace(-4.0, 4.0, N)
        a[-1] = {"nan": np.nan, "inf": np.inf, "tiny": 2.0**-201, "huge": 2.0**43}.get(case, 0.0)
        unit = {"bad_unit": u.m, "other_unit": u.yr}.get(case, u.s)
        b = u.Quantity(a.astype(">f8"), unit, copy=False)
        cls = OtherTime if case == "subclass" else Time
        loc = EarthLocation.from_geocentric(1, 2, 3, unit=u.m) if case == "location" else None
        epoch = cls(
            [57754.0] if case == "vector" else 57754.0,
            format="mjd",
            scale="utc" if case == "utc" else "tt",
            location=loc,
        )
        if case == "masked":
            epoch[()] = np.ma.masked
        with np.errstate(invalid="raise") if case == "errstate" else nullcontext():
            result = epoch + b
        return state(result), state(epoch), snapshot(np.asarray(b))

    calls, (_, error, _) = check(run)
    assert not calls["time.offset", "rust", "add"]
    if case == "bad_unit":
        assert error is not None
    else:
        assert error is None


@pytest.mark.parametrize("order", ["<", ">"])
@pytest.mark.parametrize("scale", ["tt", "utc"])
def test_offset_leap_second_and_standalone_delta(order, scale):
    def run():
        origin = Time("2016-12-31T23:59:59", format="isot", scale="utc")
        if scale == "tt":
            origin = origin.tt
        elapsed = u.Quantity(
            np.resize([0.0, 1.0, 2.0, 3.0], N).astype(order + "f8"), u.s, copy=False
        )
        out = origin + elapsed
        delta = TimeDelta(elapsed)
        return (
            state(out),
            tuple(out.utc[:3].isot),
            state(origin),
            snapshot(delta._time.jd1),
            snapshot(delta._time.jd2),
            snapshot(np.asarray(elapsed)),
        )

    calls, (result, err, _) = check(run)
    assert err is None and "23:59:60" in result[1][1]
    assert calls["time.offset", "rust", "add"] == int(scale == "tt")
    assert calls["time.utc_offset", "rust", "add"] == int(scale == "utc")
    assert calls["time.day_frac", "rust", "86400"] >= 1


def test_offset_bindings_are_context_local(monkeypatch):
    original = Time.__add__, Time.__sub__
    epoch = Time(2451545.0, format="jd", scale="tt")
    dt = np.arange(N) * u.s
    with r.capture_dispatch() as counts, r.accelerate_time_scales():
        with r.accelerate_time_scales():
            assert (epoch + dt).shape == dt.shape
        with r.use_backend("astropy"):
            assert (epoch + dt).shape == dt.shape
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(copy_context().run, lambda: epoch + dt).result().shape == dt.shape
    assert counts["time.offset", "rust", "add"] == 1
    assert (Time.__add__, Time.__sub__) == original

    def external(self, other):
        return dt

    with r.accelerate_time_scales():
        monkeypatch.setattr(Time, "__add__", external)
        assert epoch + dt is dt
    assert Time.__add__ is external
    monkeypatch.undo()
    Time.__add__ = original[0]


def test_offset_native_contract():
    x = np.ones(N, dtype="f8")
    for bits in (0x7FF0000000000001, 0x7FF8000000000000, 0x7FF0000000000000, 1):
        x.view("u8")[-1] = bits
        assert _native.epoch_offsets(x.view("u8"), (2451545.0, 0.0), 86400, False, False) is None
    with pytest.raises(ValueError):
        _native.epoch_offsets(x.view("u8"), (2451545.0, 0.0), 3, False, False)
    for bad in [np.array(0, dtype="u8"), x.view("u8")[::2], x.view("u8").byteswap().view(">u8")]:
        with pytest.raises((ValueError, TypeError)):
            _native.epoch_offsets(bad, (2451545.0, 0.0), 0, False, False)


@pytest.mark.parametrize("cls", [Time, Local])
@pytest.mark.parametrize("scale", ["utc", "tt", "tai", "tdb", "tcg", "tcb", "ut1"])
@pytest.mark.parametrize("shape", ["single", "exposure", "constant", "paired", "outer"])
@pytest.mark.parametrize("unit", [u.s, u.min, u.h, u.d, u.ms])
def test_duration_grid_keeps_both_parts(cls, scale, shape, unit):
    epoch = 57754.0
    values = np.array([epoch - 1.0, np.nextafter(epoch, 0), epoch, np.nextafter(epoch, np.inf)])
    seconds = np.array([-1.0, -0.0, 1.0, 43200.0])
    if shape in ("single", "exposure"):
        values = values[2]
    if shape == "outer":
        values = values[:, None]
        seconds = seconds[:3]
    if shape in ("single", "constant"):
        seconds = seconds[0]
    elapsed = u.Quantity(np.asarray(seconds * u.s.to(unit), dtype=">f8"), unit, copy=False)
    elapsed.flags.writeable = False

    def compute():
        t = cls(values, format="mjd", scale=scale, precision=9)
        t.info.name = "science"
        t.info.meta = {"headers": [1]}
        t._delta_ut1_utc = np.asarray(0.125)
        t._delta_tdb_tt = np.asarray(0.25)
        cached = t.mjd
        results = []
        for out in (t + elapsed, t - elapsed):
            assert out is not t
            assert not np.shares_memory(t._time.jd1, out._time.jd1)
            assert not np.shares_memory(t._time.jd2, out._time.jd2)
            assert not np.shares_memory(out._time.jd2, elapsed)
            assert not {"_delta_ut1_utc", "_delta_tdb_tt"} & vars(out).keys()
            results.append((list(vars(out)), state(out), out.info.name, repr(out.info.meta)))
            if not out.isscalar:
                out[0] = out[-1]
                results.append(state(out))
        return results, state(t), repr(t.info.meta), cached is t.mjd, snapshot(np.asarray(elapsed))

    counts, (_, error, seen) = check(compute, scoped=cls is Time)
    assert error is None and not seen
    op = "time.utc_offset" if scale == "utc" else "time.grid_offset"
    assert counts[op, "rust", "add"] == counts[op, "rust", "subtract"] == 1


@pytest.mark.parametrize("n", [1, 3, 4095, 4096, 65537])
@pytest.mark.parametrize("kind", ["same", "column", "scalar", "single_origin"])
def test_utc_exposures_across_all_live_leaps(n, kind):
    leaps = erfa.leap_seconds.get()
    leaps = leaps[(leaps["year"] >= 1973) & (leaps["year"] <= 2017)]
    dates = [f"{y}-{m:02d}-01" for y, m in zip(leaps["year"], leaps["month"], strict=True)]
    dates = np.resize(dates, n)
    near = np.array([-86400.0, -2, -1, -0.5, -0.0, 0, 0.5, 1, 2, 86400])
    seconds = np.resize(near, n)
    if kind == "column":
        dates = dates[:, None]
        seconds = near[1:4]
    if kind == "scalar":
        seconds = -1.0
    if kind == "single_origin":
        dates = "2016-12-31T23:59:60"

    def compute():
        t = Time(dates, format="isot", scale="utc", precision=8)
        t.writeable = False
        elapsed = seconds * u.s
        start = t + elapsed
        end = t - elapsed
        return state(t), state(start), state(end), start[:3].isot.tobytes(), end[:3].isot.tobytes()

    counts, (_, error, seen) = check(compute)
    assert error is None and not seen
    assert counts["time.utc_offset", "rust", "add"] == 1
    assert counts["time.utc_offset", "rust", "subtract"] == 1


@pytest.mark.parametrize(
    "kind",
    [
        "old",
        "future",
        "late",
        "early",
        "nan",
        "unit",
        "view",
        "shape",
        "mask",
        "empty",
        "error",
        "owner",
        "hook",
    ],
)
def test_utc_declines_on_failure_or_diagnostics(kind, monkeypatch):
    dt = np.arange(6.0)
    jd = np.arange(6.0) + 57754.0
    if kind == "old":
        jd[0] = 37000
    if kind == "future":
        jd[-1] = 125000
    if kind == "late":
        dt[-1] = 86400 * 100000
    if kind == "early":
        dt[0] = -86400 * 25000
    if kind == "nan":
        dt[2] = np.nan
    if kind == "empty":
        jd, dt = jd[:0], dt[:0]
    if kind == "shape":
        dt = dt[:2]
    if kind == "hook":
        original = erfa.taiutc
        calls = []

        def taiutc(*args):
            calls.append(1)
            return original(*args)

        monkeypatch.setattr(erfa, "taiutc", taiutc)

    def compute():
        t = Time(jd, format="mjd", scale="utc")
        if kind == "view":
            t = t[::-1]
        if kind == "mask":
            t[0] = np.ma.masked
        q = dt * (u.m if kind == "unit" else u.s)
        with np.errstate(divide="raise") if kind == "error" else nullcontext():
            out = Context().run(lambda: t + q) if kind == "owner" else t + q
        return state(t), state(out)

    counts, (_, error, seen) = check(compute)
    assert not counts["time.utc_offset", "rust", "add"]
    if kind in ("shape", "unit"):
        assert error is not None
    if kind in ("late", "future"):
        assert seen
    if kind == "hook":
        assert calls == [1, 1]


def test_shift_native_dimensions_and_special_values():
    jd1 = np.full((3, 1), 2457754.0)
    jd2 = np.full_like(jd1, 0.25)
    raw = np.arange(3.0).view("u8")
    for a, b, x in (
        (jd1, jd2.ravel(), raw),
        (jd1, jd2, raw[::-1]),
        (jd1, jd2, raw[:0]),
        (jd1, jd2, raw[None, :]),
        (np.ones((8193, 1)), np.ones((8193, 1)), np.zeros(8192, dtype="u8")),
    ):
        with pytest.raises(ValueError):
            _native.shift_epochs(a, b, x, 86400, False, False)
    for buf in (jd1.view("u8"), jd2.view("u8"), raw):
        last = buf.flat[-1]
        for bits in [1, 0x7FF0000000000001, 0x7FF8000000000000, 0x7FF0000000000000]:
            buf.flat[-1] = bits
            assert _native.shift_epochs(jd1, jd2, raw, 86400, False, False) is None
        buf.flat[-1] = last
    with pytest.raises(ValueError, match="divisor"):
        _native.shift_epochs(jd1, jd2, raw, 7, False, False)


@pytest.mark.parametrize("n", [1, N])
def test_utc_offset_live_leap_table_and_cached_tai(n):
    old = erfa.leap_seconds.get()
    expiration = erfa.leap_seconds._expires
    try:
        cases = []
        for table in (old, old[old["year"] < 2017], old):
            erfa.leap_seconds.set(table)

            def shift():
                t = Time(np.full(n, 57754.0), format="mjd", scale="utc", precision=8)
                # The original operator converts a replica, ignoring this
                # cached object. It must not repair or replace the cache.
                cached = t.tai
                cached._time.jd2.flags.writeable = True
                cached._time.jd2[0] += 0.125
                before = state(cached)
                out = t - 1.0 * u.s
                assert t.tai is cached and state(cached) == before
                return state(out), out[0].isot

            calls, (result, error, seen) = check(shift)
            assert error is None and not seen
            assert calls["time.utc_offset", "rust", "subtract"] == 1
            cases.append(result)
        assert cases[0] == cases[2] and cases[0] != cases[1]
        assert "23:59:60" in cases[0][1] and "23:59:59" in cases[1][1]
    finally:
        erfa.leap_seconds.set(old)
        erfa.leap_seconds._expires = expiration
