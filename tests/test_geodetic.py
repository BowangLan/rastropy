"""Differential tests for the public EarthLocation constructor and its aliases."""

import inspect
import itertools
import json
import pickle
import subprocess
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle, EarthLocation, Latitude, Longitude, earth
from astropy.coordinates.sites import SiteRegistry
from astropy.utils.masked import Masked
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy.coordinates import EarthLocation as Alias
from rastropy.coordinates import _geodetic as impl

METHOD = "coordinates.EarthLocation.from_geodetic"
NATIVE = (METHOD, "rust", "ellipsoid")
REFERENCE = (METHOD, "astropy", "outside fast domain")
SUPPORTED = impl._SUPPORTED and rt._native.short_stack_fp_supported()
ACTIVE = pytest.mark.skipif(not SUPPORTED, reason="requires a qualified native geodetic build")
MODELS = ("WGS84", "GRS80", "WGS72")
SCOPE = rt.accelerate_geodetic


def storage(x):
    result = []
    while isinstance(x, np.ndarray):
        state = tuple(sorted(vars(x))) if hasattr(x, "__dict__") else ()
        result.append(
            (
                type(x),
                x.dtype.descr,
                x.shape,
                x.strides,
                x.flags.num,
                state,
                id(getattr(x, "unit", None)),
                getattr(x, "ellipsoid", None),
            )
        )
        x = x.base
    return result, type(x)


def raw(x):
    return storage(x), np.asarray(x).tobytes()


def state(loc):
    return (
        raw(loc),
        tuple(raw(q) for q in loc.to_geocentric()),
        tuple(raw(q) for q in loc.to_geodetic()),
        loc.isscalar,
        loc.ellipsoid,
        loc.unit,
    )


def success(loc, inputs, natively_eligible=True):
    assert type(loc) is EarthLocation
    initial = state(loc)
    if natively_eligible:
        assert loc.flags.writeable and not loc.flags.owndata
        assert type(loc.base) is EarthLocation
        assert type(loc.base.base) is u.Quantity
        assert type(loc.base.base.base) is np.ndarray
        assert loc.base.base.base.flags.owndata
        assert loc.base.base.base.base is None
        for arg in inputs:
            if isinstance(arg, np.ndarray):
                assert not np.shares_memory(loc, arg)
        assert np.shares_memory(loc.x, loc) and np.shares_memory(loc.z, loc)
    packed = pickle.dumps(loc, protocol=5)
    copied = loc.copy()
    copy_state = raw(copied)
    assert copy_state[1] == initial[0][1] and not np.shares_memory(loc, copied)
    loc.info.name = "observatory"
    loc.info.meta = {"history": ["geodetic"]}
    view = loc if loc.isscalar else loc[::2]
    if loc.size:
        view.x[...] = -11.5 * u.km
        assert view.x.flat[0] == -11.5 * u.km
    loc.ellipsoid = "GRS80" if loc.ellipsoid != "GRS80" else "WGS72"
    assert raw(copied) == copy_state
    return initial, packed, copy_state, state(loc), state(view), loc.info.meta, loc.info.name


def compare(args, kwargs=None, *, native=True, public=EarthLocation, mutate=True):
    kwargs = kwargs or {}
    inputs = (*args, *kwargs.values())
    before = [raw(a) for a in inputs if isinstance(a, np.ndarray)]

    def observe(scoped):
        with (
            warnings.catch_warnings(record=True) as log,
            rt.capture_dispatch() as calls,
            SCOPE() if scoped else nullcontext(),
        ):
            warnings.simplefilter("always")
            try:
                result = public.from_geodetic(*args, **kwargs)
            except Exception as exc:
                outcome = type(exc), str(exc), type(exc.__cause__), type(exc.__context__)
            else:
                outcome = success(result, inputs, native) if mutate else raw(result)
        return outcome, [(w.category, str(w.message)) for w in log], calls

    first, m1, c1 = observe(False)
    after = [raw(a) for a in inputs if isinstance(a, np.ndarray)]
    assert before == after
    second, m2, c2 = observe(True)
    assert after == [raw(a) for a in inputs if isinstance(a, np.ndarray)]
    assert first == second and m1 == m2
    assert not c1
    if SUPPORTED:
        expected = NATIVE if native else REFERENCE
        assert c2 == {expected: 1}
    else:
        assert not c2
    if native:
        assert isinstance(first[0], tuple)
    return first, m1


@pytest.mark.parametrize("ellipsoid", [None, *MODELS])
@pytest.mark.parametrize(
    "lon_unit,lat_unit,h_unit", list(itertools.product([u.rad, u.deg], [u.rad, u.deg], [u.m, u.km]))
)
@pytest.mark.parametrize("mode", ["scalar", "one", "multiple", "constant_lon", "strided"])
def test_three_models_and_mixed_units(ellipsoid, lon_unit, lat_unit, h_unit, mode):
    rng = np.random.default_rng(363)
    n = 1 if mode in ("scalar", "one") else 65
    x = (rng.uniform(-360, 360, n) * u.deg).to(lon_unit)
    y = (rng.uniform(-89, 89, n) * u.deg).to(lat_unit)
    h = (rng.uniform(-100, 500000, n) * u.m).to(h_unit)
    if mode == "scalar":
        x, y, h = x[0], y[0], h[0]
    elif mode == "constant_lon":
        x, h = x[:1], h[0]
    elif mode == "strided":
        x, y, h = x[1::2], y[1::2][::-1], h[1::2]
    for arg in (x, y, h):
        arg.flags.writeable = False
    compare((x, y, h, ellipsoid))


@pytest.mark.parametrize("cls", [EarthLocation, Alias, earth.EarthLocation])
@pytest.mark.parametrize(
    "args,kwargs",
    [
        ((0.0, -0.0), {}),
        ((-180, -90, -400), {}),
        ((np.float64(180), 90), {"height": 100, "ellipsoid": "WGS72"}),
        ((np.asarray(-5.3),), {"lat": np.array([-34.0, 22.0])}),
        ((10.0,), {"lat": 2, "height": np.array([40.0]), "ellipsoid": "GRS80"}),
        ((np.arange(4.0), np.array([1.0])), {"height": np.array([100.0])}),
        ((np.array([90.0]), 12.0), {"height": np.linspace(-100000, 1e8, 5)}),
        ((), {"lon": 360 * u.deg, "lat": -np.pi / 2 * u.rad, "height": 0.0 * u.km}),
        ((), {"lon": -0.0, "lat": 0, "ellipsoid": None}),
        ((np.broadcast_to(np.array(1.0), (6,)), np.arange(6.0)), {}),
    ],
)
def test_public_signatures_broadcasts_and_limits(cls, args, kwargs):
    assert cls is EarthLocation
    compare(args, kwargs, public=cls)


def test_pairs_on_either_side_of_the_wrap_and_signed_zero():
    anchors = np.array([-360.0, -270.0, -180.0, -1e-16, -0.0, 0.0, 1e-16, 180.0, 270.0, 360.0])
    values = np.concatenate([anchors, *(np.nextafter(anchors, d) for d in (-np.inf, np.inf))])
    values = values[(abs(values) <= 360) & ((abs(values) > 1e-120) | (values == 0))]
    for group in (values, values[(values >= 0) & (values < 180)], np.array([-0.0, -360.0, 360.0])):
        compare((group, -0.0))
    for other in values:
        compare((np.array([-0.0, other]), 0.0), mutate=False)


@settings(max_examples=72, deadline=None, derandomize=True)
@given(
    lon=st.lists(st.floats(-360, 360, allow_subnormal=False), min_size=1, max_size=128),
    lat=st.floats(-90, 90, allow_subnormal=False),
    height=st.floats(-100000, 100000000, allow_subnormal=False),
    model=st.sampled_from(MODELS),
)
def test_random_binary64(lon, lat, height, model):
    # The native kernel declines very small (nonzero) values.
    def normal(x):
        return x if abs(x) >= 1e-120 else np.copysign(0.0, x)

    compare(
        (np.array([normal(x) for x in lon]), normal(lat), normal(height), model),
        mutate=False,
    )


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("size", [2, 127, 4096, 65537])
def test_large_tracks(model, size):
    t = np.linspace(-np.pi, np.pi, size)
    lat, height = 0.41 * np.sin(t * 10), 523.0 + np.sin(t)
    compare((t * u.rad, lat * u.rad, height * u.km, model), mutate=False)


@pytest.mark.parametrize(
    "args,kwargs,err",
    [
        ((), {}, TypeError),
        ((10,), {}, TypeError),
        ((), {"lat": 10, "height": 1}, TypeError),
        ((), {"lon": 10, "height": 1}, TypeError),
        ((0.0, 0.0), {"lat": 1}, TypeError),
        ((0.0, 0.0), {"name": "new"}, TypeError),
        ((1, 2, 3, None, False), {}, TypeError),
        ((1, 2, 3, "wgs84"), {}, ValueError),
        ((1, 2, 3, []), {}, TypeError),
        ((1, 2), {"ellipsoid": "Not an ellipsoid"}, ValueError),
        ((np.arange(2.0), np.arange(3.0)), {}, ValueError),
        ((np.arange(3.0), 0.0, np.arange(2.0)), {}, ValueError),
        ((np.arange(3.0), np.array([0.0, 90.0, -91.0])), {}, ValueError),
        ((-1.2, np.nextafter(-90.0, -np.inf)), {}, ValueError),
        ((0.0, np.nextafter(90.0, np.inf)), {}, ValueError),
        ((0.0, 1.0, 4.0 * u.s), {}, u.UnitsError),
        ((0.0, 45 * u.m), {}, u.UnitsError),
        ((10 * u.km, 0), {}, u.UnitsError),
        ((0 * u.deg, 20 * u.deg), {"height": 1.0 * u.deg}, u.UnitsError),
        ((0.0, Longitude(11, u.deg)), {}, TypeError),
        ((np.arange(5.0), np.inf), {}, ValueError),
    ],
)
def test_exact_failures(args, kwargs, err):
    result, _ = compare(args, kwargs, native=False, mutate=False)
    assert issubclass(result[0], err)


@pytest.mark.parametrize(
    "args",
    [
        (np.arange(0.0), 0),
        (np.arange(6.0).reshape(2, 3), np.ones((2, 1)), 2.0 * u.mm),
        ([-90, 90], [-45, 45]),
        (np.asarray([True]), 15.0),
        (np.asarray([45, 90], dtype=">f8"), 5.0),
        (np.array([10.0], dtype=np.dtype("f8", metadata={"site": "origin"})), 1),
        (np.arange(5, dtype="f4"), np.float32(32)),
        (np.arange(5), np.int64(7)),
        (np.asarray(1.0 + 0j), 0.0),
        (90.0, 0.0, 1 * u.cm),
        (10 * u.hourangle, 32.0, 0 * u.m),
        (Latitude(20, u.deg), Angle(2, u.deg)),
        (Longitude(5, u.deg), Latitude(20, u.deg)),
        ("-139d14m", "65d22m"),
        (10, np.nan),
        (np.inf, 30.0),
        (np.array([0.0, np.nan, -10.0]), 30.0),
        (20, 30, -1.0e6),
        (20, 30, 1e8 + 1.0),
        (20, 30, np.nan),
        (20, 30, np.inf),
        (np.array([np.nextafter(0.0, 1.0)]), 20),
        (1e-200, -1.0),
        (0, 0, -1e-280),
        (np.nextafter(360.0, np.inf), 0.0),
        (-721.0, -10),
        (2**56, 25),
        (51 * u.deg, 37 * u.deg, Masked(np.array([1.0, 2.0]) * u.m, mask=[True, False])),
    ],
)
def test_unsupported_inputs_preserve_values_or_failures(args):
    compare(args, native=False, mutate=False)


def test_unaligned_and_metadata():
    buf = bytearray(3 * 8 + 1)
    a = np.ndarray(3, dtype=np.float64, buffer=buf, offset=1)
    a[:] = [10, -33, 45]
    assert not a.flags.aligned
    compare((a, 0), native=False, mutate=False)
    x = np.arange(3.0) * u.deg
    x.info.name = "angles"
    x.info.meta = {"state": "before"}
    compare((x, 5.0), native=False, mutate=False)
    assert x.info.meta == {"state": "before"}


def test_no_hook_in_disabled_scope(monkeypatch):
    original = vars(EarthLocation)["from_geodetic"]
    for state in ("env", "backend", "outer"):
        with monkeypatch.context() as mp:
            if state == "env":
                mp.setenv("RASTROPY_DISABLE_ACCELERATION", "True")
            if state == "outer":
                mp.setattr(EarthLocation, "from_geodetic", classmethod(lambda *args: "foreign"))
            saved = vars(EarthLocation)["from_geodetic"]
            with (
                rt.capture_dispatch() as calls,
                rt.use_backend("astropy") if state == "backend" else nullcontext(),
                SCOPE(),
            ):
                assert vars(EarthLocation)["from_geodetic"] is saved
                if state == "outer":
                    assert EarthLocation.from_geodetic(1, 2) == "foreign"
                else:
                    assert EarthLocation.from_geodetic(1, 2).unit is u.m
            assert not calls
        assert vars(EarthLocation)["from_geodetic"] is original


@ACTIVE
def test_context_aliases_restore_and_cached_method(monkeypatch):
    original = vars(EarthLocation)["from_geodetic"]
    before = EarthLocation.from_geodetic
    with rt.capture_dispatch() as calls, SCOPE():
        active = EarthLocation.from_geodetic
        assert inspect.unwrap(active) is before.__func__
        assert inspect.signature(before) == inspect.signature(active)
        assert active.__self__ is EarthLocation
        assert vars(EarthLocation)["from_geodetic"] is not original
        assert active(10, 5).value == before(10, 5).value
        with SCOPE():
            EarthLocation.from_geodetic(1, 2)
        with rt.use_backend("astropy"):
            EarthLocation.from_geodetic(1, 2)
        with monkeypatch.context() as mp:
            mp.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
            active(2, 1)
        Context().run(active, 3, 12)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(copy_context().run, active, 12, 11).result()
        expected = {NATIVE: 2, REFERENCE: 2}
        assert calls == expected
        saved = copy_context()
    assert vars(EarthLocation)["from_geodetic"] is original
    saved.run(active, 1, 2)
    assert calls == expected
    with SCOPE(), rt.capture_dispatch() as calls:
        active(10, 12)
        EarthLocation.from_geodetic(1, 2)
    assert calls == {NATIVE: 1}
    with pytest.raises(ValueError), SCOPE():
        EarthLocation.from_geodetic(0.0, 91.0)
    assert vars(EarthLocation)["from_geodetic"] is original
    with monkeypatch.context() as mp:
        mp.setattr(EarthLocation, "from_geodetic", original)
        with SCOPE():
            foreign = classmethod(lambda *args: object())
            EarthLocation.from_geodetic = foreign
        assert vars(EarthLocation)["from_geodetic"] is foreign
    assert vars(EarthLocation)["from_geodetic"] is original


@ACTIVE
def test_bound_class_foreign_thread_and_constructor():
    class Local(EarthLocation):
        pass

    def task():
        with rt.capture_dispatch() as calls, SCOPE():
            assert vars(EarthLocation)["from_geodetic"] is impl._ORIGINAL
            assert EarthLocation.from_geodetic(1.0, 2.0).ellipsoid == "WGS84"
        return calls

    with ThreadPoolExecutor(max_workers=1) as pool:
        assert not pool.submit(task).result()
    with rt.capture_dispatch() as calls, SCOPE():
        assert type(Local.from_geodetic(1, 2)) is Local
        assert type(EarthLocation(lon=13.0, lat=2.0, height=0.0)) is EarthLocation
        assert type(EarthLocation(100.0, 100.0, 100.0, u.m)) is EarthLocation
    assert calls == {NATIVE: 1}


def test_registry_round_trip_and_aliases():
    record = dict(
        name="Polar observatory",
        longitude_unit="degree",
        latitude_unit="degree",
        latitude=89.9,
        elevation_unit="meter",
        elevation=1712.51,
        longitude=-123.145,
        timezone="UTC",
        aliases=["n-scope", "N telescope", ""],
    )
    data = {
        "north": record,
        "south": dict(record, name="South", latitude=-75.0, aliases=["s-scope"]),
    }
    before = json.dumps(data, sort_keys=True)
    stock = SiteRegistry.from_json(data)
    with rt.capture_dispatch() as calls, SCOPE():
        fast = SiteRegistry.from_json(data)
    assert calls == ({NATIVE: 2} if SUPPORTED else {})
    assert before == json.dumps(data, sort_keys=True)
    assert list(stock) == list(fast) and stock.names == fast.names
    for name in stock:
        for registry in (stock, fast):
            assert registry["NORTH"] is registry["n-scope"] is registry["Polar observatory"]
            assert registry["north"] is not registry["south"]
        x, y = stock[name], fast[name]
        assert x.info.name == y.info.name and x.info.meta == y.info.meta
        assert state(x) == state(y)
        assert pickle.dumps(x) == pickle.dumps(y)
    fast["n-scope"].x[...] = 140.23 * u.m
    assert fast["N telescope"].x == 140.23 * u.m
    assert fast["north"].x != stock["north"].x


@ACTIVE
def test_ellipsoid_defaults_and_modified_parameters(monkeypatch):
    original = EarthLocation.from_geodetic
    args = (-5.6, 1.23, 300.0)
    with SCOPE(), rt.capture_dispatch() as calls:
        for index, name in enumerate(MODELS, 1):
            monkeypatch.setattr(EarthLocation, "_ellipsoid", name)
            assert raw(EarthLocation.from_geodetic(*args)) == raw(original(*args))
            assert calls[NATIVE] == index
            model = earth.ELLIPSOIDS[name]
            with monkeypatch.context() as mp:
                mp.setattr(model, "_equatorial_radius", 3.1e6 * u.m)
                assert raw(EarthLocation.from_geodetic(*args)) == raw(original(*args))
            with monkeypatch.context() as mp:
                mp.setattr(model, "_flattening", 0.0034 * u.one)
                assert raw(EarthLocation.from_geodetic(*args)) == raw(original(*args))
            assert calls[REFERENCE] == index * 2
        with monkeypatch.context() as mp:
            mp.setitem(earth.ELLIPSOIDS, "other", earth.ELLIPSOIDS["GRS80"])
            assert raw(EarthLocation.from_geodetic(*args, "other")) == raw(original(*args, "other"))
    assert calls == {NATIVE: 3, REFERENCE: 7}


@ACTIVE
def test_replaced_ellipsoid_fields_delegate(monkeypatch):
    model = earth.ELLIPSOIDS["WGS84"]
    original = EarthLocation.from_geodetic
    args = (3.0, 11.0, 55.0)
    before = raw(original(*args))
    seen = []

    class ObservedLongitude(Longitude):
        def __new__(cls, *args, **kwargs):
            seen.append(True)
            return super().__new__(cls, *args, **kwargs)

    with SCOPE(), rt.capture_dispatch() as calls:
        with monkeypatch.context() as mp:
            mp.setitem(model.attr_classes, "lon", ObservedLongitude)
            assert raw(EarthLocation.from_geodetic(*args)) == before
            assert seen
        with monkeypatch.context() as mp:
            get = model.height.fget
            mp.setattr(model, "height", property(lambda self: get(self) + 1 * u.m))
            changed = raw(original(*args))
            assert changed != before
            assert raw(EarthLocation.from_geodetic(*args)) == changed
        assert raw(EarthLocation.from_geodetic(*args)) == before
    assert calls == {NATIVE: 1, REFERENCE: 2}


@ACTIVE
def test_dynamic_error_policy_and_replaced_methods(monkeypatch):
    args = (0.1, 22.2, 1.0)
    expected = raw(EarthLocation.from_geodetic(*args))
    with SCOPE(), rt.capture_dispatch() as counts:
        with np.errstate(all="raise"):
            assert raw(EarthLocation.from_geodetic(*args)) == expected
        with u.set_enabled_equivalencies(u.spectral()):
            assert raw(EarthLocation.from_geodetic(*args)) == expected
        with monkeypatch.context() as mp:
            mp.setattr(impl, "_math_matches", lambda: False)
            assert raw(EarthLocation.from_geodetic(*args)) == expected
        with monkeypatch.context() as mp:
            called = []
            original = impl.erfa.gd2gce

            def log(*a, **kw):
                called.append(1)
                return original(*a, **kw)

            mp.setattr(impl.erfa, "gd2gce", log)
            assert raw(EarthLocation.from_geodetic(*args)) == expected
            assert called == [1]
        with monkeypatch.context() as mp:
            mp.setattr(rt._native, "geodetic_xyz", None)
            assert raw(EarthLocation.from_geodetic(*args)) == expected
        assert raw(EarthLocation.from_geodetic(*args)) == expected
    assert counts == {NATIVE: 1, REFERENCE: 5}


@pytest.mark.parametrize("scope", ["angle_lists", "angle_parsing", "quantities"])
def test_first_import_while_nested(scope):
    src = """
import sys, rastropy as rt
from astropy.coordinates import EarthLocation as E
from astropy.units import deg
before = vars(E)["from_geodetic"]
original = E.from_geodetic(22., 39.)
with getattr(rt, "accelerate_" + sys.argv[1])(), rt.accelerate_geodetic():
    assert E.from_geodetic(22., 39.).value.tobytes() == original.value.tobytes()
assert vars(E)["from_geodetic"] is before
from rastropy.coordinates import _geodetic as g
with rt.accelerate_geodetic(), rt.capture_dispatch() as counts:
    assert E.from_geodetic(22.*deg, 39.*deg).value.tobytes() == original.value.tobytes()
assert vars(E)["from_geodetic"] is before
if g._SUPPORTED and rt._native.short_stack_fp_supported():
    assert counts[g._NAME, "rust", "ellipsoid"] == 1, counts
else:
    assert not counts
"""
    subprocess.run([sys.executable, "-B", "-c", src, scope], check=True, timeout=60)


@ACTIVE
def test_native_shapes_and_invalid_inputs():
    scalar = np.array(0.0)
    a = np.arange(9, dtype="f8")
    z = np.zeros(9)
    convert = rt._native.geodetic_xyz
    assert convert(scalar, scalar, scalar, 0, 0).shape == (3,)
    assert convert(a[:1], scalar, scalar, 1, 0).shape == (1, 3)
    assert convert(a, a, a, 2, 4).shape == (9, 3)
    assert convert(a, scalar, scalar, 3, 0) is None
    assert convert(a, scalar, scalar, 0, 8) is None
    bad = [
        a[:0],
        a[::2],
        a[:-1],
        a[::-1],
        a.reshape(3, 3),
        np.ndarray(2, dtype="f8", buffer=bytearray(17), offset=1),
        *[np.array([x]) for x in (-361, 361.0, 1e-130, np.inf, np.nan)],
    ]
    for x in bad:
        assert convert(x.astype("f8", copy=False), z, scalar, 1, 0) is None
    extra = np.broadcast_to(scalar, (impl._MAX_ROWS + 1,))
    assert convert(extra, scalar, scalar, 1, 0) is None
    assert impl._array(extra, u.deg, u.rad, 1) is None
    assert convert(a, scalar, scalar, 2, 1) is None
    assert convert(a, np.array([90.1]), scalar, 0, 0) is None
    assert convert(a, scalar, np.array([-100001.0]), 0, 0) is None
    assert convert(a, scalar, np.array([1.1e5]), 0, 4) is None
    for invalid in (a.astype("f4"), a.astype(">f8"), a.astype("i8")):
        try:
            result = convert(invalid, z, scalar, 1, 0)
        except TypeError:
            continue
        assert result is None


@pytest.mark.parametrize("preload", [True, False])
def test_standard_cosmology_registration_and_unrelated_custom_converters(preload):
    # Importing cosmology changes the global registry. Exercise both import
    # orders without leaking that change to the remainder of the suite.
    src = """
import sys
import astropy.units as u
from astropy.coordinates import EarthLocation as E
if sys.argv[1] == "True":
    import astropy.cosmology
import rastropy as rt
from rastropy.coordinates import _geodetic as g
from astropy.cosmology import units as cu
before = E.from_geodetic(51.0, 12.0).value.tobytes()
with rt.accelerate_geodetic(), rt.capture_dispatch() as counts:
    for unit in (None, cu.redshift, u.pixel):
        if unit is None:
            x = E.from_geodetic(51.0, 12.0)
        else:
            with u.set_enabled_equivalencies([(unit, None, lambda v: v)]):
                x = E.from_geodetic(51.0, 12.0)
        assert x.value.tobytes() == before
if g._SUPPORTED and rt._native.short_stack_fp_supported():
    assert counts == {(g._NAME, "rust", "ellipsoid"): 1,
                      (g._NAME, "astropy", "outside fast domain"): 2}, counts
else:
    assert not counts
"""
    subprocess.run([sys.executable, "-B", "-c", src, str(preload)], check=True, timeout=90)
