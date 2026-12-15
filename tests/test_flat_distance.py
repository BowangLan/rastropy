"""Differentials for flat cosmologies, including scipy.integrate.quad decisions."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import astropy.units as u
import numpy as np
import pytest
from astropy.cosmology import FlatLambdaCDM as Original
from scipy.integrate import quad

import rastropy as rt
from rastropy import _flat_distance as d
from rastropy import _native
from rastropy.cosmology import FlatLambdaCDM as Local

FAST = d._SUPPORTED and _native.short_stack_fp_supported()


def state(a):
    if type(a) is not np.ndarray:
        return type(a), repr(a)
    return (type(a), a.dtype.str, a.strides, a.flags.num, type(a.base), a.shape, a.tobytes())


def observe(method, *args, **kwargs):
    with warnings.catch_warnings(record=True) as log:
        warnings.simplefilter("always")
        try:
            result = state(method(*args, **kwargs))
        except Exception as exc:
            result = (type(exc), str(exc))
    return result, [(w.category, str(w.message)) for w in log]


@pytest.mark.parametrize("om", [0, 1e-12, 0.03, 0.3, 0.777, 1])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("n", [31, 32, 33, 255])
def test_scalar_order_and_output_ownership(om, dtype, n):
    model = Original(70, om)
    local = Local(70, om)
    z = np.linspace(0, 2, n, dtype=dtype)
    z.flags.writeable = False
    before = state(z)
    expected = observe(model.absorption_distance, z)
    original = Original.absorption_distance
    keys = list(vars(model))
    with rt.accelerate_absorption_distance() as scope:
        assert inspect.signature(model.absorption_distance) == inspect.signature(
            original.__get__(model)
        )
        assert observe(model.absorption_distance, z) == expected
    assert scope.restored and Original.absorption_distance is original
    assert scope.hits == int(FAST and n >= 32) and scope.hits + scope.fallbacks == 1
    assert list(vars(model)) == keys
    with rt.capture_dispatch() as log:
        assert observe(local.absorption_distance, z) == expected
    assert log[d._ABSORPTION, "rust", ""] == scope.hits
    assert state(z) == before


@pytest.mark.parametrize("om", [0.1, 0.3, 0.95])
def test_high_redshift_bisections_and_repeated_values(om):
    model = Original(70, om)
    values = np.random.default_rng(42).uniform(0.05, 6, size=237)
    z = np.resize(np.r_[values, 1.0014, 1.4659, 0.0], 4099)
    expected = model.absorption_distance(z)
    with rt.accelerate_absorption_distance() as scope:
        actual = model.absorption_distance(z)
    assert state(actual) == state(expected)
    assert not np.shares_memory(actual, z)
    if FAST and om == 0.3:
        assert scope.hits == 1
        assert {
            quad(model._abs_distance_integrand_scalar, 0, v, full_output=True)[2]["neval"]
            for v in values
        } == {21, 63}
    actual.fill(-11)
    with rt.accelerate_absorption_distance():
        assert state(model.absorption_distance(z)) == state(expected)


@pytest.mark.parametrize(
    "z",
    [
        0.1,
        np.array(1.0),
        [],
        np.array([]),
        np.ones(50)[::2],
        np.ones((5, 8)),
        np.ones(38, dtype=">f8"),
        np.ones(32, dtype=np.float16),
        np.ones(32) * u.km,
        np.ones(32) * u.one,
        np.ma.array(np.ones(44), mask=False),
        np.full(32, -0.0),
        np.full(32, -0.1),
        np.full(32, 7.0),
        np.full(32, np.nan),
        np.full(32, np.inf),
        np.zeros(32, dtype="i4"),
        np.full(32, 1.0e-14),
        np.full(32, 0.25, dtype=np.dtype("f8", metadata={"x": 1})),
    ],
)
def test_delegation_and_failures(z):
    model = Original(70, 0.3)
    expected = observe(model.absorption_distance, z)
    with rt.accelerate_absorption_distance() as scope:
        assert observe(model.absorption_distance, z) == expected
    assert scope.fallbacks == 1 and not scope.hits
    assert observe(Local(70, 0.3).absorption_distance, z) == expected


@pytest.mark.parametrize("args,kwargs", [((), {}), ((0.5, 1.0), {}), ((), {"z": 1.0})])
def test_invalid_arguments(args, kwargs):
    m = Original(70, 0.3)
    expected = observe(m.absorption_distance, *args, **kwargs)
    with rt.accelerate_absorption_distance():
        assert observe(m.absorption_distance, *args, **kwargs) == expected
    assert observe(Local(70, 0.3).absorption_distance, *args, **kwargs) == expected


def test_restoration_context_and_competing_edit(monkeypatch):
    m = Original(70, 0.3)
    z = np.linspace(0.1, 2, 36)
    expected = state(m.absorption_distance(z))
    scope = rt.accelerate_absorption_distance()
    with pytest.raises(ZeroDivisionError), scope:
        retained = m.absorption_distance
        assert expected == state(Context().run(retained, z))
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert expected == state(pool.submit(copy_context().run, retained, z).result())
        assert not scope.hits and not scope.fallbacks
        with pytest.raises(RuntimeError), rt.accelerate_absorption_distance():
            pass
        with rt.use_backend("astropy"):
            assert expected == state(retained(z))
        assert scope.fallbacks == 1
        raise ZeroDivisionError
    assert scope.restored
    assert state(retained(z)) == expected and scope.fallbacks == 1
    original = Original.absorption_distance
    with (
        pytest.raises(RuntimeError, match="replaced"),
        rt.accelerate_absorption_distance() as other,
    ):
        Original.absorption_distance = original
    assert not other.restored and Original.absorption_distance is original
    del Original.absorption_distance
    with rt.accelerate_absorption_distance() as scope:
        monkeypatch.setattr(d.base, "quad", lambda *a, **kw: (0.25, 0))
        assert np.all(m.absorption_distance(z) == 0.25)
    assert not scope.hits


def test_radiation_custom_models_and_error_policy():
    class Sub(Original):
        pass

    z = np.linspace(0, 1, 64)
    models = [Original(70, 0.3, Tcmb0=2.725), Sub(70, 0.3), Original(70, 1.2)]
    for model in models:
        ref = state(model.absorption_distance(z))
        with rt.accelerate_absorption_distance() as scope:
            assert state(model.absorption_distance(z)) == ref
        assert scope.fallbacks == 1
    with np.errstate(over="raise"), rt.accelerate_absorption_distance() as scope:
        Original(70, 0.3).absorption_distance(z)
    assert scope.fallbacks == 1


def test_native_bad_grid_and_malformed_model():
    f = _native.flat_distance_grid
    z = np.linspace(0, 3, 101)
    for om, ode in [(0.3, 0.6), (np.nan, 0.7), (-1.0, 2.0), (0.0, np.inf)]:
        assert f(z, om, ode) is None
    for invalid in [np.array([]), np.array([0.0, 0.0]), np.array([1.0, 2.0]), z[::-1].copy()]:
        assert f(invalid, 0.3, 0.7, 4300.0) is None
    assert f(z, 0.3, 0.7, np.nan) is None
    with pytest.raises(TypeError):
        f(z.astype("f4"), 0.3, 0.7)


def test_adjacent_redshifts_with_different_subdivision_counts():
    """Find two neighbouring floats on opposite sides of the first split."""
    model = Original(70, 0.3)
    method = model._abs_distance_integrand_scalar

    def evaluations(x):
        return quad(method, 0, x, full_output=True)[2]["neval"]

    lo, hi = 5.51, 5.52
    if (evaluations(lo), evaluations(hi)) != (21, 63):
        assert not FAST, "unexpected reference branch in admitted runtime"
        return
    while np.nextafter(lo, hi) != hi:
        mid = (lo + hi) * 0.5
        if evaluations(mid) == 21:
            lo = mid
        else:
            hi = mid
    assert evaluations(lo) == 21 and evaluations(hi) == 63
    # A late uncertain value discards every partial result. The surrounding
    # two safe redshifts take different paths through the Rust integrator.
    safe = np.tile([lo - 0.001, hi + 0.001], 2048)
    for last, native in [(safe[-1], FAST), (lo, False), (hi, False)]:
        z = safe.copy()
        z[-1] = last
        expected = state(model.absorption_distance(z))
        with rt.accelerate_absorption_distance() as scope:
            assert state(model.absorption_distance(z)) == expected
        assert (scope.hits, scope.fallbacks) == (int(native), int(not native))
        assert state(Local(70, 0.3).absorption_distance(z)) == expected
        assert z[-1] == last and np.array_equal(z[:-1], safe[:-1])


def test_class_signature_and_disabled_vector_entry(monkeypatch):
    model = Original(70, 0.3)
    local = Local(70, 0.3)
    assert inspect.signature(model.absorption_distance) == inspect.signature(
        local.absorption_distance
    )
    z = np.linspace(0.0, 2.0, 32)
    expected = state(model.absorption_distance(z))
    monkeypatch.setattr(d, "_SUPPORTED", False)
    with rt.accelerate_absorption_distance() as scope:
        assert state(model.absorption_distance(z)) == expected
    assert scope.fallbacks == 1 and scope.hits == 0
    assert state(local.absorption_distance(z)) == expected
