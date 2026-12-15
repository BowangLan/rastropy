"""Reference comparisons for the two inherited CompositeUnit cached properties."""

import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context
from fractions import Fraction

import astropy
import astropy.units as u
import numpy as np
import pytest
from astropy.cosmology import FlatLambdaCDM, FlatwCDM, LambdaCDM, w0waCDM
from astropy.cosmology import units as cu
from hypothesis import given, settings
from hypothesis import strategies as st
from rastropy._native import UnitNamespace

import rastropy as r
from rastropy import _unit_system as implementation


def state(obj):
    """Observe lazy fields without populating any of them."""

    def field(k, v):
        if v is obj:
            return "self"
        if k == "_bases":
            return type(v), tuple(map(id, v))
        if k == "_powers":
            return type(v), tuple((type(p), repr(p)) for p in v)
        if type(v) is u.CompositeUnit:
            return state(v)
        if type(v) is float:
            return v.hex()
        return v

    return type(obj), tuple((k, field(k, v)) for k, v in vars(obj).items())


def convert(unit, name):
    before = state(unit)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            out = getattr(unit, name)
        except Exception as exc:
            result = type(exc), exc.args
        else:
            assert out is getattr(unit, name)
            result = (state(out), str(out), hash(out), state(out.decompose()), pickle.dumps(out))
    return before, result, state(unit), [(w.category, str(w.message)) for w in caught]


def pwn():
    return (
        u.yr ** Fraction(6, 5)
        * u.cm ** Fraction(2, 5)
        * u.erg ** Fraction(3, 10)
        * u.g ** Fraction(1, 5)
        / u.kg**0.5
        / u.s ** Fraction(3, 5)
    )


@pytest.mark.parametrize("name", ["si", "cgs"])
@pytest.mark.parametrize(
    "make",
    [
        lambda: u.km / u.s,
        lambda: u.solMass / u.kpc**3,
        lambda: u.erg / (u.s * u.cm**2 * u.Hz),
        lambda: u.solMass * u.km**2 / u.s**2,
        lambda: u.km**2 * u.kg / (u.Mpc**2 * u.m**3),
        lambda: u.eV / u.cm**3,
        lambda: u.pc**2,
        lambda: u.L_sun / u.Mpc**2,
        pwn,
    ],
)
@pytest.mark.parametrize("redshift", [False, True])
def test_results_and_cache_population(name, make, redshift):
    with u.set_enabled_equivalencies(cu.dimensionless_redshift() if redshift else []):
        expected = convert(make(), name)
        with r.capture_dispatch() as calls, r.reuse_unit_systems() as scope:
            assert convert(make(), name) == expected
            assert convert(make(), name) == expected
            assert scope.snapshot()["entries"] == 1
        assert calls[("units.CompositeUnit." + name, "cache", "unit search reuse")] == 1
        assert scope.snapshot() == dict(
            searches=1, hits=1, fallbacks=0, entries=0, active=False, restored=True
        )


@pytest.mark.parametrize("name", ["si", "cgs"])
@pytest.mark.parametrize("dtype", ["i8", "f4", "f8", "c16", ">f8"])
@pytest.mark.parametrize("shape", [(), (0,), (2, 3)])
def test_quantity_storage_and_identity(dtype, shape, name):
    def observe():
        data = np.arange(np.prod(shape, dtype=int), dtype=dtype).reshape(shape)
        if data.size and data.dtype.kind != "i":
            data.flat[0] = -0.0
            if data.size > 1:
                data.flat[1:3] = [np.nan, np.inf]
        q = u.Quantity(data, u.solMass / u.kpc**3, dtype=None)
        q.info.name = "halo"
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            v = getattr(q, name)
            assert getattr(q.unit, name) is q.unit.__dict__[name]
            assert v is not getattr(q, name)
        return (
            [(w.category, str(w.message)) for w in caught],
            type(v),
            v.shape,
            v.dtype.str,
            v.strides,
            v.value.tobytes(),
            state(v.unit),
            np.shares_memory(v, q),
            v.info.name,
            q.info.name,
            q.value.tobytes(),
            state(q.unit),
        )

    expected = observe()
    with r.reuse_unit_systems() as scope:
        assert observe() == expected
        assert observe() == expected
    assert scope.hits == 1


def test_outputs_independent_of_each_other_and_the_template():
    def make():
        return (u.solMass / u.kpc**3).cgs

    expected = state(make())
    with r.reuse_unit_systems() as scope:
        first = make()
        first.bases.clear()
        first.powers.clear()
        first.decompose().bases.clear()
        second = make()
        assert state(second) == expected
        second.powers.clear()
        second.decompose().powers.clear()
        third = make()
        assert state(third) == expected
        assert third is not second and second is not first
    assert scope.hits == 2


def test_separate_keys_for_approximately_equal_scales_and_equal_dimensions():
    scales = (2.0, np.nextafter(2.0, 3.0).item())

    def make(scale, base=u.km):
        return u.CompositeUnit(scale, [base, u.s], [1, -1])

    assert make(scales[0]) == make(scales[1])
    expected = [convert(make(value), "si") for value in scales]
    with r.reuse_unit_systems() as scope:
        for _ in range(2):
            assert [convert(make(value), "si") for value in scales] == expected
        make(2000.0, u.m).cgs
        make(2.0).cgs
        assert scope.snapshot()["entries"] == 4
    assert scope.hits == 2


@pytest.mark.parametrize(
    "make,name",
    [
        (lambda: u.m / u.s, "si"),
        (lambda: u.s**2, "cgs"),
        (lambda: u.m / u.cm, "si"),
        (lambda: u.A / u.s, "cgs"),
        (lambda: u.uG / u.s, "cgs"),
        (lambda: u.def_unit("custom_reference", u.km) / u.s, "si"),
        (lambda: u.CompositeUnit(1e42, [u.km], [1]), "cgs"),
        (lambda: u.CompositeUnit(1e-41, [u.km], [1]), "si"),
        (lambda: u.km**9, "cgs"),
    ],
)
def test_declines_and_failures_repeat(make, name):
    source = make()

    def fresh():
        return u.CompositeUnit(source.scale, source.bases, source.powers)

    expected = convert(fresh(), name)
    with r.reuse_unit_systems() as scope:
        for _ in range(2):
            assert convert(fresh(), name) == expected
    assert scope.hits == 0


def test_decline_changed_equivalencies_backend_version_and_namespace(monkeypatch):
    def read():
        return (u.km / u.s).cgs

    with r.reuse_unit_systems() as scope:
        expected = read()
        with u.set_enabled_equivalencies(u.spectral()):
            assert read() == expected
        with r.use_backend("astropy"):
            assert read() == expected
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
            assert read() == expected
        with monkeypatch.context() as m:
            m.setattr(astropy, "__version__", "7.3")
            assert read() == expected
        with monkeypatch.context() as m:
            m.setattr(u.cgs, "extra", object(), raising=False)
            assert read() == expected
        with monkeypatch.context() as m:
            m.setattr(u.cgs, "g", u.kg)
            read()
        u.cgs.bases.add(u.A)
        try:
            read()
        finally:
            u.cgs.bases.remove(u.A)
        assert read() == expected
    assert (scope.fallbacks, scope.hits, scope.searches) == (7, 1, 1)


def test_subclass_and_interception_are_preserved(monkeypatch):
    class Modified(u.CompositeUnit):
        def to_system(self, system):
            return [u.yr]

    with r.reuse_unit_systems() as scope:
        source = u.km / u.s
        source.cgs
        assert Modified(1.0, source.bases, source.powers).cgs is u.yr
        with monkeypatch.context() as m:
            m.setattr(u.CompositeUnit, "to_system", lambda self, system: [u.pc])
            assert (u.km / u.s).cgs is u.pc
        assert (u.km / u.s).cgs == source.cgs
    assert (scope.fallbacks, scope.hits) == (2, 1)


def test_scope_conflicts_threads_and_restoration():
    def read():
        return (u.km / u.s).si

    scope = r.reuse_unit_systems()
    original = u.UnitBase.si, u.UnitBase.cgs
    with pytest.raises(ValueError, match="exit"), scope, ThreadPoolExecutor(1) as pool:
        first = read()
        ctx = copy_context()
        assert Context().run(read) == first
        assert pool.submit(ctx.run, read).result() == first
        with pytest.raises(RuntimeError, match="main thread"):
            pool.submit(r.reuse_unit_systems().__enter__).result()
        with pytest.raises(RuntimeError, match="already"):
            with r.reuse_unit_systems():
                pass
        assert read() == first
        raise ValueError("exit")
    assert (scope.fallbacks, scope.hits, scope.restored) == (2, 1, True)
    assert not scope.cache
    assert (u.CompositeUnit.si, u.CompositeUnit.cgs) == original
    assert ctx.run(read) == first
    with pytest.raises(RuntimeError, match="already"):
        scope.__enter__()


def test_external_replacement_never_overwritten(monkeypatch):
    other = object()
    try:
        with pytest.raises(RuntimeError, match="replaced"), r.reuse_unit_systems() as scope:
            u.CompositeUnit.si = other
        assert u.CompositeUnit.si is other and not scope.restored
        assert "cgs" not in vars(u.CompositeUnit)
        with pytest.raises(RuntimeError, match="already"):
            with r.reuse_unit_systems():
                pass
    finally:
        del u.CompositeUnit.si


def test_namespace_order_identity_and_no_python_comparisons():
    class Trap:
        def __eq__(self, other):
            raise AssertionError("compared by value")

        def __hash__(self):
            raise AssertionError("hashed")

    a, b = Trap(), Trap()
    d = {"a": a, "b": b}
    snapshot = UnitNamespace(d)
    assert snapshot.matches(d.copy())
    assert not snapshot.matches(dict(reversed(list(d.items()))))
    assert not snapshot.matches({"a": a, "b": Trap()})
    assert not snapshot.matches({"a": a})
    assert not snapshot.matches({"a": a, "b": b, "c": b})
    with pytest.raises(TypeError):
        snapshot.matches([])


def test_bounded_capacity(monkeypatch):
    monkeypatch.setattr(implementation, "_LIMIT", 2)
    with r.reuse_unit_systems() as scope:
        for _ in range(2):
            for n in [2.0, 3.0, 4.0]:
                u.CompositeUnit(n, [u.km], [1]).si
        assert scope.snapshot()["entries"] == 2
    assert (scope.hits, scope.searches) == (2, 4)


@pytest.mark.parametrize("model", [LambdaCDM, FlatLambdaCDM, FlatwCDM, w0waCDM])
def test_density_on_unmodified_flrw_models(model):
    def evaluate(h):
        options = {} if model in (FlatLambdaCDM, FlatwCDM) else {"Ode0": 0.65}
        obj = model(h, 0.3, **options)
        before = tuple(vars(obj))
        rho = obj.critical_density0
        assert obj.critical_density0 is rho
        grid = obj.critical_density([0.0, 0.5, 1.0])
        return before, tuple(vars(obj)), state(rho.unit), rho.value.tobytes(), grid.value.tobytes()

    expected = [evaluate(h) for h in [60, 65, 75]]
    with r.reuse_unit_systems() as scope:
        assert [evaluate(h) for h in [60, 65, 75]] == expected
    assert scope.hits >= 2


@given(
    st.sampled_from(["si", "cgs"]),
    st.sampled_from([u.km, u.kpc, u.eV, u.erg, u.yr, u.solMass]),
    st.sampled_from([u.s, u.cm, u.Hz, u.kg]),
    st.integers(-3, 3),
    st.integers(1, 3),
    st.floats(min_value=1e-8, max_value=1e8, allow_infinity=False, allow_nan=False),
)
@settings(max_examples=72, deadline=None, derandomize=True)
def test_generated_units(name, a, b, i, j, scale):
    def observe():
        return convert(u.CompositeUnit(scale, [a, b], [i, -j]), name)

    expected = observe()
    with r.reuse_unit_systems():
        assert observe() == expected
        assert observe() == expected
