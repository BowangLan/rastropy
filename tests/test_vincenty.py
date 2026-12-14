"""Compare complete returned angles and caller-visible state at both entry points."""

import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle, SkyCoord, baseframe
from astropy.table import Table

import rastropy
from rastropy import _native
from rastropy.coordinates import SkyCoord as Local

ROUTE = ("coordinates.SkyCoord.separation", "rust", "degree Vincenty")
NORMAL = Angle._convert_unit_to_angle_unit
DTYPES = ("<f4", ">f4", "<f8", ">f8")


def fields(a):
    return (
        type(a),
        a.dtype.str,
        a.shape,
        a.strides,
        a.flags.num,
        type(a.base),
        tuple(vars(a)),
        str(a.unit),
        np.asarray(a.value).tobytes(),
        np.asarray(a.mask).tobytes() if hasattr(a, "mask") else None,
        repr(a.info._attrs) if "info" in vars(a) else None,
    )


def snap(s):
    frame = s.frame
    return (
        tuple(vars(s)),
        tuple(vars(frame)),
        tuple(frame.cache),
        tuple(frame.cache["representation"]),
        tuple(vars(s.data)),
        fields(s.data.lon),
        fields(s.data.lat),
    )


def make(cls, dtype, shape, frame, second, table):
    size = int(np.prod(shape))
    t = np.dtype(dtype).type
    hi = np.nextafter(t(360), t(0))
    small = np.nextafter(t(0), t(1))
    x = np.array([0.0, hi, 180.0, -0.0, small, 90.0, 0.0, 270.0], dtype=dtype)
    y = np.array([-0.0, 90.0, 0.0, -90.0, small, 89.99999, 12.0, -45.0], dtype=dtype)
    rng = np.random.default_rng(226 + second)
    lon = rng.uniform(0, 360, size).astype(dtype)
    lat = rng.uniform(-90, 90, size).astype(dtype)
    n = min(size, len(x))
    lon[:n] = np.roll(x, second)[:n]
    lat[:n] = np.roll(y, -second)[:n]
    if second and n >= 8:
        lon[0], lat[0] = 180.0, 0.0
        lon[1], lat[1] = 0.0, -90.0
        lon[2], lat[2] = 180.0, 0.0
        lon[3], lat[3] = 180.0, 90.0
        lon[4], lat[4] = small, small
    if table:
        tab = Table([lon, lat], names=["RA", "DEC"], units=["deg", "deg"], copy=False)
        tab["RA"].info.description = "pilot"
        tab["DEC"].info.meta["release"] = [1, "two"]
        lon, lat = tab["RA"], tab["DEC"]
    obj = cls(lon.reshape(shape), lat.reshape(shape), unit="deg", frame=frame)
    if second:
        obj.data.lon.flags.writeable = False
    return obj


def observe(a, b, scoped):
    original = (SkyCoord.__init__, SkyCoord.__array_function__, baseframe.angular_separation)
    before = snap(a), snap(b)
    NORMAL.cache_clear()
    with (
        rastropy.capture_dispatch() as events,
        warnings.catch_warnings(record=True) as seen,
        rastropy.accelerate_coordinates() if scoped else nullcontext(),
    ):
        warnings.simplefilter("always")
        try:
            result = a.separation(b)
        except (TypeError, ValueError, FloatingPointError) as error:
            outcome = (type(error), str(error))
        else:
            assert isinstance(result, Angle) and result.unit is u.deg
            assert not any(
                np.shares_memory(result, x) for s in (a, b) for x in (s.data.lon, s.data.lat)
            )
            outcome = fields(result)
    assert original == (
        SkyCoord.__init__,
        SkyCoord.__array_function__,
        baseframe.angular_separation,
    )
    after = snap(a), snap(b)
    return (
        before,
        after,
        outcome,
        [(v.category, str(v.message)) for v in seen],
        NORMAL.cache_info(),
    ), events


@pytest.mark.parametrize("left", DTYPES)
@pytest.mark.parametrize("right", DTYPES)
@pytest.mark.parametrize("local", [True, False])
@pytest.mark.parametrize("case", ["scalar", "point", "center", "pair", "image", "tile", "tail"])
def test_degree_pair(left, right, local, case):
    a, b = {
        "scalar": ((), ()),
        "point": ((), (129,)),
        "center": ((33,), ()),
        "pair": ((1025,), (1025,)),
        "image": ((17, 21), (17, 21)),
        "tile": ((65536,), ()),
        "tail": ((65539,), (65539,)),
    }[case]
    frame = "galactic" if case in ("pair", "point", "tile") else "icrs"

    def pair(cls):
        return (
            make(cls, left, a, frame, False, case in ("image", "pair", "tail")),
            make(SkyCoord, right, b, frame, True, case in ("image", "pair")),
        )

    ref, off = observe(*pair(SkyCoord), False)
    actual, on = observe(*pair(Local if local else SkyCoord), not local)
    assert not off and on == {ROUTE: 1}
    assert actual == ref
    assert actual[2][0] is Angle and not actual[3]


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize(
    "mode",
    [
        "empty",
        "rank",
        "broadcast",
        "mismatch",
        "nan",
        "wrap",
        "pole",
        "metadata",
        "disabled",
        "backend",
        "errors",
        "equivalencies",
        "rad",
        "masked",
        "strided",
        "hook",
    ],
)
def test_guards(dtype, mode, monkeypatch):
    def pair():
        n = 0 if mode == "empty" else 16
        shape = (2, 2, 4) if mode == "rank" else (n,)
        a = make(SkyCoord, dtype, shape, "icrs", False, False)
        b = make(
            SkyCoord,
            dtype,
            {"mismatch": (7,), "broadcast": (1,)}.get(mode, shape),
            "icrs",
            True,
            False,
        )
        if mode == "nan":
            a.data.lon.view(np.ndarray)[-1] = np.nan
        if mode == "wrap":
            a.data.lon.view(np.ndarray)[-1] = 360.0
        if mode == "pole":
            a.data.lat.view(np.ndarray)[-1] = 91.0
        if mode == "metadata":
            a.data.lon.info.meta = {"instrument": {3}}
        if mode == "rad":
            a = SkyCoord(np.arange(n) * 0.03, np.zeros(n), unit="rad")
        if mode == "masked":
            a[5] = np.ma.masked
        if mode == "strided":
            a, b = a[::2], b[::2]
        return a, b

    if mode == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    if mode == "hook":
        monkeypatch.setattr(
            _native,
            "vincenty_f32" if dtype.endswith("4") else "vincenty_f64",
            lambda *args: pytest.fail("foreign kernel called"),
        )
    a, b = pair()
    c, d = pair()
    with (
        np.errstate(all="raise") if mode == "errors" else nullcontext(),
        rastropy.use_backend("astropy") if mode == "backend" else nullcontext(),
        u.set_enabled_equivalencies(u.spectral()) if mode == "equivalencies" else nullcontext(),
    ):
        # The reference may reject incompatible shapes. Compare exact errors with fresh operands.
        expected, off = observe(a, b, False)
        actual, on = observe(c, d, True)
    assert not off
    assert not on
    assert expected == actual


def test_context_ownership(monkeypatch):
    a, b = (
        make(SkyCoord, "f8", (), "icrs", False, False),
        make(SkyCoord, "f8", (50,), "icrs", True, False),
    )
    original = baseframe.angular_separation

    def count():
        with rastropy.capture_dispatch() as calls:
            a.separation(b)
        return calls[ROUTE]

    assert threading.current_thread() is threading.main_thread()
    with pytest.raises(KeyError), rastropy.accelerate_coordinates():
        with rastropy.accelerate_coordinates():
            context = copy_context()
            assert count() == 1 and Context().run(count) == 0
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert pool.submit(context.run, count).result() == 0
        raise KeyError
    assert baseframe.angular_separation is original
    with rastropy.accelerate_coordinates():
        assert count() == 1 and context.run(count) == 0

    def foreign(*args):
        return original(*args)

    with monkeypatch.context() as m:
        m.setattr(baseframe, "angular_separation", foreign)
        with rastropy.accelerate_coordinates():
            assert count() == 0
        assert baseframe.angular_separation is foreign
    with monkeypatch.context() as m:
        m.setattr(baseframe, "angular_separation", original)
        with rastropy.accelerate_coordinates():
            baseframe.angular_separation = foreign
            assert count() == 0
        assert baseframe.angular_separation is foreign
    assert baseframe.angular_separation is original


@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_rust_term_order_and_lengths(dtype):
    fn = _native.vincenty_f32 if dtype == "f4" else _native.vincenty_f64
    rng = np.random.default_rng(417)
    for n in (1, 7, 18, 255, 1024, 65536):
        vectors = rng.uniform(-1, 1, (6, n)).astype(dtype)
        vectors[:, :1] = -0.0
        for lsize, rsize in ((1, n), (n, 1), (n, n)):
            sd, cd, s1, c1, s2, c2 = [
                v[:k] for v, k in zip(vectors, [n, n, lsize, lsize, rsize, rsize], strict=True)
            ]
            actual = fn(sd, cd, s1, c1, s2, c2)
            expect = (c2 * sd, c1 * s2 - s1 * c2 * cd, s1 * s2 + c1 * c2 * cd)
            for a, b in zip(actual, expect, strict=True):
                assert a.tobytes() == b.tobytes() and a.dtype == b.dtype
                assert not np.shares_memory(a, vectors)
    for n in (0, 65537):
        with pytest.raises(ValueError, match="tile"):
            fn(*[np.ones(n, dtype=dtype)] * 6)
    with pytest.raises(ValueError, match="tile"):
        fn(sd, cd, s1[:1], c1, s2, c2)
    with pytest.raises(ValueError, match="contiguous"):
        fn(sd[::2], cd, s1, c1, s2, c2)


def test_preserve_dimensionless_conversion_state():
    def forbidden(*args):
        pytest.fail("directly convertible units must not use equivalencies")

    def pair():
        return make(SkyCoord, "f8", (512,), "icrs", False, False), make(
            SkyCoord, ">f4", (), "icrs", True, False
        )

    with u.set_enabled_equivalencies(
        [(u.deg, u.rad, forbidden, forbidden), *u.dimensionless_angles()]
    ):
        expected, off = observe(*pair(), False)
        actual, on = observe(*pair(), True)
    assert actual == expected and not off and not on


def test_default_redshift_equivalency():
    from astropy.cosmology import units as cu

    with u.set_enabled_equivalencies([(cu.redshift, None)]):
        a = make(SkyCoord, "f8", (512,), "icrs", False, False)
        b = make(SkyCoord, ">f4", (), "icrs", True, False)
        expected, off = observe(a, b, False)
        actual, on = observe(a, b, True)
    assert actual == expected and not off and on == {ROUTE: 1}
