"""Differential observations on astronomy representation conversions and rotations."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import (
    CartesianDifferential,
    Distance,
    SkyCoord,
)
from astropy.coordinates import (
    CartesianRepresentation as C,
)
from astropy.coordinates import (
    SphericalRepresentation as S,
)
from astropy.coordinates import (
    UnitSphericalRepresentation as U,
)
from astropy.units.quantity_helper.converters import UFUNC_HELPERS
from astropy.utils.masked import Masked

import rastropy
from rastropy import _geometry as g
from rastropy import _native

N = 4096


def raw(q):
    levels = []
    ptr = q
    while ptr is not None:
        levels.append(
            (
                type(ptr),
                ptr.shape,
                ptr.strides,
                ptr.dtype.str,
                ptr.flags.num,
                tuple(vars(ptr)) if hasattr(ptr, "__dict__") else (),
            )
        )
        ptr = ptr.base
    return levels, q.unit, np.asarray(q).tobytes()


def snapshot(rep):
    parts = [getattr(rep, k) for k in rep.components]
    if isinstance(rep, C) and rep._xyz is not None:
        parts.append(rep._xyz)
    return (
        type(rep),
        tuple(vars(rep)),
        getattr(rep, "_xyz_axis", None),
        tuple(rep.differentials),
        [raw(q) for q in parts],
        [np.shares_memory(a, b) for a in parts for b in parts],
        getattr(getattr(rep, "lon", None), "wrap_angle", None),
    )


def observe(rep, fn, method, native=True):
    start = snapshot(rep)

    def run(scoped):
        with (
            warnings.catch_warnings(record=True) as caught,
            rastropy.capture_dispatch() as counts,
            rastropy.accelerate_geometry() if scoped else nullcontext(),
        ):
            warnings.simplefilter("always")
            try:
                result = fn()
            except (TypeError, ValueError, RuntimeError, FloatingPointError) as e:
                saved = (type(e), str(e))
            else:
                for k in result.components:
                    for j in rep.components:
                        assert not np.shares_memory(getattr(rep, j), getattr(result, k))
                saved = snapshot(result)
        assert snapshot(rep) == start
        return (saved, [(w.category, str(w.message)) for w in caught]), counts

    original, off = run(False)
    candidate, on = run(True)
    assert not off and candidate == original
    hits = [key[1] for key in on if key[0].endswith(method)]
    assert hits == (["rust"] if native else ["astropy"])


def vectors(unit=u.m, n=N, mask=0, packed=False, split=False):
    rng = np.random.default_rng(29)
    v = rng.normal(size=(n, 3))
    v[:10] = [
        [0.0, -0.0, 0.0],
        [-0.0, 0.0, -0.0],
        [0.0, 0.0, 1.0],
        [0.0, 0.0, -1.0],
        [-1.0, -0.0, -0.0],
        [-1.0, 0.0, 0.0],
        [1e-301, -1e-301, 1e-300],
        [np.nan, 1.0, -1.0],
        [np.nan, np.nan, np.nan],
        [2.0**400, -(2.0**400), 2.0**400],
    ]
    if packed:
        return C(u.Quantity(v, unit, copy=False), xyz_axis=-1, copy=False)
    args = [
        Distance(x, unit, allow_negative=True, copy=False)
        if (mask >> i) & 1
        else u.Quantity(x, unit, copy=False)
        for i, x in enumerate(v.T)
    ]
    return C(*args, copy=split)


@pytest.mark.parametrize("mask", range(8))
@pytest.mark.parametrize("dtype", ["f8", "i1", "i2", "i4", "i8", "u1", "u2", "u4", "u8"])
@pytest.mark.parametrize("split", [True, False])
def test_rotations(mask, dtype, split):
    c = vectors(mask=mask, split=split)
    m = np.array([[0, 1, 0], [0, 0, 1], [1 if dtype[0] == "u" else -1, 0, 0]], dtype=dtype).T
    for item in (c.x, c.y, c.z, m):
        item.flags.writeable = False
    observe(c, lambda: c.transform(m), "CartesianRepresentation.transform")


@pytest.mark.parametrize("value", [2**53, 2**53 + 1, -(2**53), -(2**53) - 1, np.iinfo("i8").max])
def test_integer_conversion_edge(value):
    c = vectors(mask=7)
    matrix = np.diag([value, 1, 1])
    observe(
        c, lambda: c.transform(matrix), "CartesianRepresentation.transform", abs(value) <= 2**53
    )


@pytest.mark.parametrize("cls", [S, U])
@pytest.mark.parametrize("n", [N, N + 1, 16383])
@pytest.mark.parametrize("unit", [u.one, u.m, u.km / u.s, u.pc])
@pytest.mark.parametrize("layout", ["interleaved", "split", "packed", "distance"])
def test_polar(cls, n, unit, layout):
    mask = 4 if layout == "distance" and unit in (u.m, u.pc) else 0
    c = vectors(unit, n, mask, packed=layout == "packed", split=layout == "split")
    for item in (c.x, c.y, c.z):
        item.flags.writeable = False
    observe(c, lambda: cls.from_cartesian(c), cls.__name__ + ".from_cartesian")


@pytest.mark.parametrize("lonunit", [u.rad, u.deg, u.arcsec])
@pytest.mark.parametrize("latunit", [u.rad, u.deg, u.arcsec])
@pytest.mark.parametrize("radius", [None, u.m, u.pc, u.one, u.km / u.s, u.deg])
@pytest.mark.parametrize("n", [N, N + 1, 12001])
def test_rectangular(lonunit, latunit, radius, n):
    rng = np.random.default_rng(n)
    lon, lat = rng.uniform(-360, 360, n), rng.uniform(-90, 90, n)
    lon[:8] = [0.0, -0.0, 180.0, 360.0, -360.0, np.nan, 0.0, 359.99999999999994]
    lat[:8] = [-90.0, 90.0, -0.0, 0.0, np.nan, 0.0, -0.0, np.nextafter(90.0, 0.0)]
    args = [(lon * u.deg).to(lonunit), (lat * u.deg).to(latunit)]
    cls = U if radius is None else S
    if radius is not None:
        r = rng.random(n)
        r[:5] = [-0.0, 0.0, np.nan, 2.0**400, 1e-310]
        args.append(r * radius)
    s = cls(*args, copy=False)
    for name in s.components:
        getattr(s, name).flags.writeable = False
    observe(s, lambda: s.to_cartesian(), cls.__name__ + ".to_cartesian")


@pytest.mark.parametrize("cls", [U, S])
@pytest.mark.parametrize(
    "issue",
    [
        "small",
        "stride",
        "extra",
        "endian",
        "masked",
        "float32",
        "err",
        "inf",
        "mixed_nan",
        "signal",
        "huge",
        "diff",
        "helper",
        "binding",
        "attributes",
    ],
)
def test_delegate_from(cls, issue, monkeypatch):
    c = vectors(n=N - 1 if issue == "small" else N)
    if issue == "stride":
        c = c[::-1]
    if issue == "extra":
        c.x.tag = 1
    if issue == "endian":
        c = C(u.Quantity(c.x.value.astype(">f8"), u.m, dtype=">f8"), c.y, c.z, copy=False)
    if issue == "masked":
        c = C(Masked(c.x, mask=np.arange(N) % 2 == 0), c.y, c.z, copy=False)
    if issue == "float32":
        c = C(np.ones(N, dtype="f4") * u.m, c.y, c.z, copy=False)
    if issue == "inf":
        c.x.value[-1] = np.inf
    if issue == "mixed_nan":
        c.x.value.view("u8")[8] = 0xFFF8000000000042
    if issue == "signal":
        c.x.value.view("u8")[-1] = 0x7FF0000000000031
    if issue == "huge":
        c.y.value[-1] = np.nextafter(2.0**400, np.inf)
    if issue == "diff":
        c = c.with_differentials(CartesianDifferential(np.ones((3, N)) * u.m / u.s))
    if issue == "binding":
        monkeypatch.setattr(_native, "polar_rows", None)
    if issue == "attributes":
        c.comment = 1
    if issue == "helper":
        cls.from_cartesian(c)
        fn, helper = g._CONVERTERS["c2s" if cls is U else "p2s"]
        monkeypatch.setitem(UFUNC_HELPERS, fn, lambda *a: helper(*a))
    with np.errstate(over="raise") if issue == "err" else nullcontext():
        observe(c, lambda: cls.from_cartesian(c), cls.__name__ + ".from_cartesian", False)


@pytest.mark.parametrize("cls", [S, U])
@pytest.mark.parametrize(
    "issue",
    [
        "small",
        "float",
        "angles",
        "err",
        "extra",
        "info",
        "infinite",
        "bad_lat",
        "binding",
        "wide",
        "missing",
    ],
)
def test_delegate_to(cls, issue, monkeypatch):
    a = np.arange(N - 1 if issue == "small" else N, dtype="f4" if issue == "float" else "f8")
    angle = u.hourangle if issue == "angles" else u.deg
    s = cls(a * angle, (a % 80) * u.deg, *([np.ones(len(a)) * u.m] if cls is S else []))
    if issue == "extra":
        s.info_tag = 1
    if issue == "info":
        s.lon.info.name = "lon"
    if issue == "infinite":
        s.lon.value[-1] = np.inf
    if issue == "bad_lat":
        s.lat.value[-1] = 300.0
    if issue == "binding":
        monkeypatch.setattr(_native, "spherical_rows", None)
    if issue == "wide":
        s.lon.value[-1] = 500.0
    if issue == "missing":
        s.lat.value.view("u8")[-1] = 0x7FF0000000000001
    with np.errstate(invalid="raise") if issue == "err" else nullcontext():
        observe(s, lambda: s.to_cartesian(), cls.__name__ + ".to_cartesian", False)


@pytest.mark.parametrize("fn", ["spherical_rows", "polar_rows"])
@pytest.mark.parametrize(
    "issue", ["alias", "overlap", "readonly", "short", "strided", "empty", "endian"]
)
def test_private_scratch(fn, issue):
    n = 0 if issue == "empty" else 32
    x = np.ones(n)
    y, z = x.copy(), x.copy()
    out = np.zeros((n, 3))
    a, b, c = [np.zeros(n) for _ in range(3)]
    if issue == "alias":
        x = out[:, 1] if fn == "spherical_rows" else b
    if issue == "overlap":
        if fn == "polar_rows":
            a = c
        else:
            z = out.reshape(-1)[1 : n + 1]
    if issue == "readonly":
        b.flags.writeable = out.flags.writeable = False
    if issue == "short":
        x = x[:-1]
    if issue == "strided":
        z = z[::-1]
    if issue == "endian":
        x = x.astype(">f8")
    with pytest.raises((RuntimeError, ValueError, TypeError)):
        if fn == "spherical_rows":
            _native.spherical_rows(x, y, z, [1.0, 1.0], out)
        else:
            _native.polar_rows(x, y, z, a, b, c)
    assert not any(np.any(v) for v in [a, b, c, out])


@pytest.mark.parametrize("cls", [U, S])
def test_restoration_and_context(cls):
    saved = [vars(cls)[k] for k in ("from_cartesian", "to_cartesian")]
    c = vectors()
    cls.from_cartesian(c)

    def route():
        with rastropy.capture_dispatch() as log:
            cls.from_cartesian(c)
        return log

    with pytest.raises(ValueError, match="scope cleanup"), rastropy.accelerate_geometry():
        assert inspect.signature(cls.from_cartesian) == inspect.signature(
            saved[0].__get__(None, cls)
        )
        assert route()
        assert not Context().run(route)
        with ThreadPoolExecutor(1) as pool:
            assert not pool.submit(copy_context().run, route).result()
        with rastropy.use_backend("astropy"):
            assert not route()
        raise ValueError("scope cleanup")
    assert [vars(cls)[k] for k in ("from_cartesian", "to_cartesian")] == saved


@pytest.mark.parametrize("cls", [S, U])
def test_saved_aliases_follow_original(cls):
    c = vectors()
    c.x.value[9] = c.y.value[9] = c.z.value[9] = 1.0  # Keep norm below the radius limit.
    inverse = cls.from_cartesian
    s = inverse(c)
    forward = s.to_cartesian
    ref_forward, ref_inverse = snapshot(forward()), snapshot(inverse(c))
    with rastropy.accelerate_geometry(), rastropy.capture_dispatch() as log:
        assert snapshot(forward()) == ref_forward
        assert snapshot(inverse(c)) == ref_inverse
        assert not any(k[0].endswith(("to_cartesian", "from_cartesian")) for k in log)
        assert snapshot(s.to_cartesian()) == ref_forward
        assert snapshot(cls.from_cartesian(c)) == ref_inverse
        assert (
            sum(
                n
                for (name, backend, _), n in log.items()
                if backend == "rust" and name.endswith(("to_cartesian", "from_cartesian"))
            )
            == 2
        )


@pytest.mark.parametrize("distance", [False, True])
@pytest.mark.parametrize("n", [N, 16385])
def test_observed_frame_graph(distance, n):
    def run():
        x = np.linspace(0.0, 1.0, n)
        source = SkyCoord(
            ra=360 * x * u.deg, dec=(180 * x - 90) * u.deg, distance=x * u.pc if distance else None
        )
        before = snapshot(source.data)
        gal = source.galactic
        icrs = gal.icrs
        assert before == snapshot(source.data)
        return [
            (
                type(sc.frame),
                snapshot(sc.data),
                snapshot(sc.cartesian),
                tuple(sc.frame.cache["representation"]),
            )
            for sc in (source, gal, icrs)
        ]

    expected = run()
    with rastropy.accelerate_geometry(), rastropy.capture_dispatch() as log:
        assert run() == expected
    assert any(k[0].endswith(".to_cartesian") and k[1] == "rust" for k in log)
