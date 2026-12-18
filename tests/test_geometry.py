"""Public observations for Cartesian transforms and single-turn angle wrapping."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context
from itertools import permutations, product

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import Angle, CartesianDifferential, CartesianRepresentation, Longitude
from astropy.units.quantity_helper.converters import UFUNC_HELPERS

import rastropy as r
from rastropy import _geometry as g
from rastropy import _native

C = CartesianRepresentation
N = 4096
TURN = "coordinates.Angle._wrap_at"
CART = "coordinates.CartesianRepresentation.transform"


def state(a):
    if a is None:
        return None
    return (
        type(a),
        a.dtype.str,
        a.shape,
        a.strides,
        a.flags.num,
        type(a.base),
        getattr(a, "unit", None),
        tuple(vars(a)) if hasattr(a, "__dict__") else (),
        np.asarray(a).tobytes(),
    )


def collect(c):
    return (
        type(c),
        tuple(vars(c)),
        state(c._xyz),
        getattr(c, "_xyz_axis", None),
        tuple(state(getattr(c, k)) for k in "xyz"),
        [(k, type(d), state(d.d_xyz)) for k, d in c.differentials.items()],
    )


def rotation(rep, matrix, expect):
    before = collect(rep), state(matrix)

    def one(scoped):
        with (
            warnings.catch_warnings(record=True) as caught,
            r.capture_dispatch() as log,
            r.accelerate_geometry() if scoped else nullcontext(),
        ):
            warnings.simplefilter("always")
            try:
                out = rep.transform(matrix)
            except (TypeError, ValueError, RuntimeError, FloatingPointError) as e:
                data = (type(e), str(e))
            else:
                data = collect(out)
                for axis in "xyz":
                    component = getattr(out, axis)
                    assert not np.shares_memory(component, getattr(rep, axis))
                    if out._xyz is not None and component.size:
                        assert np.shares_memory(out._xyz, component)
                assert not np.shares_memory(out.xyz, matrix)
        assert (collect(rep), state(matrix)) == before
        return (data, [(w.category, str(w.message)) for w in caught]), log

    ref, empty = one(False)
    test, counts = one(True)
    assert not empty and test == ref
    assert bool(counts[CART, "rust", "matrix"]) is expect


def components(size=N, unit=u.m, layout="split", dtype="f8"):
    rng = np.random.default_rng(2279)
    a = np.asarray(rng.normal(size=(size, 3)), dtype=dtype)
    a[:5] = [[-0.0, -0.0, -0.0], [np.nan, 1, 2], [0, 0, 0], [1, 1, 1], [-0.0, 1, -1]]
    q = u.Quantity(a, unit=unit, copy=False)
    if layout == "combined":
        return C(q, xyz_axis=-1, copy=False)
    parts = q.T if layout != "reverse" else q[::-1].T
    return C(*parts, copy=layout == "split")


@pytest.mark.parametrize("order", tuple(permutations(range(3))))
@pytest.mark.parametrize("signs", tuple(product((-1.0, 1.0), repeat=3)))
def test_packed_axis_changes_against_erfa(order, signs):
    # All triples over a 16-word alphabet, including partial missing rows.
    tiny = np.finfo(np.float64).smallest_subnormal
    lower = np.finfo(np.float64).tiny
    limit = 2.0**400
    missing = np.uint64(0xFFF8000000001234).view("f8")
    alphabet = [-0.0, 0.0, missing, np.pi]
    for bound in (tiny, lower, 0.5, 1.0, np.nextafter(limit, 0.0), limit):
        alphabet.extend((-bound, bound))
    data = np.indices((16,) * 3).reshape(3, -1).T
    packed = np.ascontiguousarray(np.asarray(alphabet)[data])
    packed.flags.writeable = False
    rep = C(u.Quantity(packed, u.m, copy=False), xyz_axis=-1, copy=False)
    # get_xyz(-1) still uses the original cache.
    rep._x = np.zeros(N) * u.km
    matrix = np.full((3, 3), -0.0)
    matrix[np.arange(3), order] = signs
    rotation(rep, matrix, True)


@pytest.mark.parametrize("unit", [u.one, u.m, u.pc, u.au, u.km / u.s])
@pytest.mark.parametrize("n", [4096, 4097, 8191, 16231])
@pytest.mark.parametrize("layout", ["split", "interleaved", "combined"])
@pytest.mark.parametrize("kind", ["identity", "transpose", "scale", "cancel"])
def test_transform_unit_state_and_storage(unit, n, layout, kind):
    c = components(n, unit, layout)
    if kind == "identity":
        m = np.eye(3)
    elif kind == "transpose":
        m = np.arange(9.0).reshape(3, 3).T
    elif kind == "scale":
        m = np.full((3, 3), 2.0**400)
    else:
        m = np.array([[1.0, -1, 2**-52], [1, 1, 1], [-1, -1, -1]])
    for v in (m, c.x, c.y, c.z):
        v.flags.writeable = False
    rotation(c, m, True)


@pytest.mark.parametrize(
    "kind",
    [
        "small",
        "dtype",
        "matrix_dtype",
        "view",
        "packed",
        "matrix_units",
        "angles",
        "mixed",
        "differentials",
        "subclass",
        "extra",
        "nonfinite",
        "signals",
        "payloads",
        "big",
        "huge_matrix",
        "shape",
        "batch",
        "matrix_nan",
        "endian",
        "empty",
        "err",
        "metadata",
        "matrix_flags",
    ],
)
def test_declines_raw_state_and_original_failures(kind):
    c = components()
    m = np.eye(3)
    if kind == "small":
        c = components(N - 1)
    elif kind == "empty":
        c = components(5)[:0]
    elif kind == "dtype":
        c = components(dtype="f4")
    elif kind == "matrix_dtype":
        m = m.astype(np.float32)
    elif kind == "view":
        c = components(layout="reverse")
    elif kind == "packed":
        c = C(c.xyz, xyz_axis=0, copy=False)
    elif kind == "matrix_units":
        m = m * u.km
    elif kind == "angles":
        c = C(Angle(c.x.value, u.rad), Angle(c.y.value, u.rad), Angle(c.z.value, u.rad), copy=False)
    elif kind == "mixed":
        c = C(c.x, c.y.to(u.km), c.z)
    elif kind == "differentials":
        c = c.with_differentials(CartesianDifferential(np.ones((3, N)) * u.m / u.s))
    elif kind == "subclass":
        m = np.ma.array(m, mask=False)
    elif kind == "extra":
        c.test_state = 1
    elif kind == "nonfinite":
        c.z.value[-1] = np.inf
    elif kind == "signals":
        c.z.value.view("u8")[-1] = 0x7FF0000000000001
    elif kind == "payloads":
        c.z.value.view("u8")[1] = 0xFFF8000000000002
    elif kind == "big":
        c.z.value[-1] = np.nextafter(2.0**400, np.inf)
    elif kind == "huge_matrix":
        m[0, 0] = np.finfo(float).max
    elif kind == "shape":
        m = np.zeros((2, 2))
    elif kind == "batch":
        m = m[None, ...]
    elif kind == "matrix_nan":
        m[1, 0] = np.nan
    elif kind == "endian":
        m = m.astype(">f8")
    elif kind == "metadata":
        m = m.view(np.dtype("f8", metadata={"frame": "xyz"}))
    elif kind == "matrix_flags":
        m = np.ndarray((3, 3), dtype="f8", buffer=bytearray(73), offset=1)
    with np.errstate(invalid="raise") if kind == "err" else nullcontext():
        rotation(c, m, False)


@pytest.mark.parametrize("unit", [u.deg, u.rad, u.arcsec])
@pytest.mark.parametrize("phase", [180, 360])
@pytest.mark.parametrize("inplace", [False, True])
@pytest.mark.parametrize(
    "mode",
    [
        "adjacent",
        "subnormal",
        "negative_zero",
        "no_op",
        "quiet",
        "strided",
        "read_only",
        "wide",
        "whole_turn",
        "float32",
        "small",
        "signal",
    ],
)
def test_longitude_boundaries(unit, phase, inplace, mode):
    p = u.deg.to(unit, 360.0)
    upper = phase * u.deg.to(unit)
    lo = upper - p
    limits = np.array([lo, upper, 0.0, -0.0, upper - p / 2, lo + p / 4])
    a = np.resize(
        np.concatenate([np.nextafter(limits, -np.inf), limits, np.nextafter(limits, np.inf)]), N
    )
    if mode == "subnormal":
        a[:6] = np.array(
            [1, 2, 3, 0x8000000000000001, 0x8000000000000002, 0x8000000000000003], dtype="u8"
        ).view("f8")
    elif mode == "negative_zero":
        a[:-1] = -0.0
        a[-1] = upper
    elif mode == "no_op":
        a[:] = lo
    elif mode == "quiet":
        a.view("u8")[::3] = 0xFFF8000000000034
    elif mode == "wide":
        a[-1] = 100000 * upper
    elif mode == "whole_turn":
        a[-1] = lo - p
    elif mode == "float32":
        a = a.astype("f4")
    elif mode == "signal":
        a.view("u8")[-1] = 0x7FF0000000000001
    elif mode == "small":
        a = a[:-1]

    def run(scoped):
        x = Angle(a, unit=unit)
        if mode == "strided":
            x = x[::-1]
        if mode == "read_only":
            x.flags.writeable = False
        with (
            warnings.catch_warnings(record=True) as caught,
            r.capture_dispatch() as counts,
            r.accelerate_geometry() if scoped else nullcontext(),
        ):
            warnings.simplefilter("always")
            try:
                out = x.wrap_at(phase * u.deg, inplace=inplace)
            except (ValueError, TypeError) as err:
                result = (type(err), str(err))
            else:
                assert (out is None) == inplace
                if not inplace:
                    assert not np.shares_memory(x, out)
                result = state(out)
        return (state(x), result, [(w.category, str(w.message)) for w in caught]), counts

    ref, empty = run(False)
    test, log = run(True)
    assert not empty and ref == test
    delegate = mode in ("float32", "signal", "small", "wide") or (
        inplace and mode in ("strided", "read_only")
    )
    assert bool(log[TURN, "rust", "single turn"]) is not delegate


@pytest.mark.parametrize("unit", [u.deg, u.rad, u.arcsec])
@pytest.mark.parametrize("setting", [180, 360])
def test_longitude_public_constructor_and_mutation(unit, setting):
    raw = np.linspace(-170, 340, N) * u.deg.to(unit)

    def run(active):
        with r.capture_dispatch() as log, r.accelerate_geometry() if active else nullcontext():
            x = Longitude(raw, unit=unit, wrap_angle=setting * u.deg)
            first = state(x), state(x.wrap_angle)
            x.wrap_angle = (540 - setting) * u.deg
            second = state(x), state(x.wrap_angle)
        return (first, second), log

    expected, _ = run(False)
    actual, trace = run(True)
    assert expected == actual
    assert trace[TURN, "rust", "single turn"] >= 1


def test_lazy_registration_and_binding_changes(monkeypatch):
    c = components()
    m = np.eye(3)
    c.transform(m)
    with r.accelerate_geometry(), monkeypatch.context() as patch:

        def observe(matrix, points):
            events.append((matrix, points.shape))
            return g._RXP(matrix, points)

        events = []
        patch.setattr(g.cartesian.erfa_ufunc, "rxp", observe)
        with r.capture_dispatch() as trace:
            c.transform(m)
        assert len(events) == 1 and events[0][0] is m and events[0][1] == (N, 3)
        assert trace[CART, "astropy", "reference"] == 1
    # The passive lookup must not eagerly register ERFA or turn a
    # missing helper into a valid native call.
    with monkeypatch.context() as patch, r.accelerate_geometry():
        patch.delitem(UFUNC_HELPERS, g._RXP)
        assert g._cartesian(c, m) is None
        assert g._RXP not in UFUNC_HELPERS


def test_scope_aliases_disabled_calls_and_restoration(monkeypatch):
    c = components()
    m = np.eye(3)
    original = C.transform, Angle._wrap_at
    expected = collect(c.transform(m))

    def evaluate(method):
        with r.capture_dispatch() as log:
            assert collect(method(c, m)) == expected
        return log

    with pytest.raises(RuntimeError, match="test cleanup"), r.accelerate_geometry():
        changed = C.transform, Angle._wrap_at
        assert all(
            a is not b and inspect.signature(a) == inspect.signature(b)
            for a, b in zip(original, changed, strict=True)
        )
        with r.accelerate_geometry():
            assert changed == (C.transform, Angle._wrap_at)
            assert evaluate(C.transform)[CART, "rust", "matrix"] == 1
        assert not evaluate(original[0])
        assert not Context().run(evaluate, C.transform)
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert not pool.submit(copy_context().run, evaluate, C.transform).result()
        with r.use_backend("astropy"):
            assert not evaluate(C.transform)
        with monkeypatch.context() as patch:
            patch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert not evaluate(C.transform)
        raise RuntimeError("test cleanup")
    assert original == (C.transform, Angle._wrap_at)
    assert not evaluate(changed[0])
    with monkeypatch.context() as patch:

        def foreign(*args, **kwargs):
            return None

        patch.setattr(C, "transform", original[0])
        with r.accelerate_geometry():
            C.transform = foreign
        assert C.transform is foreign and Angle._wrap_at is original[1]


@pytest.mark.parametrize("kind", ["alias", "readonly", "alignment", "length", "stride", "endian"])
def test_native_buffers(kind):
    x = np.ones(N)
    dst = np.zeros((N, 3))
    if kind == "alias":
        x = dst[:, 1]
    elif kind == "readonly":
        dst.flags.writeable = False
    elif kind == "alignment":
        x = np.ndarray((N,), dtype="f8", buffer=bytearray(8 * N + 1), offset=1)
    elif kind == "length":
        x = x[:-1]
    elif kind == "stride":
        x = x[::-1]
    elif kind == "endian":
        x = x.astype(">f8")
    old = state(dst)
    with pytest.raises((ValueError, TypeError, RuntimeError)):
        _native.cartesian_rows(x, np.ones(N), np.ones(N), np.eye(3).ravel().tolist(), dst)
    assert state(dst) == old


@pytest.mark.parametrize("bad", [720.0, -361.0, np.inf, -np.inf, np.finfo(float).max])
def test_longitude_no_writes_on_decline(bad):
    raw = np.full(N, 364.0)
    raw[-1] = bad
    before = state(raw)
    assert _native.wrap_longitudes(raw, 360.0, 360.0) is False
    assert state(raw) == before
