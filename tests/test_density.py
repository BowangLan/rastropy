"""Differential checks of cosmology model construction, including non-default registries."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import astropy
import astropy.units as u
import numpy as np
import pytest
from astropy.cosmology import FlatLambdaCDM as Original
from astropy.cosmology import units as cu

import rastropy as r
from rastropy.cosmology import FlatLambdaCDM as Local


@pytest.fixture(autouse=True)
def default_equivalency(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    with r.use_backend("auto"), u.set_enabled_equivalencies(cu.dimensionless_redshift()):
        yield


def state(model):
    def scalar(v):
        a = np.asarray(v)
        return a.dtype.str, a.shape, a.tobytes()

    def quantity(v):
        return (
            type(v),
            scalar(v),
            type(v.unit),
            str(v.unit),
            v.unit.scale,
            v.unit.powers,
            v.flags.owndata,
            v.flags.writeable,
            tuple(vars(v)),
        )

    keys = tuple(vars(model))
    rho = model.critical_density0
    assert model.critical_density0 is rho
    return (
        keys,
        quantity(rho),
        quantity(model.H0),
        scalar(model.Ogamma0),
        scalar(model.Onu0),
        scalar(model.Ode0),
        scalar(model.Ok0),
        model.name,
        model.meta,
        tuple((type(arg), scalar(arg)) for arg in model._inv_efunc_scalar_args),
        quantity(model.critical_density([0.0, 0.5, 2.0])),
        quantity(model.comoving_distance([0.0, 0.5, 2.0])),
        tuple(vars(model)),
    )


def outcome(cls, *args, **kwargs):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            value = state(cls(*args, **kwargs))
        except (ValueError, TypeError, OverflowError, FloatingPointError, ZeroDivisionError) as exc:
            value = type(exc), str(exc)
        return value, [(w.category, str(w.message)) for w in seen]


@pytest.mark.parametrize(
    "h",
    [
        1,
        np.nextafter(1.0, 0),
        np.nextafter(1.0, 2),
        70.0,
        np.float64(68.9),
        np.float32(71),
        200,
        np.nextafter(200.0, 201),
        -70,
        0,
        67 * u.km / u.Mpc / u.s,
        2.3e-18 / u.s,
    ],
)
@pytest.mark.parametrize("om", [0.0, 0.3, 1.0])
def test_exact_quantities_and_cache_state(h, om):
    ref = outcome(Original, h, om)
    assert outcome(Local, h, om) == ref
    with r.reuse_density_units():
        Original(55, 0.4)
        assert outcome(Original, h, om) == ref


@pytest.mark.parametrize(
    "args, kwargs",
    [
        ((70, -0.5), {}),
        ((65, 0.3), {"Tcmb0": 2.725, "m_nu": [0, 0, 0.06] * u.eV}),
        ((71, 0.2), {"Ob0": 0.3}),
        ((71, 0.2), {"Ob0": 0.05, "meta": {"x": [2]}, "name": "a"}),
        ((67, 0.31), {"Neff": -1}),
        ((67, 0.31), {"Tcmb0": 3 * u.s}),
        ((42 * u.s, 0.3), {}),
        (([68.0, 70.0], 0.3), {}),
        ((68.0, [0.2, 0.4]), {}),
        ((None, 0.3), {}),
    ],
)
def test_kwargs_warnings_and_failures(args, kwargs):
    ref = outcome(Original, *args, **kwargs)
    assert outcome(Local, *args, **kwargs) == ref
    with r.reuse_density_units():
        Original(70, 0.3)
        assert outcome(Original, *args, **kwargs) == ref


def test_multiple_models_have_no_shared_output():
    expected = Original(68, 0.3).critical_density0
    with r.reuse_density_units() as scope:
        a = Original(68, 0.3)
        b = Original(68, 0.3)
        assert type(a) is type(b) is Original
        assert not np.shares_memory(a.critical_density0, b.critical_density0)
        assert a.critical_density0.unit is not b.critical_density0.unit
        assert a.critical_density0.unit.bases is not b.critical_density0.unit.bases
        a.critical_density0[...] = 0 * expected.unit
        assert a.critical_density0 == 0
        assert b.critical_density0 == expected
        del vars(a)["critical_density0"]
        assert a.critical_density0 == expected
    assert scope.snapshot() == {
        "active": False,
        "restored": True,
        "hits": 2,
        "searches": 1,
        "fallbacks": 0,
    }
    assert Original.critical_density0 is not scope.binding


def test_fallback_and_context_isolation(monkeypatch):
    class Other(Original):
        @classmethod
        def _register_cls(cls):
            pass

    ref = state(Original(71, 0.3))
    with r.reuse_density_units() as scope:

        def check():
            assert state(Original(71, 0.3)) == ref

        check()
        with r.use_backend("astropy"):
            check()
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            check()
        with u.set_enabled_equivalencies([]):
            check()
        with u.add_enabled_equivalencies(u.spectral()):
            check()
        with monkeypatch.context() as m:
            m.setattr(u.cgs, "_extra_namespace_item", None, raising=False)
            check()
        Context().run(check)
        with ThreadPoolExecutor(1) as pool:
            pool.submit(copy_context().run, check).result()
            with pytest.raises(RuntimeError, match="main thread"):
                pool.submit(r.reuse_density_units().__enter__).result()
        assert state(Other(71, 0.3)) == ref
        check()
        assert scope.snapshot()["fallbacks"] == 8
        assert scope.snapshot()["hits"] == 1


def test_restoration_errors_and_reentry():
    original = Original.critical_density0
    with pytest.raises(LookupError, match="user"):
        with r.reuse_density_units() as scope:
            with pytest.raises(RuntimeError, match="already in use"):
                with r.reuse_density_units():
                    pytest.fail("overlapping scopes")
            with pytest.raises(ValueError):
                Context().run(scope.__exit__, None, None, None)
            raise LookupError("user")
    assert scope.restored
    assert Original.critical_density0 is original and "critical_density0" not in vars(Original)
    with pytest.raises(RuntimeError, match="already in use"):
        with scope:
            pytest.fail("stale token")
    sentinel = object()
    try:
        with pytest.raises(RuntimeError, match="replaced"):
            with r.reuse_density_units() as conflict:
                Original.critical_density0 = sentinel
        assert Original.critical_density0 is sentinel
        assert not conflict.snapshot()["restored"]
    finally:
        del Original.critical_density0


def test_one_unit_search_for_many_hubble_values(monkeypatch):
    assert astropy.__version__ == "7.2.4"
    calls = []
    original = u.UnitBase.to_system

    def counted(unit, system):
        if system is u.cgs:
            calls.append(unit)
        return original(unit, system)

    monkeypatch.setattr(u.UnitBase, "to_system", counted)
    with r.capture_dispatch() as dispatch, r.reuse_density_units() as scope:
        for h in np.linspace(1, 200, 101):
            Original(h, 0.3)
    assert len(calls) == 1
    assert scope.snapshot()["hits"] == 100
    operation = "cosmology.original.FlatLambdaCDM.critical_density0"
    assert dispatch == {
        (operation, "astropy", "CGS unit search"): 1,
        (operation, "cache", "CGS unit reuse"): 100,
    }


def test_scoped_hubble_domain_and_seeded_sweep():
    rng = np.random.default_rng(41)
    cases = [
        (np.nextafter(1.0, 0.0), 0.3),
        (1.0, 0.3),
        (200.0, 0.3),
        (np.nextafter(200.0, np.inf), 0.3),
    ]
    cases.extend(zip(rng.uniform(1.0, 200.0, 96), rng.uniform(0.0, 1.0, 96), strict=True))
    expected = [state(Original(h, m)) for h, m in cases]
    with r.reuse_density_units() as audit:
        assert [state(Original(h, m)) for h, m in cases] == expected
    assert audit.snapshot()["fallbacks"] == 2
    assert audit.snapshot()["hits"] == 97
    assert [state(Local(h, m)) for h, m in cases] == expected


def test_quantity_override_is_observed(monkeypatch):
    original = u.Quantity.cgs
    calls = []

    def observe(q):
        calls.append(str(q.unit))
        return original.__get__(q)

    with r.reuse_density_units() as scope:
        Original(70, 0.3)
        monkeypatch.setattr(u.Quantity, "cgs", property(observe))
        Original(70, 0.3)
    Local(70, 0.3)
    assert len(calls) == 2
    assert scope.snapshot()["fallbacks"] == 1


def test_local_property_observes_original_override(monkeypatch):
    seen = []
    original = Original.critical_density0

    def observe(model):
        seen.append(type(model))
        return original.__get__(model)

    monkeypatch.setattr(Original, "critical_density0", property(observe))
    Local(67, 0.4)
    assert seen == [Local]
