"""List-to-angle parity, including views, units, failure order and constructor state."""

import inspect
import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle, Latitude, Longitude, SkyCoord
from astropy.table import QTable
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _native
from rastropy.coordinates import SkyCoord as Local
from rastropy.coordinates import _angle_lists as impl

NORMALIZE = Angle._convert_unit_to_angle_unit
ORIGINAL = vars(Angle)["__new__"]
READY = impl._SUPPORTED and _native.short_stack_fp_supported()
CLASSES = [Angle, Latitude, Longitude]
SKY = ("coordinates.SkyCoord.columns", "rust", "degree lists")
SCOPE = rt.accelerate_angle_lists
N = 41


class Custom(Angle):
    pass


def route(cls, reason="numeric list"):
    return "coordinates." + cls.__name__, "rust", reason


def observe(fn, scope, warm=False):
    NORMALIZE.cache_clear()
    if warm:
        for unit in (None, u.deg, "deg", u.rad):
            NORMALIZE(unit)
    with warnings.catch_warnings(record=True) as seen, rt.capture_dispatch() as calls:
        warnings.simplefilter("always")
        with scope():
            obj = error = None
            try:
                obj = fn()
            except Exception as exc:
                error = type(exc), str(exc)
        info = NORMALIZE.cache_info()
    assert vars(Angle)["__new__"] is ORIGINAL
    return obj, (error, [(w.category, str(w.message)) for w in seen], info), calls


def layout(a):
    chain = []
    while a is not None:
        wrap = getattr(a, "_wrap_angle", None)
        chain.append(
            (
                type(a),
                tuple(vars(a)) if hasattr(a, "__dict__") else (),
                id(getattr(a, "_unit", None)),
                wrap is Longitude._default_wrap_angle,
                None if wrap is None else (wrap.value, wrap.unit, id(wrap)),
                a.dtype.str,
                a.shape,
                a.strides,
                a.flags.num,
                np.asarray(a).tobytes(),
            )
        )
        a = a.base
    return chain


def compare(make, *, native=True, reason="numeric list", warm=False):
    ref, expected, _ = observe(make, nullcontext, warm)
    got, actual, calls = observe(make, SCOPE, warm)
    assert expected == actual
    if not native or not READY:
        assert not calls
    else:
        assert calls == {route(type(ref), reason): 1}
    if expected[0] is not None:
        assert not native
        return
    assert layout(ref) == layout(got)
    assert not np.shares_memory(got, ref)
    assert pickle.dumps(ref) == pickle.dumps(got)
    assert np.array_equal(got.radian, ref.radian, equal_nan=True)
    if native:
        before = ref.value.tobytes()
        got.view(np.ndarray)[0] = 0.75
        assert got.base[0].value == 0.75 and ref.value.tobytes() == before


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("scalar", [float, int, np.float64, np.float32, np.int32, np.int64])
@pytest.mark.parametrize("policy", [True, False, None])
def test_ordinary_number_lists(cls, scalar, policy):
    seq = [scalar(i % 90) for i in range(N)]
    if scalar in (float, np.float64, np.float32):
        seq[0] = scalar(-0.0)
    saved = np.asarray(seq).tobytes()
    compare(lambda: cls(seq, "deg", copy=policy), warm=policy is True)
    compare(lambda: cls(angle=seq, unit=u.deg))
    assert np.asarray(seq).tobytes() == saved


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("source", [*CLASSES, u.Quantity])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("unit", [None, u.deg, "degree"])
def test_angle_lists_and_cross_class_constraints(cls, source, dtype, unit):
    data = source(np.linspace(0.5, 90, N, dtype=dtype), unit=u.deg)
    seq = list(data)
    saved = [layout(x) for x in seq]
    native = {cls, source} != {Longitude, Latitude}
    compare(
        lambda: cls(seq, unit=unit),
        native=native,
        reason="angle list",
        warm=dtype == "f4",
    )
    assert saved == [layout(x) for x in seq]


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("unit", [u.rad, "rad", u.hourangle, u.arcsec, "mas", u.arcmin])
def test_other_units(cls, unit):
    seq = np.linspace(0.0, 1.5, N).tolist()
    native = cls is Angle or unit in (u.rad, "rad") or (cls is Longitude and unit is u.hourangle)
    compare(lambda: cls(seq, unit), native=native)


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("n", [0, 1, 31, 32, 33, 65])
def test_minimum_length(cls, n):
    compare(lambda: cls([1.5] * n, u.deg), native=n >= 32)


@pytest.mark.parametrize(
    "cls,unit,exceptional,native",
    [
        (Latitude, u.deg, -90.0, True),
        (Latitude, u.deg, 90.0, True),
        (Latitude, u.deg, np.nextafter(90.0, np.inf).item(), False),
        (Latitude, u.rad, -np.pi / 2, True),
        (Latitude, u.rad, np.nextafter(-np.pi / 2, -2.0).item(), False),
        (Longitude, u.deg, np.nextafter(360.0, 0.0).item(), True),
        (Longitude, u.deg, 360.0, False),
        (Longitude, u.deg, -1e-30, False),
        (Longitude, u.rad, 2 * np.pi, False),
        (Longitude, u.hourangle, 24.0, False),
        (Angle, u.mas, -1e18, True),
        (Angle, u.m, 1.0, False),
        (Angle, None, 1.0, False),
        (Longitude, u.deg, float("inf"), False),
        (Angle, u.deg, float("nan"), False),
        (Latitude, u.deg, float("-inf"), False),
        (Angle, u.deg, 2**53, True),
        (Angle, u.deg, 2**53 + 1, False),
        (Angle, u.deg, 2**98, False),
    ],
)
def test_boundaries_and_exact_reference_errors(cls, unit, exceptional, native):
    seq = [type(exceptional)(1)] * N
    seq[17] = exceptional
    compare(lambda: cls(seq, unit=unit), native=native)


def test_mutation_between_constructions_and_independent_storage():
    seq = [0.125] * N
    with SCOPE(), rt.capture_dispatch() as calls:
        first = Latitude(seq, unit=u.deg)
        seq[0] = 90.0
        second = Latitude(seq, unit=u.deg)
        seq[-1] = -91.0
        with pytest.raises(ValueError, match="Latitude"):
            Latitude(seq, unit=u.deg)
        seq[-1] = 0.0
        third = Latitude(seq, unit=u.deg)
    assert calls[route(Latitude)] == 3 * int(READY)
    assert first[0].value == 0.125 and second[0].value == 90 and third[-1].value == 0
    assert not np.shares_memory(first, second)
    assert not np.shares_memory(second, third)


@pytest.mark.parametrize("kind", ["angle", "quantity", "longitude"])
def test_extra_attributes_and_heterogeneous_lists(kind):
    cls = {"angle": Angle, "quantity": u.Quantity, "longitude": Longitude}[kind]
    seq = list(cls(np.linspace(0.0, 89.0, N), unit=u.deg))
    dest = Angle if kind == "quantity" else cls
    seq[20].info.name = "custom"
    compare(lambda: dest(seq), native=False)
    seq[20] = cls(1, unit=u.rad)
    compare(lambda: dest(seq), native=False)
    seq[20] = 17.0
    compare(lambda: dest(seq, u.deg), native=False)


def test_foreign_elements_do_not_run_before_astropy_and_integers_defer():
    log = []

    class Number:
        def __float__(self):
            log.append("float")
            raise RuntimeError("untrusted scalar")

        def __eq__(self, other):
            log.append("equal")
            return False

        def __array__(self, *args, **kwargs):
            log.append("array")
            return np.asarray(10.0)

    seq = [0.5] * N + [Number()]
    assert _native.angle_numbers(seq) is None and not log
    events = []
    for context in (nullcontext, SCOPE):
        log.clear()
        _, state, calls = observe(lambda: Angle(seq, u.deg), context)
        events.append((list(log), state))
        assert not calls
    assert events[0] == events[1] and events[0][0]
    for values in ((3.0, 1.5), [1, True], [2**54, 1], [1, 1.0], [1.0, np.nan], [1.0]):
        assert _native.angle_numbers(values) is None


@pytest.mark.parametrize("case", ["none", "bad", "duplicate", "tuple", "convert", "custom"])
def test_other_signatures_and_classes(case):
    seq = [0.5] * N
    args, kw = [seq, u.deg], {}
    cls = Angle
    if case == "none":
        kw["dtype"] = None
    elif case == "bad":
        kw["extra"] = 3
    elif case == "duplicate":
        kw["angle"] = seq
    elif case == "tuple":
        args[0] = tuple(seq)
    elif case == "convert":
        args[0] = list(Angle(seq, u.rad))
    elif case == "custom":
        cls = Custom
    compare(lambda: cls(*args, **kw), native=False)


def sky_state(sky):
    rep = sky.data
    frame = sky.frame
    assert frame.cache["representation"][("UnitSphericalRepresentation", False)] is rep
    return (
        tuple(vars(sky)),
        type(frame),
        tuple(vars(frame)),
        tuple(frame.cache["representation"]),
        type(rep),
        tuple(vars(rep)),
        tuple(rep.differentials),
        sky.shape,
        sky.masked,
        layout(rep.lon),
        layout(rep.lat),
        sky.cartesian.xyz.value.tobytes(),
    )


@pytest.mark.parametrize("mode", ["angle", "scoped", "local"])
@pytest.mark.parametrize("form", ["positional", "named", "galactic", "pairs", "extra"])
@pytest.mark.parametrize("scalar", [float, np.float32, int])
def test_ordinary_skycoord_lists(mode, form, scalar):
    lon, lat = [scalar(i) for i in range(N)], [scalar(i - 30) for i in range(N)]
    args, kw = (lon, lat), {"unit": "deg"}
    if form == "named":
        args, kw = (), dict(ra=lon, dec=lat, unit=(u.deg, "deg"))
    if form == "galactic":
        args, kw = (), dict(l=lon, b=lat, frame="galactic", unit=u.deg)
    if form == "pairs":
        args = (list(zip(lon, lat, strict=True)),)
    if form == "extra":
        kw["frame"] = "fk5"
    ref, state, _ = observe(lambda: SkyCoord(*args, **kw), nullcontext)
    cls = Local if mode == "local" else SkyCoord
    context = {"local": nullcontext, "scoped": rt.accelerate_coordinates, "angle": SCOPE}
    got, actual, calls = observe(lambda: cls(*args, **kw), context[mode])
    assert actual == state and actual[0] is None
    assert type(got) is cls and sky_state(ref) == sky_state(got)
    if mode == "angle":
        assert calls[route(Longitude)] == calls[route(Latitude)] == int(READY)
    else:
        assert calls[SKY] == int(READY and form not in ("pairs", "extra"))
    assert not np.shares_memory(got.data.lat, got.data.lon)
    original = got.data.lon[1].value
    lon[1] = 78.0
    assert got.data.lon[1].value == original
    restored = pickle.loads(pickle.dumps(got))
    assert restored.data.lon.value.tobytes() == ref.data.lon.value.tobytes()


@pytest.mark.parametrize("kind", ["crossing", "latitude", "nan", "shape", "dtype", "quantity"])
def test_local_lists_do_not_bypass_validation(kind):
    lon, lat = [2.0] * N, [0.5] * N
    if kind == "crossing":
        lon[9] = -0.5
    elif kind == "latitude":
        lat[0] = 90.0000000000001
    elif kind == "nan":
        lat[-1] = np.nan
    elif kind == "shape":
        lat.pop()
    elif kind == "dtype":
        lat[:] = map(np.float32, lat)
    else:
        lat = list(lat * u.deg)
    ref, state, _ = observe(lambda: SkyCoord(lon, lat, unit="deg"), nullcontext)
    got, actual, calls = observe(lambda: Local(lon, lat, unit="deg"), nullcontext)
    assert SKY not in calls and state == actual
    if ref is not None:
        assert sky_state(got) == sky_state(ref)


def table_state(t):
    for col in t.columns.values():
        assert col.info.parent_table is t
    return (
        type(t),
        t.masked,
        t.meta,
        t.colnames,
        t.primary_key,
        [(c.info.name, c.info.description, c.info.meta, layout(c)) for c in t.columns.values()],
    )


@pytest.mark.parametrize("form", ["dicts", "columns", "masked", "metadata"])
def test_qtable_of_individual_observations(form):
    az = Longitude(np.arange(N) * 6.0, u.deg)
    alt = Latitude(np.linspace(-45, 40, N), u.deg)
    zenith = 90 * u.deg - alt
    rows = [
        dict(obs_id=i, position=a, elevation=b, zenith=c)
        for i, (a, b, c) in enumerate(zip(az, alt, zenith, strict=True))
    ]
    meta = {"obs": [0, 1, 2]}
    data = {k: [row[k] for row in rows] for k in rows[0]} if form == "columns" else rows
    if form == "metadata":
        rows[11]["position"].info.description = "retained input"

    def create():
        return QTable(data, meta=meta, masked=form == "masked")

    ref, expected, _ = observe(create, nullcontext)
    got, actual, calls = observe(create, SCOPE)
    assert actual == expected and actual[0] is None
    for cls in CLASSES:
        active = READY and not (cls is Longitude and form == "metadata")
        assert calls[route(cls, "angle list")] == int(active)
    assert table_state(ref) == table_state(got)
    assert pickle.dumps(ref) == pickle.dumps(got)
    got["zenith"][7] = 0 * u.deg
    assert rows[7]["zenith"].value == ref["zenith"][7].value != 0
    assert not np.shares_memory(got["zenith"], zenith)


def test_original_bindings_stale_calls_thread_and_context():
    data = [0.75] * N
    old = Angle.__new__
    with rt.capture_dispatch() as calls, SCOPE():
        retained = Angle.__new__
        assert inspect.signature(retained) == inspect.signature(old)
        with SCOPE():
            Angle(data, unit=u.deg)
        with rt.use_backend("astropy"):
            Angle(data, unit=u.deg)
        with rt.capture_dispatch() as other:
            context = copy_context()
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(context.run, Angle, data, u.deg).result()
            assert not other
        stale = copy_context()
        assert Context().run(Angle, data, u.deg).shape == (N,)
    assert calls[route(Angle)] == int(READY)
    assert vars(Angle)["__new__"] is ORIGINAL
    with rt.capture_dispatch() as inactive:
        assert retained(Angle, data, u.deg).unit is u.deg
        assert not inactive
    assert stale.run(retained, Angle, data, u.deg).shape == (N,)
    assert calls[route(Angle)] == int(READY)
    with pytest.raises(RuntimeError, match="sentinel"), SCOPE():
        raise RuntimeError("sentinel")
    assert vars(Angle)["__new__"] is ORIGINAL


def test_disabled_and_replaced_bindings(monkeypatch):
    seq = [1.25] * N
    with SCOPE(), rt.capture_dispatch() as calls:
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
        assert Angle(seq, unit=u.rad)[0].value == 1.25
        monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION")
        with np.errstate(over="raise"):
            Angle(seq, u.rad)
        with monkeypatch.context() as patch:
            patch.setattr(_native, "angle_numbers", lambda x: pytest.fail("replaced"))
            Angle(seq, u.rad)
        assert not calls

    def replacement(*args, **kwargs):
        return ORIGINAL.__func__(*args, **kwargs)

    try:
        with SCOPE():
            Angle.__new__ = staticmethod(replacement)
        assert Angle.__new__ is replacement
        with rt.capture_dispatch() as calls, SCOPE():
            Angle(seq, u.deg)
            assert not calls
    finally:
        Angle.__new__ = ORIGINAL


@given(
    st.lists(
        st.floats(allow_nan=False, allow_infinity=False, width=64),
        min_size=32,
        max_size=55,
    )
)
@settings(max_examples=80, deadline=None)
def test_native_number_copy_is_bitwise_independent(values):
    result = _native.angle_numbers(values)
    assert result.dtype is np.dtype(float)
    assert result.flags.owndata and result.base is None
    assert result.tobytes() == np.array(values).tobytes()
    result[0] = 0.0
    assert _native.angle_numbers(values).tobytes() == np.array(values).tobytes()


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_extremes_and_neighboring_values(dtype):
    tiny = np.finfo(dtype).smallest_subnormal
    high = np.finfo(dtype).max
    seq = [dtype(v) for v in (-0.0, 0.0, tiny, -tiny, high, -high)] * 6
    copied = _native.angle_numbers(seq)
    assert copied.dtype == np.dtype(dtype)
    assert copied.tobytes() == np.array(seq).tobytes()
    compare(lambda: Angle(seq, u.deg))
    for cls, limit in ((Latitude, np.pi / 2), (Longitude, 2 * np.pi)):
        for value, admit in (
            (np.nextafter(dtype(limit), dtype(0.0)), True),
            (dtype(limit), cls is Latitude),
            (np.nextafter(dtype(limit), dtype(np.inf)), False),
        ):
            data = [value] * N
            compare(lambda: cls(data, u.rad), native=admit)


@pytest.mark.parametrize("source", [float, Longitude, Angle])
def test_outer_custom_wrap_and_inner_default_identity(source):
    data = np.linspace(0.0, 359.9, N)
    seq = data.tolist() if source is float else list(source(data, u.deg))
    wrap = Angle(180.0, u.deg)
    before = np.array([float(x) if source is float else x.value for x in seq]).tobytes()
    compare(
        lambda: Longitude(seq, u.deg, wrap_angle=wrap),
        reason="numeric list" if source is float else "angle list",
    )
    assert before == np.array([float(x) if source is float else x.value for x in seq]).tobytes()
    if source is Longitude:
        seq[18] = Longitude(17.0, u.deg, wrap_angle=wrap)
        compare(lambda: Angle(seq), native=False)
        compare(lambda: Longitude(seq), native=False)
        assert seq[18].wrap_angle is wrap


@pytest.mark.parametrize("source", [Angle, Latitude, Longitude, u.Quantity])
def test_read_only_repeated_scalar_and_edited_scalar(source):
    owner = source([6.0], u.deg)
    x = owner[0]
    x.flags.writeable = False
    seq = [x] * N
    cls = Angle if source is u.Quantity else source
    compare(lambda: cls(seq), reason="angle list")
    assert all(v is x and not v.flags.writeable and v.value == 6 for v in seq)
    if source is Longitude or source is Latitude:
        x.flags.writeable = True
        x.view(np.ndarray)[()] = -370

        # Astropy can change the input Longitude while wrapping a scalar.
        # Recreate the changed initial state before each observation.
        def execute(scope):
            x.view(np.ndarray)[()] = -370
            got, state, calls = observe(lambda: cls(seq), scope)
            return state, calls, layout(x), None if got is None else layout(got)

        expected = execute(nullcontext)
        assert execute(SCOPE) == expected
        assert not expected[1]


def test_reject_changed_subclass_methods_and_unusual_keywords(monkeypatch):
    base = Latitude._set_unit
    events = []

    def observe_unit(self, unit):
        events.append(self.shape)
        return base(self, unit)

    monkeypatch.setattr(Latitude, "_set_unit", observe_unit)
    for context in (nullcontext, SCOPE):
        events.clear()
        _, state, calls = observe(lambda: Latitude([1.0] * N, u.deg), context)
        assert not calls
        if context is nullcontext:
            expected = state, list(events)
        else:
            assert (state, events) == expected
    assert events.count(()) >= N


@pytest.mark.parametrize(
    "outer,inner",
    [
        ("angle_parsing", "angle_lists"),
        ("angle_lists", "angle_parsing"),
        ("quantities", "angle_lists"),
        ("angle_lists", "quantities"),
    ],
)
def test_first_import_inside_another_scope(outer, inner):
    import subprocess
    import sys

    # Only a fresh interpreter can reproduce a first import of the inner module.
    program = """
import sys
import rastropy as rt
from astropy.coordinates import Angle, SkyCoord
from astropy.units import deg, Quantity
outer, inner = sys.argv[1:]
old = vars(Angle)["__new__"], vars(Quantity)["__new__"], SkyCoord.__init__
def scope(s):
    return getattr(rt, "accelerate_" + s)()
def restored():
    assert (vars(Angle)["__new__"], vars(Quantity)["__new__"], SkyCoord.__init__) == old
try:
    with scope(outer), scope(inner):
        assert Angle([3.] * 50, deg).shape == (50,)
except RuntimeError as e:
    assert inner == 'angle_parsing' and 'canonical original Angle' in str(e)
restored()
from rastropy.coordinates import _angle_lists as impl
supported = impl._SUPPORTED and rt._native.short_stack_fp_supported()
for s, method in (('angle_lists', 'coordinates.Longitude'),
                  ('coordinates', 'coordinates.SkyCoord.columns')):
    with rt.capture_dispatch() as calls, scope(s):
        assert SkyCoord([2.]*50, [3.]*50, unit='deg').shape == (50,)
    assert any(k[0] == method for k in calls) == supported, (s, calls)
    restored()
with scope('angle_parsing') as guard:
    if supported:
        assert guard.installed
restored()
"""
    subprocess.run([sys.executable, "-B", "-c", program, outer, inner], check=True, timeout=90)


def test_direct_numeric_helper_rejects_length_over_limit():
    seq = [1.0] * (impl._MAX + 1)
    assert _native.angle_numbers(seq) is None
    seq.pop()
    got = _native.angle_numbers(seq)
    assert got.shape == (impl._MAX,) and (got == 1).all()
