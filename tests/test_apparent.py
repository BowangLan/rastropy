"""Differential checks for compact GCRS exposures on public frame transforms."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context

import erfa
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import (
    GCRS,
    ICRS,
    CartesianRepresentation,
    EarthLocation,
    SkyCoord,
    solar_system_ephemeris,
)
from astropy.coordinates import (
    frame_transform_graph as graph,
)
from astropy.coordinates.builtin_frames import icrs_cirs_transforms as frames
from astropy.coordinates.erfa_astrom import ErfaAstrom, erfa_astrom
from astropy.time import Time
from astropy.utils import iers
from test_observing import sky_state, state, time_state

import rastropy as r
from rastropy import _native
from rastropy.coordinates import SkyCoord as Local
from rastropy.time import Time as LocalTime

ROUTE = ("coordinates.icrs_to_gcrs", "rust", "exposures")


@pytest.fixture(autouse=True)
def offline():
    with iers.conf.set_temp("auto_download", False):
        yield


def inputs(cls=SkyCoord, shape=(256,), scale="utc", offset=False, unit=u.deg, clock=Time):
    rng = np.random.default_rng(37015)
    dates = np.resize([56044.0001, 57753.999995, 57754.0, 58040.125, 60359.75], shape)
    times = clock(dates, format="mjd", scale=scale, precision=8)
    x, y = rng.uniform(0.0, 360.0, shape), rng.uniform(-89.0, 89.0, shape)
    x.flat[:6] = [0.0, 359.99999999999994, 180.0, 90.0, 180.0, 270.0]
    y.flat[:6] = [-90.0, 90.0, -0.0, 0.0, np.nextafter(90.0, 0.0), np.nextafter(-90.0, 0.0)]
    if unit is u.rad:
        x, y = np.deg2rad(x), np.deg2rad(y)
    obs = {}
    if offset:
        obs = dict(
            obsgeoloc=CartesianRepresentation([1300.0, -5800000.0, 2540000.0] * u.m),
            obsgeovel=CartesianRepresentation([310.0, -93.0, 6.0] * u.m / u.s),
        )
    return cls(x, y, unit=unit), GCRS(obstime=times, **obs)


def observable(source, frame, merge=True):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = source.transform_to(frame, merge_attributes=merge)
        except (TypeError, ValueError, erfa.ErfaError, FloatingPointError) as exc:
            result = (type(exc), str(exc))
        else:
            result = (
                sky_state(value),
                value.obstime is frame.obstime,
                tuple(value.frame._attr_names_with_defaults),
                tuple(sorted(value._extra_frameattr_names)),
                state(value.obsgeoloc.xyz),
                state(value.obsgeovel.xyz),
            )
    return (
        result,
        [(w.category, str(w.message)) for w in caught],
        state(source.data.lon),
        state(source.data.lat),
        tuple(source.frame.cache["representation"]),
        time_state(frame.obstime),
    )


@pytest.mark.parametrize("shape", [(256,), (3, 97), (8, 4, 19)])
@pytest.mark.parametrize("scale", ["utc", "tt", "tai", "tdb"])
@pytest.mark.parametrize("offset", [False, True])
@pytest.mark.parametrize("method", ["scope", "local", "local_scope"])
def test_public_paths(shape, scale, offset, method):
    cls = SkyCoord if method == "scope" else Local
    unit = u.rad if offset else u.deg
    clock = LocalTime if method == "local_scope" else Time

    def make():
        return inputs(cls, shape, scale, offset, unit, clock)

    with r.use_backend("astropy"):
        expected = observable(*make(), merge=offset)
    ctx = r.accelerate_observing if method != "local" else nullcontext
    with r.capture_dispatch() as calls, ctx():
        source, frame = make()
        got = observable(source, frame, merge=offset)
        assert got == expected
        assert observable(source, frame, merge=offset) == expected
    assert calls[ROUTE] == 2


@pytest.mark.parametrize("kind", ["ordinary", "limb", "seam", "random"])
def test_direction_words_and_near_sun_floor(kind):
    rng = np.random.default_rng(223)
    n = 65537
    dates = np.linspace(2415386.0, 2487703.0, 331)
    dates = Time(dates, format="jd", scale="tt")
    dates.delta_tdb_tt = 0
    a = ErfaAstrom.apcs(GCRS(obstime=dates))
    context = np.column_stack((a["eh"], a["em"], a["v"], a["bm1"]))
    ix = rng.integers(0, len(a), size=n, dtype=np.int32)
    if kind == "limb":
        # Straddle the fixed q·(q+e) = 1e-6 threshold and include the exact center.
        sun = -a["eh"][ix]
        normal = np.cross(sun, [0.0, 0.0, 1.0])
        normal /= np.linalg.norm(normal, axis=1)[:, None]
        edge = np.arccos(1.0 - 1e-6)
        d = np.resize([0.0, edge, edge - 1e-12, edge + 1e-12, 2e-3, 1e-12], (n, 1))
        p = sun * np.cos(d) + normal * np.sin(d)
    elif kind == "seam":
        p = erfa.s2c(
            np.resize([0.0, -0.0, 2 * np.pi, np.pi, np.nextafter(2 * np.pi, 0.0)], n),
            np.resize([0.0, -0.0, np.pi / 2, -np.pi / 2], n),
        )
    elif kind == "ordinary":
        p = erfa.s2c(np.linspace(0, 2 * np.pi, n), np.linspace(-1, 1, n))
    else:
        p = erfa.s2c(rng.uniform(-5, 8, n), rng.uniform(-np.pi / 2, np.pi / 2, n))
    ref = erfa.ld(1.0, p, p, a["eh"][ix], a["em"][ix], 1e-6)
    ref = erfa.ab(ref, a["v"][ix], a["em"][ix], a["bm1"][ix])
    ref = erfa.rxp(a["bpn"][ix], ref)
    p.flags.writeable = ix.flags.writeable = context.flags.writeable = False
    result = _native.apparent_directions(p.ravel(), ix, context.ravel())
    assert result is not None
    assert ref.tobytes() == result.tobytes()
    assert not np.shares_memory(result, p)


@pytest.mark.parametrize("method", ["scope", "local"])
@pytest.mark.parametrize(
    "kind",
    [
        "small",
        "shape",
        "distance",
        "masked",
        "moving",
        "unique",
        "out_of_range",
        "different_corrections",
        "finite",
        "backend",
        "float32",
        "policy",
        "provider",
    ],
)
def test_fallback_behavior(method, kind):
    cls = Local if method == "local" else SkyCoord

    def make():
        source, frame = inputs(cls)
        if kind == "small":
            source, frame = source[:255], frame[:255]
        elif kind == "shape":
            frame = frame[:127]
        elif kind == "distance":
            source = cls(source.ra, source.dec, distance=np.arange(1.0, 257.0) * u.pc)
        elif kind == "masked":
            t = frame.obstime.copy()
            t[7] = np.ma.masked
            frame = GCRS(obstime=t)
        elif kind == "moving":
            obs = np.zeros((3, 256))
            obs[0] = np.arange(256) * 50.0
            frame = GCRS(obstime=frame.obstime, obsgeoloc=obs * u.m)
        elif kind == "unique":
            frame = GCRS(obstime=Time(57000.0 + np.arange(256) / 512, format="mjd"))
        elif kind == "out_of_range":
            frame = GCRS(obstime=Time(np.full(256, 2345678.0), format="jd", scale="tdb"))
        elif kind == "different_corrections":
            frame.obstime.delta_tdb_tt = np.resize([0.0, 1e-3], 256)
        elif kind == "finite":
            source.data.lon[19] = np.nan * u.deg
        elif kind == "float32":
            source = cls(np.arange(256, dtype="f4"), np.zeros(256, "f4"), unit="deg")
        return source, frame

    class Custom(ErfaAstrom):
        pass

    def conditions():
        if kind == "provider":
            return erfa_astrom.set(Custom())
        if kind == "policy":
            return np.errstate(invalid="raise")
        return nullcontext()

    with conditions(), r.use_backend("astropy"):
        expected = observable(*make())
    ctx = r.accelerate_observing if method == "scope" else nullcontext
    with (
        conditions(),
        r.capture_dispatch() as calls,
        r.use_backend("astropy" if kind == "backend" else "auto"),
        ctx(),
    ):
        actual = observable(*make())
    assert expected == actual
    assert not calls[ROUTE]


def test_real_callback_customization_and_exit(monkeypatch):
    edge = graph._graph[ICRS][GCRS]
    default = edge.func
    seq = []

    def changed(*args):
        seq.append(True)
        return default(*args)

    monkeypatch.setattr(edge, "func", changed)
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        observable(*inputs())
        observable(*inputs(Local))
    assert seq == [True, True] and calls[ROUTE] == 0
    assert edge.func is changed


def test_callback_inside_active_scope(monkeypatch):
    seq = []
    callback = frames.atciqz

    def changed(*args):
        seq.append(args[1].shape)
        return callback(*args)

    with r.accelerate_observing(), r.capture_dispatch() as calls:
        monkeypatch.setattr(frames, "atciqz", changed)
        observable(*inputs())
    assert seq == [(256,)] and calls[ROUTE] == 0


def test_context_isolation_and_restoration():
    edge = graph._graph[ICRS][GCRS]
    before = edge.func
    route = graph.get_transform(ICRS, GCRS)
    expected = observable(*inputs())
    with pytest.raises(LookupError), r.capture_dispatch() as calls, r.accelerate_observing():
        with r.accelerate_observing():
            assert observable(*inputs()) == expected
        assert edge.func is not before
        assert Context().run(lambda: observable(*inputs())) == expected
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(lambda: observable(*inputs())).result() == expected
        raise LookupError
    assert calls[ROUTE] == 1
    assert edge.func is before and graph.get_transform(ICRS, GCRS) is route


def test_no_cached_result_alias_after_caller_edit():
    source, frame = inputs()
    expected = source.transform_to(frame)
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        first = source.transform_to(frame)
        first.data.lon[0] = 5.0 * u.rad
        second = source.transform_to(frame)
        assert sky_state(second) == sky_state(expected)
        assert not np.shares_memory(first.data.lon, second.data.lon)
        t = frame.obstime
        t.writeable = True
        t[23] = Time(57000.0, format="mjd")
        third = source.transform_to(frame)
    assert sky_state(third) == sky_state(source.transform_to(frame))
    assert calls[ROUTE] == 3


@pytest.mark.parametrize("distinct", [1, 2, 128, 129])
def test_repetition_boundary(distinct):
    def make():
        source, _ = inputs()
        t = Time(57000.0 + (np.arange(256) % distinct) / 512, format="mjd")
        return source, GCRS(obstime=t)

    expected = observable(*make())
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        assert observable(*make()) == expected
    assert calls[ROUTE] == int(distinct <= 128)


def test_replacement_during_scope_keeps_ownership(monkeypatch):
    edge = graph._graph[ICRS][GCRS]
    original = edge.func
    seen = []

    def custom(*args):
        seen.append("override")
        return original(*args)

    monkeypatch.setattr(edge, "func", original)
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        edge.func = custom
        observable(*inputs())
    assert edge.func is custom
    assert seen == ["override"] and not calls[ROUTE]


@pytest.mark.parametrize("cls", [Local, SkyCoord])
def test_ephemeris_callback_is_preserved(cls, monkeypatch):
    with r.use_backend("astropy"):
        expected = observable(*inputs(cls))
    seen = []

    def get(cls):
        seen.append(True)
        return "builtin"

    monkeypatch.setattr(solar_system_ephemeris, "get", classmethod(get))
    ctx = nullcontext if cls is Local else r.accelerate_observing
    with ctx(), r.capture_dispatch() as calls:
        assert observable(*inputs(cls)) == expected
    assert seen == [True] and not calls[ROUTE]


def test_original_velocity_stencil():
    # The finite difference transform still owns its full velocity stencil.
    # It can send an individual position without differentials through the edge.
    def sample():
        source, dest = inputs()
        c = SkyCoord(
            source.ra,
            source.dec,
            pm_ra_cosdec=np.linspace(-15, 10, source.size) * u.mas / u.yr,
            pm_dec=np.linspace(5, 40, source.size) * u.mas / u.yr,
        ).transform_to(dest)
        return sky_state(c), state(c.pm_ra_cosdec), state(c.pm_dec)

    expected = sample()
    with r.accelerate_observing():
        assert sample() == expected


@pytest.mark.parametrize("name", ["apcs", "atciqz", "ld"])
def test_original_row_count_on_custom_helpers(name, monkeypatch):
    source, dest = inputs()
    expected = observable(source, dest)
    module = frames if name == "atciqz" else erfa
    original = getattr(module, name)
    shapes = []

    def custom(*args, **kwargs):
        shapes.append(args[1].shape[0])
        return original(*args, **kwargs)

    monkeypatch.setattr(module, name, custom)
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        assert observable(*inputs()) == expected
    assert shapes == [256] and not calls[ROUTE]


@pytest.mark.parametrize("method", ["scope", "local"])
@pytest.mark.parametrize("shape", [(257,), (19, 17), (4, 9, 8)])
@pytest.mark.parametrize("motion", ["position", "velocity", "both"])
def test_ground_site_at_repeated_epochs(method, shape, motion):
    place = EarthLocation.from_geodetic(-155.47 * u.deg, 19.82 * u.deg, 4139 * u.m)
    cls = Local if method == "local" else SkyCoord

    def make():
        sky, frame = inputs(cls, shape)
        pos, vel = place.get_gcrs_posvel(frame.obstime)
        attrs = {}
        if motion != "velocity":
            attrs["obsgeoloc"] = pos
        if motion != "position":
            attrs["obsgeovel"] = vel
        return sky, GCRS(obstime=frame.obstime, **attrs)

    with r.use_backend("astropy"):
        expected = observable(*make())
    scope = r.accelerate_observing if method == "scope" else nullcontext
    with scope(), r.capture_dispatch() as calls:
        assert observable(*make()) == expected
    assert calls[ROUTE] == 1


@pytest.mark.parametrize("kind", ["position", "velocity", "negative_zero", "nonfinite", "limit"])
def test_inconsistent_group_or_unphysical_observer(kind):
    def make():
        sky, frame = inputs()
        x = np.zeros((3, sky.size))
        v = np.zeros_like(x)
        x[0] = 1000.0 + np.arange(sky.size) % 5
        v[1] = -100.0 + np.arange(sky.size) % 5
        if kind == "position":
            x[0, -1] = np.nextafter(x[0, -1], np.inf)
        elif kind == "velocity":
            v[1, -1] = np.nextafter(v[1, -1], np.inf)
        elif kind == "negative_zero":
            v[2, -1] = -0.0
        elif kind == "nonfinite":
            x[1, -1] = np.nan
        else:
            x[0] = np.nextafter(1e8, np.inf)
        return sky, GCRS(obstime=frame.obstime, obsgeoloc=x * u.m, obsgeovel=v * u.m / u.s)

    expected = observable(*make())
    with r.accelerate_observing(), r.capture_dispatch() as calls:
        assert observable(*make()) == expected
    assert not calls[ROUTE]


def test_sensor_chunk_boundary_and_signed_zero():
    from rastropy._apparent import _observer_vector

    n = 65537
    labels = np.arange(n, dtype=np.int32) % 4
    plan = np.arange(4), labels
    xyz = np.array([labels, -labels, np.zeros(n)], dtype="f8")
    pos = CartesianRepresentation(xyz, unit=u.m, copy=False)
    selected = _observer_vector(pos, (n,), plan, 1e8)
    assert selected.tobytes() == xyz[:, :4].T.tobytes()
    xyz[2, -1] = -0.0
    assert _observer_vector(pos, (n,), plan, 1e8) is None
