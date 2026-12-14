"""Public equivalency parity, including real converter selection and restoration."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context
from pathlib import Path

import numpy as np
import pytest
from astropy import units as u
from astropy.coordinates import SpectralCoord
from astropy.utils.masked import Masked
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy
from rastropy import _native, _spectral

N = 4096
FLAM = u.erg / u.s / u.cm**2 / u.AA
OLD = u.UnitBase.to
SC = u.spectral()
UNITS = (u.nm, u.GHz, u.eV, u.cm**-1, u.rad / u.cm)
PAIRS = [(x, y) for x in UNITS for y in UNITS if x is not y]


def state(a):
    levels = []
    while isinstance(a, np.ndarray):
        levels.append(
            (
                type(a),
                a.shape,
                a.strides,
                a.flags.num,
                a.dtype.str,
                np.asarray(a).tobytes()
                if not a.dtype.hasobject
                else tuple((type(x), x) for x in np.asarray(a).flat),
                getattr(a, "unit", None),
                tuple(vars(a)) if hasattr(a, "__dict__") else (),
                np.asarray(a.mask).tobytes() if hasattr(a, "mask") else None,
            )
        )
        a = a.base
    return levels


def observe(call, active, policy):
    with (
        warnings.catch_warnings(record=True) as seen,
        np.errstate(all=policy),
        rastropy.capture_dispatch() as calls,
    ):
        warnings.simplefilter("always")
        with rastropy.accelerate_spectral() if active else nullcontext():
            try:
                result = call()
            except Exception as error:
                value = (type(error), str(error))
            else:
                value = state(result)
                assert value
    assert u.UnitBase.to is OLD
    return (
        value,
        [(w.category, str(w.message), Path(w.filename).name, w.lineno) for w in seen],
    ), calls


def compare(call, *inputs, policy="warn"):
    initial = [state(v) for v in inputs]
    reference, base = observe(call, False, policy)
    assert not base and [state(v) for v in inputs] == initial
    actual, calls = observe(call, True, policy)
    assert [state(v) for v in inputs] == initial
    assert actual == reference
    return calls


def sample(dtype="f8", shape=(64, 64)):
    v = np.linspace(-973.31, 1821.3, np.prod(shape), dtype=dtype).reshape(shape)
    v.flags.writeable = False
    return v


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("src,dst", PAIRS)
@pytest.mark.parametrize("method", ["unit", "to", "nocopy", "value"])
def test_spectral_directions_and_scales(src, dst, dtype, method):
    large = dtype == "f8" and (src is u.nm or dst is u.nm)
    data = sample(dtype, (1024, 1024) if large else (64, 64))
    q = u.Quantity(data, src, copy=False, dtype=None)
    methods = {
        "unit": lambda: src.to(dst, data, SC),
        "to": lambda: q.to(dst, SC),
        "nocopy": lambda: q.to(dst, SC, copy=False),
        "value": lambda: q.to_value(dst, SC),
    }
    calls = compare(methods[method], q)
    # Python-only constants keep a float32 result. The two-step
    # frequency/energy to angular wave number formulas promote only
    # at the second operator, so they remain in NumPy too.
    pure = (src is u.nm and dst in UNITS[3:]) or (src in UNITS[3:] and dst is u.nm)
    pure |= (src in UNITS[3:] and dst in UNITS[3:]) or (dst is UNITS[-1] and src in UNITS[1:3])
    assert bool(calls) == (dtype == "f8" or not pure)


@pytest.mark.parametrize("index", range(33))
@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_density_energy_photon_luminosity_surface_brightness(index, reverse, dtype):
    axis = np.linspace(3300.0, 8200.0, 64) * (u.Hz if index in (1, 10, 18, 26) else u.AA)
    e = u.spectral_density(axis)
    left, right, fwd, rev = e[index]
    src, dst, fn = (right, left, rev) if reverse else (left, right, fwd)
    q = u.Quantity(sample(dtype), src, copy=False, dtype=None)
    calls = compare(lambda: q.to(dst, e), q, axis)
    if fn.__name__ in ("phot_f_nu_from_f_la", "phot_f_nu_to_f_la"):
        assert not calls
    else:
        assert calls == {("units.spectral_density", "rust", fn.__name__): 1}


@pytest.mark.parametrize(
    "shape,tail",
    [
        ((N,), (N,)),
        ((64, 64), (64,)),
        ((8, 8, 64), (8, 64)),
        ((2, 2, 2, 2, 16, 16), (16,)),
        ((N, 1), (1,)),
    ],
)
@pytest.mark.parametrize("cls", [u.Quantity, SpectralCoord])
@pytest.mark.parametrize("reverse", [False, True])
def test_public_grid_and_live_mutation(shape, tail, cls, reverse):
    grid = cls(np.linspace(3000.0, 10000.0, np.prod(tail)).reshape(tail), u.AA)
    e = u.spectral_density(grid)
    a, b = u.Unit(1e-17 * FLAM), u.mJy
    if reverse:
        a, b = b, a
    q = u.Quantity(sample("f4", shape), a, copy=False, dtype=None)

    def f():
        return q.to_value(b, e)

    assert compare(f, q, grid)
    before = f()
    grid.flat[0] = 3301 * u.AA
    assert compare(f, q, grid)
    assert not np.array_equal(f(), before)


@pytest.mark.parametrize(
    "n,accepted", [(0, False), (1, False), (4095, False), (4096, True), (4097, True)]
)
def test_threshold(n, accepted):
    q = np.full(n, 5000.0) * u.m
    assert bool(compare(lambda: q.to("Hz", SC), q)) == accepted


@pytest.mark.parametrize("v", [0.0, -0.0, np.nan, np.inf, -np.inf, np.finfo(float).tiny, 2.0**300])
@pytest.mark.parametrize("policy", ["warn", "ignore", "raise"])
def test_spectral_late_decline_and_error_sequence(v, policy):
    q = np.ones(N) * u.m
    q[-1] = v * u.m
    assert not compare(lambda: q.to(u.Hz, SC), q, policy=policy)


@pytest.mark.parametrize("bad", [0.0, -0.0, np.inf, np.nan, 1e-200, 1e200])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("policy", ["warn", "raise"])
def test_density_bad_axis(bad, reverse, policy):
    axis = np.ones(64) * u.AA
    axis[-1] = bad * u.AA
    eq = u.spectral_density(axis)
    start, finish = (u.Jy, FLAM) if reverse else (FLAM, u.Jy)
    q = sample() * start
    assert not compare(lambda: q.to_value(finish, eq), q, axis, policy=policy)


@pytest.mark.parametrize(
    "kind",
    [
        "reversed",
        "sliced",
        "column",
        "rank",
        "masked",
        "float16",
        "complex",
        "object",
        "endian",
        "metadata",
        "unaligned",
    ],
)
def test_other_storage(kind):
    a = np.ones(N)
    if kind == "reversed":
        a = a[::-1]
    elif kind == "sliced":
        a = np.ones(N * 2)[::2]
    elif kind == "column":
        a = a.reshape(64, 64).T
    elif kind == "rank":
        a = a.reshape(1, 1, 1, 1, 1, 1, N)
    elif kind == "masked":
        a = Masked(a, mask=np.arange(N) % 7 == 0)
    elif kind == "float16":
        a = a.astype("f2")
    elif kind == "complex":
        a = a.astype("c16")
    elif kind == "object":
        a = a.astype(object)
    elif kind == "endian":
        a = a.astype(">f8")
    elif kind == "metadata":
        a = a.view(np.dtype(float, metadata={"group": 1}))
    elif kind == "unaligned":
        a = np.ndarray((N,), dtype=float, buffer=bytearray(8 * N + 1), offset=1)
        a.fill(2.0)
    assert not compare(lambda: u.m.to(u.Hz, a, SC), a)


def test_enabled_priority_callback_and_generator():
    q = np.arange(1.0, N + 1) * u.m
    seen = []

    def callback(a):
        seen.append(a.copy())
        return a * 3

    custom = [(u.m, u.Hz, callback)]
    assert not compare(lambda: q.to(u.Hz, custom + SC), q)
    assert len(seen) == 2
    seen.clear()
    assert compare(lambda: q.to(u.Hz, SC + custom), q)
    assert not seen
    with u.set_enabled_equivalencies(SC):
        assert compare(lambda: q.to(u.Hz), q)
        assert not compare(lambda: q.to(u.Hz, None), q)

    def generate():
        seen.append("start")
        yield from SC
        seen.append("end")

    assert compare(lambda: q.to(u.Hz, generate()), q)
    assert seen == ["start", "end"] * 2


@pytest.mark.parametrize(
    "eq", [None, [], [(u.m, u.Hz, 42)], [(u.s, u.kg)], [(u.m,)], [(u.m, u.Hz, lambda _: 1 / 0)]]
)
def test_incompatible_and_failure(eq):
    q = np.ones(N) * u.nm
    assert not compare(lambda: q.to(u.Hz, eq), q)


def test_unchanged_classes_copy_and_binding():
    q = np.ones(N) * u.m
    old = u.m.to
    signature = inspect.signature(old)
    with rastropy.accelerate_spectral(), rastropy.capture_dispatch() as calls:
        assert inspect.signature(u.m.to) == signature
        assert np.shares_memory(q.to(u.m, copy=False), q)
        assert not np.shares_memory(q.to(u.m), q)
        assert np.shares_memory(q.to_value(u.m), q)
        assert np.array_equal(old(u.Hz, q.value, SC), u.m.get_converter(u.Hz, SC)(q.value))
        assert not calls
        with rastropy.accelerate_spectral():
            q.to(u.Hz, SC)
        assert sum(calls.values()) == 1
        result = q.to(u.Hz, SC)
        assert type(result) is u.Quantity and result.unit is u.Hz
        assert not np.shares_memory(result, q)
        assert sum(calls.values()) == 2
    assert u.UnitBase.to is OLD


def test_inactive_context_and_teardown(monkeypatch):
    q = np.ones(N) * u.m

    def run():
        with rastropy.capture_dispatch() as calls:
            q.to(u.Hz, SC)
        return calls

    with pytest.raises(RuntimeError), rastropy.accelerate_spectral():
        assert run()
        assert not Context().run(run)
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert not pool.submit(copy_context().run, run).result()
        with rastropy.use_backend("astropy"):
            assert not run()
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
        assert not run()
        raise RuntimeError
    assert u.UnitBase.to is OLD


def test_external_replacement(monkeypatch):
    def replacement(*args, **kwargs):
        return "replaced"

    monkeypatch.setattr(u.UnitBase, "to", OLD)
    with rastropy.accelerate_spectral():
        u.UnitBase.to = replacement
    assert u.UnitBase.to is replacement


def test_float32_subnormal_and_overflow():
    q = u.Quantity(np.full(N, 1e-30, dtype="f4"), u.Unit(1e-17 * FLAM), dtype=None)
    eq = u.spectral_density(np.ones(N) * u.AA)
    assert not compare(lambda: q.to(u.Jy, eq), q, policy="raise")
    q = u.Quantity(np.full(N, 1e35, dtype="f4"), u.km, dtype=None)
    assert not compare(lambda: q.to(u.Hz, SC), q, policy="raise")


def test_signed_zero_products():
    q = np.resize([-0.0, 0.0, 1.0, -1.0], N) * u.eV
    assert compare(lambda: q.to_value(u.Hz, SC), q)


def test_native_errors():
    x = sample()
    p = (1.0, 1.0, 1.0, 1.0)
    with pytest.raises(ValueError, match="operation"):
        _native.spectral_convert(x, x, "wrong", p)
    for axis in [np.ones(0), np.ones(7), np.ones((1, 64))]:
        with pytest.raises(ValueError, match="dimensions"):
            _native.spectral_convert(x, axis, "f_la_to_f_nu", p)
    with pytest.raises(ValueError, match="aligned"):
        _native.spectral_convert(x[:, ::-1], x, "f_la_to_f_nu", p)
    with pytest.raises(ValueError):
        _native.spectral_convert(x.astype(int), x, "f_la_to_f_nu", p)
    assert _native.spectral_convert(x, x, "f_la_to_f_nu", (0.0, 1.0, 1.0, 1.0)) is None


@given(
    st.lists(
        st.floats(min_value=1.0e-10, max_value=1.0e10, allow_nan=False), min_size=1, max_size=20
    )
)
@settings(max_examples=35, deadline=None)
def test_randomized_conversions(values):
    q = np.resize(values, N) * u.m
    assert compare(lambda: q.to(u.keV, SC), q)


def test_version_guard(monkeypatch):
    monkeypatch.setattr(_spectral.astropy, "__version__", "other")
    assert not compare(lambda: u.m.to(u.Hz, np.ones(N), SC))


@pytest.mark.parametrize("n", [(1 << 20) - 1, 1 << 20])
def test_reciprocal_threshold(n):
    x = np.linspace(3e3, 1e4, n) * u.AA
    assert bool(compare(lambda: x.to_value(u.Hz, SC), x)) == (n >= 1 << 20)


def test_fallback_custom_callback_order_and_scales():
    q = np.ones(N) * u.m
    hits = []

    def custom(x):
        hits.append(1)
        raise LookupError("diagnostic")

    assert not compare(lambda: q.to(u.Hz, [(u.m, u.Hz, custom)]), q)
    assert hits == [1, 1]


def test_restoration_after_substitution(monkeypatch):
    with rastropy.accelerate_spectral(), rastropy.capture_dispatch() as calls:
        monkeypatch.setattr(_native, "spectral_convert", lambda *args: None)
        result = u.m.to(u.Hz, np.ones(N), SC)
    assert not calls and np.all(result == 299792458.0)


@pytest.mark.parametrize("shape", [(16, 64), (1, 64), (65,), (64, 1), ()])
def test_unsupported_grid_shapes(shape):
    q = sample() * FLAM
    wave = np.full(shape, 3000.0) * u.AA
    assert not compare(lambda: q.to(u.Jy, u.spectral_density(wave)), q, wave)
