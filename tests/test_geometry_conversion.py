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


def observe(rep, fn, method, native=True, *, workers=None):
    start = snapshot(rep)

    def run(scoped):
        with (
            warnings.catch_warnings(record=True) as caught,
            rastropy.capture_dispatch() as counts,
            rastropy.accelerate_geometry(workers=workers) if scoped else nullcontext(),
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


@pytest.mark.parametrize("shape", [(64, 64), (2, 16, 129), (503, 401)])
@pytest.mark.parametrize("workers", [1, 3])
@pytest.mark.parametrize("kind", [S, U])
def test_image_and_cube_coordinates(shape, workers, kind):
    n = np.prod(shape)
    index = np.arange(n, dtype=float).reshape(shape)
    lon = ((index % 1024 - 512) * 2.0) * u.arcsec
    lat = ((index // 1024 - 74) * 1.8) * u.arcsec
    lon.value.ravel()[::119] = np.nan
    coords = kind(lon, lat, *([np.ones(shape) * u.au] if kind is S else []))
    for k in coords.components:
        getattr(coords, k).flags.writeable = False
    observe(coords, lambda: coords.to_cartesian(), "to_cartesian", workers=workers)
    packed = coords.to_cartesian()
    observe(packed, lambda: kind.from_cartesian(packed), "from_cartesian", workers=workers)
    for interleaved in (False, True):
        components = [getattr(packed, k) for k in "xyz"]
        c = C(*components, copy=not interleaved)
        assert c.x.strides[-1] == (24 if interleaved else 8)
        m = np.array([[0.5, 0.25, 1.0], [0, -1, 0], [1, 0, -0.0]])
        observe(c, lambda: c.transform(m), "transform", workers=workers)
        observe(c, lambda: kind.from_cartesian(c), "from_cartesian", workers=workers)


@pytest.mark.parametrize("n", [131071, 131072, 131073, 196609])
@pytest.mark.parametrize("bad", [False, True])
def test_chunk_edges_and_late_declines(n, bad):
    c = vectors(n=n, split=True)
    k = (n + 1) // 2
    c.x.value[k - 1 : k + 2] = [-0.0, +0.0, np.nan]
    if bad:
        c.z.value[-1] = np.nextafter(2.0**400, np.inf)
    observe(c, lambda: c.transform(np.eye(3)), "transform", not bad, workers=2)
    observe(c, lambda: S.from_cartesian(c), "from_cartesian", not bad, workers=2)
    lon = np.linspace(0, 360, n) * u.deg
    radii = np.ones(n) * u.m
    if bad:
        radii[-1] = np.inf * u.m
    s = S(lon, np.zeros(n) * u.rad, radii)
    observe(s, lambda: s.to_cartesian(), "to_cartesian", not bad, workers=2)


@pytest.mark.parametrize("shape", [(1, 8192), (4, 4, 32, 8), (63, 65)])
def test_unadmitted_dimensions_use_astropy(shape):
    values = np.ones(shape)
    c = C(*(values * u.pc for _ in range(3)))
    observe(c, lambda: c.transform(np.eye(3)), "transform", False, workers=3)
    observe(c, lambda: U.from_cartesian(c), "from_cartesian", False, workers=3)
    s = S(values * u.rad, values * u.rad, values * u.m)
    observe(s, lambda: s.to_cartesian(), "to_cartesian", False, workers=3)


@pytest.mark.parametrize("layout", ["transposed", "reverse", "broadcast", "sliced"])
def test_image_layout_declines(layout):
    a = np.arange(128 * 128).reshape(128, 128)
    q = (a * 0.00001) * u.m
    values = {
        "transposed": q.T,
        "reverse": q[::-1],
        "broadcast": np.broadcast_to(q[0], q.shape, subok=True),
        "sliced": q[:, ::2],
    }[layout]
    c = C(values, values, values, copy=False)
    observe(c, lambda: S.from_cartesian(c), "from_cartesian", False, workers=2)
    observe(c, lambda: c.transform(np.eye(3)), "transform", False, workers=2)


@pytest.mark.parametrize("value", [0, -1, 9, True, 2.0, "3", np.int32(2)])
def test_worker_argument(value):
    with pytest.raises(ValueError, match="workers"):
        rastropy.accelerate_geometry(workers=value)


def test_geometry_worker_limits(monkeypatch):
    monkeypatch.delenv("RAYON_NUM_THREADS", raising=False)
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    assert g._limit(None) == 8
    monkeypatch.setenv("OMP_NUM_THREADS", "4,2")
    monkeypatch.setenv("RAYON_NUM_THREADS", "3")
    assert g._limit(None) == 3
    assert g._limit(6) == 6
    for value in ("", "0", "-1", "a", "2" * 10000):
        monkeypatch.setenv("RAYON_NUM_THREADS", value)
        assert g._limit(None) == 4


@pytest.mark.parametrize("shape", [(64, 65), (11, 19, 23)])
@pytest.mark.parametrize("inplace", [True, False])
@pytest.mark.parametrize("unit", [u.rad, u.deg, u.arcsec])
def test_image_angle_wraps(shape, inplace, unit):
    from astropy.coordinates import Angle

    half = (180 * u.deg).to_value(unit)
    edges = np.array([-half, -0.0, 0.0, half])
    values = np.resize(
        np.concatenate([edges, np.nextafter(edges, -np.inf), np.nextafter(edges, np.inf)]), shape
    )

    def run(scoped):
        angle = Angle(values, unit=unit)
        with (
            rastropy.capture_dispatch() as calls,
            rastropy.accelerate_geometry(workers=3) if scoped else nullcontext(),
        ):
            result = angle.wrap_at(180 * u.deg, inplace=inplace)
        assert (result is None) == inplace
        assert not np.shares_memory(angle, values)
        if result is not None:
            assert not np.shares_memory(result, angle)
        return (raw(angle), raw(result) if result is not None else None), calls

    reference, off = run(False)
    trial, on = run(True)
    assert not off and trial == reference
    assert list(on) == [("coordinates.Angle._wrap_at", "rust", "single turn")]


def check_product(left, right, operation, native=True, workers=3):
    def evaluate():
        if operation == "norm":
            return left.norm()
        return getattr(left, operation)(other=right)

    before = snapshot(left), snapshot(right)
    previous = getattr(C, operation)
    observed = []
    for scoped in (False, True):
        with (
            warnings.catch_warnings(record=True) as caught,
            rastropy.capture_dispatch() as calls,
            rastropy.accelerate_geometry(workers=workers) if scoped else nullcontext(),
        ):
            warnings.simplefilter("always")
            try:
                result = evaluate()
            except (ValueError, TypeError, FloatingPointError) as exc:
                state = (type(exc), str(exc))
            else:
                state = snapshot(result) if operation == "cross" else raw(result)
                payload = result.x if operation == "cross" else result
                for q in (left, right):
                    assert not any(np.shares_memory(payload, getattr(q, k)) for k in q.components)
        observed.append((state, [(w.category, str(w.message)) for w in caught]))
        assert getattr(C, operation) is previous
        assert before == (snapshot(left), snapshot(right))
        if not scoped:
            assert not calls
    assert observed[0] == observed[1]
    backends = [k[1] for k in calls if k[0].endswith("." + operation)]
    assert backends == ["rust" if native else "astropy"]


@pytest.mark.parametrize("shape", [(4096,), (64, 65), (9, 32, 17), (517, 389)])
@pytest.mark.parametrize("layout", ["plain", "strided", "distance", "mixed", "same"])
@pytest.mark.parametrize("operation", ["norm", "dot", "cross"])
def test_direct_components(shape, layout, operation):
    rng = np.random.default_rng(376)
    values = rng.normal(size=(*shape, 3))
    triples = values.reshape(-1, 3)
    triples[:8] = [
        [-0.0] * 3,
        [0.0, 1, -0.0],
        [1, -1, 0],
        [-np.nan, 1, 2],
        [np.nan] * 3,
        [2.0**400, 0.0, 0.0],
        [1e-300, -1e-301, 1e-302],
        [1, 1, np.nextafter(1.0, 0.0)],
    ]
    a = Distance if layout == "distance" else u.Quantity
    b = Distance if layout in ("distance", "mixed") else u.Quantity
    if a is Distance:
        values = np.abs(values)
    left = C(
        *(a(v, u.pc, copy=False) for v in np.moveaxis(values, -1, 0)), copy=layout != "strided"
    )
    other = rng.uniform(0.0, 1.0, size=(3, *shape))
    other[:, 0] = 1
    right = left if layout == "same" else C(*(b(v, u.km) for v in other), copy=False)
    for rep in left, right:
        for k in rep.components:
            getattr(rep, k).flags.writeable = False
    check_product(left, right, operation)


@pytest.mark.parametrize("operation", ["norm", "dot", "cross"])
@pytest.mark.parametrize(
    "issue", ["infinity", "large", "endian", "packed", "nan", "diffs", "state"]
)
def test_direct_product_declines(operation, issue):
    n = 131073
    values = np.ones((3, n))
    if issue == "infinity":
        values[1, -1] = np.inf
    if issue == "large":
        values[2, -1] = np.nextafter(2.0**400, np.inf)
    if issue == "nan":
        values[0:2, -1] = [np.nan, -np.nan]
    if issue == "endian":
        values = values.astype(">f8")
    left = C(*(u.Quantity(v, u.m, copy=False) for v in values), copy=False)
    if issue == "packed":
        left = C(values * u.m, xyz_axis=0)
    if issue == "state":
        left.extra = True
    if issue == "diffs":
        left = left.with_differentials(CartesianDifferential(values * u.m / u.s))
    right = C(*(v * u.s for v in np.ones((3, n))))
    check_product(left, right, operation, False)


@pytest.mark.parametrize("operation", ["dot", "cross"])
@pytest.mark.parametrize("size", [1, 3])
def test_product_broadcast_or_failure(operation, size):
    a, b = vectors(split=True), vectors(split=True)[:size]
    check_product(a, b, operation, False)


@pytest.mark.parametrize("issue", ["overlap", "size", "strided", "readonly", "unknown"])
def test_raw_product_destinations(issue):
    x = np.arange(4097, dtype=float)
    values = x[:-1]
    result = np.empty(4096)
    if issue == "overlap":
        result = x[1:]
    if issue == "size":
        result = result[:1]
    if issue == "strided":
        result = np.zeros((4096, 3))[:, 2]
    if issue == "readonly":
        result.flags.writeable = False
    before = x.tobytes()
    with pytest.raises((ValueError, TypeError, RuntimeError)):
        _native.cartesian_product(
            *([values] * 6), result, "other" if issue == "unknown" else "dot", 4
        )
    assert x.tobytes() == before


@pytest.mark.parametrize("operation", ["dot", "cross"])
@pytest.mark.parametrize("workers", [1, 4])
def test_non_fused_cancellation(operation, workers):
    # (1+d)*(1-d) rounds to 1 before subtracting 1. A fused operation
    # would instead retain the exact residue -2**-54.
    d = 2.0**-27
    shape = (391, 683)

    def triple(*components):
        return C(*(np.full(shape, v, dtype=float) * u.m for v in components))

    if operation == "dot":
        left, right = triple(-1, 1 + d, 0), triple(1, 1 - d, 0)
        assert not left.dot(right).value.any()
    else:
        left, right = triple(1 + d, 1, 0), triple(1, 1 - d, 0)
        assert not left.cross(right).z.value.any()
    check_product(left, right, operation, workers=workers)


@pytest.mark.parametrize("operation", ["dot", "cross"])
def test_changed_conversion_is_called_once_with_exception_chain(monkeypatch, operation):
    left, right = vectors(split=True), vectors(split=True)
    seen = []

    def fail(value):
        seen.append(value is right)
        raise LookupError("no conversion")

    monkeypatch.setattr(C, "to_cartesian", fail)
    observations = []
    for scope in (nullcontext(), rastropy.accelerate_geometry()):
        with scope, rastropy.capture_dispatch() as calls, pytest.raises(TypeError) as exc:
            getattr(left, operation)(right)
        cause = exc.value.__cause__
        observations.append((exc.value.args, type(cause), cause.args))
    assert seen == [True, True]
    assert observations[0] == observations[1]
    assert observations[0][1:] == (LookupError, ("no conversion",))
    assert calls[("coordinates.CartesianRepresentation." + operation, "astropy", "reference")] == 1


def test_foreign_method_survives_exception_and_reentry():
    previous = C.norm
    original = (C.dot, C.cross, C.transform)

    def replacement(self):
        return self.x

    try:
        with pytest.raises(RuntimeError, match="interrupted"), rastropy.accelerate_geometry():
            C.norm = replacement
            raise RuntimeError("interrupted")
        assert C.norm is replacement
        assert original == (C.dot, C.cross, C.transform)
        with rastropy.accelerate_geometry():
            assert C.norm is replacement
            assert original == (C.dot, C.cross, C.transform)
    finally:
        C.norm = previous


def test_seeded_product_cubes():
    """Sweep binary64 exponents, cancellation and NaN payloads on strided cubes."""
    rng = np.random.default_rng(2792027)
    shape = (17, 89, 137)
    n = int(np.prod(shape))
    units = (u.one, u.km, u.s, u.deg, u.m / u.s, u.pc**2, u.percent, u.cm / u.m)

    def samples():
        mantissa = rng.uniform(-1.0, 1.0, (n, 3))
        return np.ldexp(mantissa, rng.integers(-1074, 401, (n, 3)))

    def cube(x, unit):
        axes = (u.Quantity(col.reshape(shape), unit, copy=False) for col in x.T)
        return C(*axes, copy=False)

    for i in range(24):
        x, y = samples(), samples()
        if i % 3 == 0:
            y[::2] = x[::2, ::-1]
        elif i % 3 == 1:
            y[::2] = -x[::2]
            x[1::13, 1] = 0.0
            y[1::13, 2] = -0.0
        else:
            # One encoding per affected row, independent payloads across rows.
            rows = np.arange(0, n, 7)
            bits = rng.integers(0, 2**51, len(rows), dtype=np.uint64)
            bits |= np.uint64(0xFFF8000000000000)
            x.view(np.uint64)[rows, 1] = bits
            y.view(np.uint64)[rows, 2] = bits
        left = cube(x, units[i % 8])
        right = cube(y, units[(3 * i + 1) % 8])
        for workers in (1, 3):
            for operation in ("norm", "dot", "cross"):
                check_product(left, right, operation, workers=workers)


@pytest.mark.parametrize("shape", [(4096,), (63, 71), (4, 64, 512)])
@pytest.mark.parametrize("operation", ["norm", "dot", "cross"])
@pytest.mark.parametrize("layout", ["packed", "both", "different", "distance"])
def test_cached_products(shape, operation, layout):
    rng = np.random.default_rng(311)
    packed = rng.uniform(1, 9, (*shape, 3))
    packed.reshape(-1, 3)[::29] = np.nan
    packed.reshape(-1, 3)[1] = [-0.0, 0.0, -0.0]
    cls = Distance if layout == "distance" else u.Quantity
    left = C(cls(packed, u.pc, copy=False), xyz_axis=-1, copy=False)
    if layout == "different":
        # get_xyz(-1) reads the cache even if one component is replaced.
        left._x = u.Quantity(np.zeros(shape), u.km)
    left._xyz.flags.writeable = False
    data = rng.normal(size=(*shape, 3)) * u.km
    if layout in ("both", "distance"):
        right = C(data, xyz_axis=-1, copy=False)
    else:
        right = C(*np.moveaxis(data, -1, 0), copy=False)
    check_product(left, right, operation, operation != "norm")
    if operation != "norm":
        check_product(right, left, operation)


@pytest.mark.parametrize("op", ["norm", "dot", "cross", "transform"])
@pytest.mark.parametrize("case", ["inf", "huge", "mixed", "signaling", "extra", "strided"])
def test_cached_late_decline(op, case):
    x = np.ones((131073, 3))
    if case == "inf":
        x[-1, -1] = np.inf
    elif case == "huge":
        x[-1, 0] = np.nextafter(2.0**400, np.inf)
    elif case == "mixed":
        x[-1] = [np.nan, -np.nan, 0]
    elif case == "signaling":
        x.view("u8")[-1, 2] = 0x7FF0000000000011
    elif case == "strided":
        x = x[::-1]
    left = C(u.Quantity(x, u.m, copy=False), xyz_axis=-1, copy=False)
    if case == "extra":
        left._xyz.note = "extra"
    if op == "transform":
        observe(left, lambda: left.transform(np.eye(3)), op, False, workers=3)
    else:
        check_product(left, left, op, False)


@pytest.mark.parametrize("workers", [1, 3])
@pytest.mark.parametrize("bits", [0x7FF8000000000000, 0xFFF8000000001234, 0x7FFFFFFFFFFFFFFF])
def test_missing_radius_and_inverse_preserve_payload(bits, workers):
    n = 131073
    index = np.arange(n)
    lon = np.linspace(-179, 179, n)
    lat = np.linspace(-90, 90, n)
    missing = np.uint64(bits).view("f8")
    radius = np.where(index % 5 == 0, 2.0, missing)
    angles = S(lon * u.deg, lat * u.deg, radius * u.m)
    observe(angles, lambda: angles.to_cartesian(), "to_cartesian", workers=workers)
    points = angles.to_cartesian()
    points.z[0::7] = -0.0 * u.m
    observe(points, lambda: S.from_cartesian(points), "from_cartesian", workers=workers)
    observe(points, lambda: U.from_cartesian(points), "from_cartesian", workers=workers)
    for matrix in [np.eye(3), np.array([[0, 0, -1], [1, 0, 0], [0, 1, 0]])]:
        observe(points, lambda: points.transform(matrix), "transform", workers=workers)
