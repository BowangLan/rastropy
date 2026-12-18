"""Exact differential observations for Cartesian sums, offsets and moving origins."""

import inspect
import operator
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import CartesianDifferential, CartesianRepresentation, Distance
from astropy.units.quantity_helper.converters import UFUNC_HELPERS

import rastropy as rt
from rastropy import _geometry as geometry
from rastropy import _native

C = CartesianRepresentation
N = 4096


def positions(shape, unit, packed=True, seed=4831):
    values = np.random.default_rng(seed).normal(size=(*shape, 3))
    if shape:
        values.reshape(-1, 3)[:4] = [
            [-0.0, 0.0, -0.0],
            [0, -0.0, 0],
            [2.0**400, -(2.0**400), 3e-310],
            [np.nan, -np.nan, np.nextafter(0.0, 1.0)],
        ]
    p = u.Quantity(values, unit=unit, copy=False)
    if packed:
        return C(p, xyz_axis=-1, copy=False)
    return C(*np.moveaxis(p, -1, 0))


def array_state(q):
    return (
        type(q),
        type(q.base),
        q.dtype.str,
        q.strides,
        q.shape,
        q.flags.num,
        tuple(vars(q)),
        id(q.unit),
        np.asarray(q).tobytes(),
    )


def state(c):
    return (
        type(c),
        tuple(vars(c)),
        tuple(c.differentials),
        getattr(c, "_xyz_axis", None),
        None if c._xyz is None else array_state(c._xyz),
        [array_state(getattr(c, k)) for k in "xyz"],
    )


def observed(a, b, op, enabled, workers, reverse):
    initial = state(a), state(b)
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() as calls,
        rt.accelerate_geometry(workers=workers) if enabled else nullcontext(),
    ):
        warnings.simplefilter("always")
        try:
            result = b._combine_operation(op, a, reverse=True) if reverse else op(a, b)
        except (ValueError, TypeError, FloatingPointError) as error:
            output = type(error), str(error)
        else:
            parts = [result.x, result.y, result.z]
            for q in parts:
                for other in [a.x, a.y, a.z, b.x, b.y, b.z, *parts]:
                    if q is not other:
                        assert not np.shares_memory(q, other)
            before = state(result)
            result.x.flat[0] = 47 * result.x.unit
            output = before, state(result), array_state(result.xyz)
    assert initial == (state(a), state(b))
    return (output, [(w.category, str(w.message)) for w in seen]), calls


def compare(a, b, op, native=True, *, workers=1, reverse=False):
    reference, _ = observed(a, b, op, False, workers, reverse)
    trial, calls = observed(a, b, op, True, workers, reverse)
    assert trial == reference
    assert calls["coordinates.CartesianRepresentation." + op.__name__, "rust", "xyz"] == int(native)


@pytest.mark.parametrize("shape", [(4096,), (61, 71), (3, 5, 291)])
@pytest.mark.parametrize("op", [operator.add, operator.sub])
@pytest.mark.parametrize("mode", ["left", "right", "pair"])
@pytest.mark.parametrize("packed", [True, False])
@pytest.mark.parametrize(
    "units",
    [(u.m, u.au), (u.kpc, u.pc), (u.one, u.one), (u.cm, u.Mpc), (u.mm, u.Mpc), (u.Mpc, u.mm)],
)
def test_translations(shape, op, mode, packed, units):
    a = positions(() if mode == "left" else shape, units[0], packed)
    b = positions(() if mode == "right" else shape, units[1], not packed, 418)
    for v in (a, b):
        v.x.flags.writeable = False
    compare(a, b, op, reverse=mode == "left")


@pytest.mark.parametrize("bad", [None, np.inf, -np.inf, 2.0**401, "signal", "different"])
@pytest.mark.parametrize("op", [operator.add, operator.sub])
def test_parallel_late_decline_and_nan_payloads(bad, op):
    a = positions((131077,), u.m)
    b = positions((131077,), u.km, False)
    a.z.value.view("u8")[-1] = 0xFFF8000000000034
    if bad == "signal":
        b.z.value.view("u8")[-1] = 0x7FF0000000000001
    elif bad == "different":
        b.z.value.view("u8")[-1] = 0xFFF8000000000035
    elif bad is not None:
        b.z.value[-1] = bad
    compare(a, b, op, bad is None, workers=2)


@pytest.mark.parametrize("op", [operator.add, operator.sub])
@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("observer_unit", [u.m, u.au, u.km])
def test_observer_shift_with_distance(op, reverse, observer_unit):
    a = positions((64, 128), u.m)
    b = C(0 * u.m, 0 * u.cm, Distance(1.2, observer_unit))
    if reverse:
        compare(b, a, op)
    else:
        compare(a, b, op)
    # Some axes of the result can be negative Distances. Astropy preserves
    # the subclass through the ufunc and allows the result as a new operand.
    c = a - b
    compare(c, b, op)
    compare(c, c, op)


def test_aliases_and_replaced_packed_components():
    a = positions((N,), u.m)
    compare(a, a, operator.sub)
    a._x = a.z.copy()
    assert not np.shares_memory(a.x, a._xyz)
    b = positions((), u.au)
    compare(a, b, operator.add)
    compare(a, b, operator.sub)
    a.y.value[-1] = -13
    b.y[...] = -0.0 * u.au
    compare(a, b, operator.sub)


@pytest.mark.parametrize(
    "issue",
    [
        "small",
        "negative",
        "float32",
        "mixed",
        "dimensions",
        "misaligned",
        "shape",
        "error",
        "differentials",
        "distance",
        "subclass",
        "state",
        "registry",
        "hook",
        "errstate",
        "disabled",
    ],
)
def test_fallbacks(issue, monkeypatch):
    a = positions((N,), u.m)
    b = positions((), u.au)
    ctx = nullcontext()
    if issue == "small":
        a = positions((N - 1,), u.m)
    elif issue == "negative":
        a = a[::-1]
    elif issue == "float32":
        a = C(np.ones((3, N), dtype="f4") * u.m)
    elif issue == "mixed":
        a = C(a.x, a.y.to(u.R_sun), a.z)
    elif issue == "dimensions":
        a = positions((4, 8, 16, 8), u.m)
    elif issue == "misaligned":
        x = np.ndarray((N,), dtype="f8", buffer=bytearray(8 * N + 1), offset=1)
        a = C(u.Quantity(x, u.m, copy=False), a.y, a.z, copy=False)
    elif issue == "shape":
        b = positions((N + 1,), u.m)
    elif issue == "error":
        b = positions((), u.s)
    elif issue == "differentials":
        a = a.with_differentials(CartesianDifferential(np.ones((3, N)) * u.m / u.s))
    elif issue == "distance":
        a = C(Distance(np.ones(N), u.R_sun), a.y, a.z)
    elif issue == "subclass":
        # A Base prefix opts out of Astropy's global representation registry.
        class BasePosition(C):
            pass

        a = BasePosition(a.x, a.y, a.z)
    elif issue == "state":
        a._x.info.name = "east"
    elif issue == "registry":
        old = UFUNC_HELPERS[np.add]
        monkeypatch.setitem(UFUNC_HELPERS, np.add, lambda *args: old(*args))
    elif issue == "hook":

        def other(self):
            raise RuntimeError("cannot convert")

        monkeypatch.setattr(C, "to_cartesian", other)
    elif issue == "errstate":
        ctx = np.errstate(invalid="raise")
    elif issue == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
    with ctx:
        compare(a, b, operator.add, False)


def test_context_restores_after_exception_and_ignores_saved_alias():
    a = positions((N,), u.m)
    b = positions((), u.m)
    original = C._combine_operation
    with pytest.raises(RuntimeError, match="stop"), rt.accelerate_geometry():
        assert inspect.signature(C._combine_operation) == inspect.signature(original)
        saved = C._combine_operation
        with rt.capture_dispatch() as calls:
            Context().run(operator.add, a, b)
            with ThreadPoolExecutor(1) as pool:
                pool.submit(copy_context().run, operator.add, a, b).result()
            with rt.use_backend("astropy"):
                operator.add(a, b)
            assert not calls
        with rt.accelerate_geometry(), rt.capture_dispatch() as calls:
            operator.sub(a, b)
            assert calls["coordinates.CartesianRepresentation.sub", "rust", "xyz"] == 1
        raise RuntimeError("stop")
    assert C._combine_operation is original
    with rt.capture_dispatch() as calls:
        saved(a, operator.add, b)
        assert not calls


def test_preserve_foreign_patch(monkeypatch):
    original = C._combine_operation
    monkeypatch.setattr(C, "_combine_operation", original)

    def other(*args):
        raise RuntimeError("foreign")

    with rt.accelerate_geometry():
        C._combine_operation = other
    with rt.accelerate_geometry():
        assert C._combine_operation is other


@pytest.mark.parametrize(
    "issue",
    [
        "overlap",
        "views",
        "shape",
        "output",
        "readonly",
        "short",
        "dtype",
        "step",
        "scale",
        "workers",
    ],
)
def test_invalid_buffers(issue):
    a = [np.zeros(N) for _ in "xyz"]
    b = [np.ones(1) for _ in "xyz"]
    out = [np.full(N, 7.0) for _ in "xyz"]
    scale, workers = 1.0, 1
    if issue == "overlap":
        out[1] = a[0]
    elif issue == "views":
        out[1] = out[0].view()
    elif issue == "shape":
        b[2] = np.zeros(N - 1)
    elif issue == "output":
        out[0] = np.zeros(N * 2)[::2]
    elif issue == "readonly":
        out[2].flags.writeable = False
    elif issue == "short":
        a[1] = np.empty(0)
    elif issue == "dtype":
        a[0] = a[0].astype("f4")
    elif issue == "step":
        a[0] = a[0][::-1]
    elif issue == "scale":
        scale = np.nan
    elif issue == "workers":
        workers = 9
    before = [v.tobytes() for v in out]
    with pytest.raises((TypeError, ValueError, RuntimeError)):
        _native.cartesian_translate(a, b, out, [1.0, 1.0, scale], False, workers)
    assert before == [v.tobytes() for v in out]


def test_lost_native_binding(monkeypatch):
    a, b = positions((N,), u.m), positions((), u.m)
    monkeypatch.setattr(geometry._native, "cartesian_translate", None)
    compare(a, b, operator.sub, False)
