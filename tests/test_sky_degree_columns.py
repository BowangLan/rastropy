"""Differential checks for vectorized degree pairs and frame construction."""

import pickle
import warnings
from contextlib import nullcontext

import astropy.coordinates as ac
import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import SkyCoord as Original

import rastropy as r
import rastropy.coordinates as rc
from rastropy.coordinates import SkyCoord as Local

ROUTE = ("coordinates.SkyCoord.columns", "rust", "canonical degrees")
NORMALIZE = ac.Angle._convert_unit_to_angle_unit


def snapshot(sky):
    frame = sky.frame
    rep = sky.data
    state = frame.cache["representation"]
    assert state[("UnitSphericalRepresentation", False)] is rep

    def layout(a):
        return (
            type(a),
            tuple(vars(a)),
            a.shape,
            a.dtype.str,
            a.strides,
            a.flags.num,
            a.unit,
            a.base is None,
            a.value.tobytes(),
        )

    return (
        tuple(vars(sky)),
        tuple(vars(frame)),
        type(frame),
        tuple(vars(rep)),
        type(rep),
        tuple(state),
        tuple(rep.differentials),
        sky.shape,
        sky.isscalar,
        sky.masked,
        sky.representation_type,
        sky.differential_type,
        layout(rep.lon),
        layout(rep.lat),
        rep.lon.wrap_angle is ac.Longitude._default_wrap_angle,
    )


def observed(fn):
    with warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter("always")
        result, error = None, None
        try:
            result = fn()
        except Exception as exc:
            error = (type(exc), str(exc))
    return result, error, [(w.category, str(w.message)) for w in ws]


def compare(args, kwargs, *, scoped=True, native=True, warm=False):
    original = Original.__init__, Original.__array_function__
    inputs = [x for x in (*args, *kwargs.values()) if isinstance(x, np.ndarray)]

    def stored():
        return [
            (
                x.flags.num,
                x.view(np.ndarray).tobytes(),
                tuple(vars(x)) if hasattr(x, "__dict__") else (),
            )
            for x in inputs
        ]

    saved = stored()
    samples = []
    for candidate in (False, True):
        cls = Original if scoped or not candidate else Local
        NORMALIZE.cache_clear()
        if warm:
            NORMALIZE(u.deg)
            NORMALIZE(u.rad)
        with (
            r.accelerate_coordinates() if scoped and candidate else nullcontext(),
            r.capture_dispatch() as calls,
        ):
            out, err, ws = observed(lambda: cls(*args, **kwargs))
        assert (Original.__init__, Original.__array_function__) == original
        assert calls[ROUTE] == int(candidate and native)
        assert stored() == saved
        samples.append((out, err, ws, NORMALIZE.cache_info()))
    expected, actual = samples
    assert expected[1:] == actual[1:]
    if expected[1]:
        assert not native
        return
    a, b = expected[0], actual[0]
    assert type(a) is Original and type(b) is (Original if scoped else Local)
    assert snapshot(a) == snapshot(b)
    assert b.frame.representation_info is a.frame.representation_info
    if not native:
        return
    assert b.frame is not a.frame and b.frame.cache is not a.frame.cache
    assert not np.shares_memory(b.data.lon, b.data.lat)
    for x in inputs:
        assert not np.shares_memory(b.data.lon, x) and not np.shares_memory(b.data.lat, x)
    text, err, notes = observed(a.to_string)
    got, error, warnings_seen = observed(b.to_string)
    assert np.array_equal(text, got) and (err, notes) == (error, warnings_seen)
    restored = pickle.loads(pickle.dumps(b))
    assert restored.data.lon.value.tobytes() == a.data.lon.value.tobytes()
    assert restored.data.lat.value.tobytes() == a.data.lat.value.tobytes()
    a.data.lon.view(np.ndarray).flat[0] = 42.0
    b.data.lon.view(np.ndarray).flat[0] = 42.0
    for obj in (a, b):
        obj.frame.cache.clear()
    assert np.array_equal(a.cartesian.xyz.value, b.cartesian.xyz.value)
    assert stored() == saved


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
@pytest.mark.parametrize("shape", [(), (1,), (8,), (19, 11)])
@pytest.mark.parametrize("form", ["numeric", "named", "quantity", "named_quantity", "mixed_units"])
@pytest.mark.parametrize("frame", [ac.ICRS, "galactic"])
@pytest.mark.parametrize("scoped", [False, True])
def test_columns(dtype, shape, form, frame, scoped):
    rng = np.random.default_rng(211)
    x = np.asarray(rng.uniform(0, 360, shape), dtype=dtype)
    y = np.asarray(rng.uniform(-90, 90, shape), dtype=dtype)
    x.flat[:4] = [-0.0, 0.0, np.nextafter(dtype(360), dtype(0)), np.nextafter(dtype(0), dtype(1))]
    y.flat[:4] = [-90.0, 90.0, -0.0, 0.0]
    x.flags.writeable = False
    kwargs = dict(frame=frame)
    if "quantity" in form:
        x, y = x << u.deg, y << u.deg
    else:
        kwargs["unit"] = ("deg", u.deg) if form == "mixed_units" else "deg"
    if form.startswith("named"):
        kwargs.update(dict(ra=x, dec=y) if frame is ac.ICRS else dict(l=x, b=y))
        args = ()
    else:
        args = (x, y)
    compare(args, kwargs, scoped=scoped, warm=scoped)


@pytest.mark.parametrize("kind", [float, np.float64, np.float32])
@pytest.mark.parametrize("frame", ["icrs", ac.Galactic])
def test_scalar(kind, frame):
    compare((kind(-0.0), kind(90.0)), dict(frame=frame, unit=u.deg))


@pytest.mark.parametrize(
    "reason",
    [
        "angle",
        "negative",
        "bad_lat",
        "wrap",
        "nan",
        "inf",
        "mismatch",
        "empty",
        "broadcast",
        "stride",
        "fortran",
        "mixed_endian",
        "unaligned",
        "metadata",
        "float16",
        "mixed",
        "bool",
        "unit",
        "frame",
        "units",
        "partial",
        "extra",
        "wrong_names",
        "extra_args",
        "no_units",
        "wrong_unit",
        "mask",
        "readonly_invalid",
        "hooks",
        "distance",
        "none",
        "reversed",
        "3d",
        "column",
        "mixed_quantity",
    ],
)
def test_delegate(reason):
    from astropy.table import Column

    x, y = np.arange(32, dtype=float), np.linspace(-90, 90, 32)
    kw = {"unit": "deg"}
    if reason == "negative":
        x[-1] = -0.25
    if reason == "angle":
        x = ac.Longitude(x, u.deg)
    if reason == "bad_lat":
        y[-1] = np.nextafter(90.0, np.inf)
    if reason == "wrap":
        x[0] = 360.0
    if reason == "nan":
        x[1] = np.nan
    if reason == "inf":
        y[13] = np.inf
    if reason == "mismatch":
        x = x[:-1]
    if reason == "empty":
        x, y = x[:0], y[:0]
    if reason == "broadcast":
        y = y[:1]
    if reason == "stride":
        x, y = x[::2], y[::2]
    if reason == "fortran":
        x, y = x.reshape(4, 8).T, y.reshape(4, 8).T
    if reason == "mixed_endian":
        x = x.astype(x.dtype.newbyteorder())
    if reason == "unaligned":
        x = np.ndarray((32,), dtype=float, buffer=bytearray(257), offset=1)
    if reason == "metadata":
        x, y = x << u.deg, y << u.deg
        x.info.name = "star"
    if reason == "float16":
        x, y = x.astype("f2"), y.astype("f2")
    if reason == "mixed":
        x = x.astype("f4")
    if reason == "bool":
        x = x > 0
    if reason == "unit":
        kw["unit"] = (u.hourangle, u.deg)
    if reason == "frame":
        kw["frame"] = "fk5"
    if reason == "units":
        kw["unit"] = ["deg"]
    if reason == "extra":
        kw["obstime"] = "J2000"
    if reason == "wrong_names":
        kw.update(b=y, l=x)
    if reason == "no_units":
        kw = {}
    if reason == "wrong_unit":
        kw["unit"] = "m"
    if reason == "mask":
        x = np.ma.array(x, mask=x > 12)
    if reason == "readonly_invalid":
        x[0] = 361.0
        x.flags.writeable = False
    if reason == "hooks":

        class Sub(np.ndarray):
            pass

        x = x.view(Sub)
    if reason == "distance":
        kw["distance"] = np.ones_like(x) * u.kpc
    if reason == "none":
        kw["unit"] = None
    if reason == "reversed":
        x, y = x[::-1], y[::-1]
    if reason == "3d":
        x, y = x.reshape(4, 4, 2), y.reshape(4, 4, 2)
    if reason == "column":
        x = Column(x, name="x")
    if reason == "mixed_quantity":
        y = y << u.deg
    args = (x, y)
    if reason == "partial":
        args = (x,)
    if reason == "wrong_names":
        args = ()
    if reason == "extra_args":
        args = (x, y, x, x)
    compare(args, kw, native=False)


@pytest.mark.parametrize(
    "mode,kind",
    [
        (mode, kind)
        for mode in ("build", "helper", "join", "stack")
        for kind in ("vector", "frame", "single", "mixed")
        if mode in ("build", "helper") or kind in ("vector", "single")
    ],
)
def test_angle_cache_cold_and_warm(mode, kind):

    def call(candidate):
        cls = Local if candidate else Original
        x = cls(np.arange(64.0), np.arange(64.0), unit="deg")
        seq = list(x.frame) if kind == "frame" else list(x) if kind == "single" else [x] * 32
        if kind == "mixed":
            seq = [x[0], x[1:4]] * 17
        helper = rc.concatenate if candidate else ac.concatenate
        fn = dict(build=cls, helper=helper, join=np.concatenate, stack=np.stack)[mode]
        NORMALIZE.cache_clear()
        observations = []
        for _ in range(2):
            obj, err, ws = observed(lambda: fn(seq))
            observations.append((err, ws, NORMALIZE.cache_info(), None if err else obj.shape))
        return observations

    assert call(False) == call(True)


def test_buffer_edges_and_empty():
    validate = r._native.sky_degrees
    for dtype in ("f4", "f8"):
        x = np.zeros(257, dtype)
        assert validate(x, x)
        assert not validate(x, x[:-1])
        assert not validate(x[::2], x[::2])
        assert not validate(x[:0], x[:0])
        assert not validate(x, x.astype(">f8"))
        assert not validate(x, x.reshape(1, -1))
        item = np.empty(16_000_001, dtype)
        assert not validate(item, item)
        assert not validate(x.reshape(1, 1, -1), x.reshape(1, 1, -1))


@pytest.mark.parametrize(
    "mode", ["environment", "disable", "hook", "frame_cache", "copy", "numpy", "wrong_type"]
)
def test_caller_controls(monkeypatch, mode):
    x = np.arange(32, dtype=float)

    def run():
        with r.capture_dispatch() as log:
            result = Local(ra=x, dec=x, unit="deg", copy=mode != "copy")
        assert ROUTE not in log
        return result

    if mode == "hook":
        orig = ac.Latitude._validate_angles
        seen = []

        def observe(*args, **kwargs):
            seen.append(1)
            return orig(*args, **kwargs)

        monkeypatch.setattr(ac.Latitude, "_validate_angles", observe)
        run()
        assert seen
    elif mode == "frame_cache":
        ref = Original(x, x, unit="deg")
        info = ref.frame.representation_info[ac.SphericalRepresentation]
        monkeypatch.setitem(info, "names", ("alpha", "delta", "distance"))
        expected = observed(lambda: Original(ra=x, dec=x, unit="deg"))
        actual = observed(run)
        assert expected[1:] == actual[1:] and expected[1] is not None
    elif mode == "environment":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        run()
    elif mode == "disable":
        with r.use_backend("astropy"):
            run()
    elif mode == "numpy":
        with np.errstate(invalid="raise"):
            run()
    elif mode == "wrong_type":
        monkeypatch.setattr(r._native, "sky_degrees", lambda *args: pytest.fail())
        run()
    else:
        run()


def test_mutating_array_is_observed_before_every_new_construction():
    x = np.linspace(2, 188, 4096)
    y = np.linspace(-80, 80, 4096)
    with r.accelerate_coordinates(), r.capture_dispatch() as log:
        first = Original(x, y, unit=u.deg)
        x[0] = 10.0
        second = Original(x, y, unit=u.deg)
        y[-1] = 100.0
        with pytest.raises(ValueError, match="Latitude angle"):
            Original(x, y, unit=u.deg)
    assert first.data.lon.degree[0] == 2.0
    assert second.data.lon.degree[0] == 10.0
    assert second.data.lat.degree[-1] == 80.0
    assert log[ROUTE] == 2


def test_signalling_nan_and_payloads_delegate():
    for precision, integer, signalling in [
        ("f4", "u4", 0x7F800001),
        ("f8", "u8", 0x7FF0000000000001),
    ]:
        x = np.ones(32, dtype=precision)
        y = x.copy()
        x.view(integer)[22] = signalling
        assert not r._native.sky_degrees(x, y)
        assert not r._native.sky_degrees(y, x)
        compare((x, y), {"unit": "deg"}, native=False)
        assert x.view(integer)[22] == signalling


@pytest.mark.parametrize("warm", [False, True])
def test_first_scope_does_not_construct_rotations(warm):
    """Run in a new interpreter so a previous import cannot mask startup effects."""
    import subprocess
    import sys
    from pathlib import Path

    code = """
import sys
from pathlib import Path
from astropy import units as u
from astropy.coordinates import Angle, SkyCoord
import rastropy
assert Path(rastropy.__file__).resolve() == Path(sys.argv[1]).resolve()
assert 'rastropy.coordinates' not in sys.modules
cache = Angle._convert_unit_to_angle_unit
def reset():
    cache.cache_clear()
    if sys.argv[2] == 'True':
        cache(u.deg)
reset()
expected = SkyCoord(ra=83.63, dec=22.01, unit='deg')
reference = cache.cache_info()
reset()
before = cache.cache_info()
scope = rastropy.accelerate_coordinates()
assert cache.cache_info() == before
with scope, rastropy.capture_dispatch() as routes:
    assert cache.cache_info() == before
    actual = SkyCoord(ra=83.63, dec=22.01, unit='deg')
assert cache.cache_info() == reference
assert routes == {('coordinates.SkyCoord.columns', 'rust', 'canonical degrees'): 1}
assert actual.data.lon == expected.data.lon and actual.data.lat == expected.data.lat
"""
    subprocess.run(
        [sys.executable, "-B", "-c", code, str(Path(r.__file__).resolve()), str(warm)], check=True
    )
