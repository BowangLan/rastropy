"""Compare FlatLambdaCDM constructor results, state transitions and failures."""

import inspect
import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context
from types import MethodType

import numpy as np
import pytest
from astropy import units as u
from astropy.cosmology import FlatLambdaCDM as Model
from astropy.cosmology import units as cu

import rastropy
from rastropy import _flat_models as fast
from rastropy import _native


@pytest.fixture(autouse=True)
def standard_registry(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    with rastropy.use_backend("auto"), u.set_enabled_equivalencies(cu.dimensionless_redshift()):
        yield


def scalar(v):
    a = np.asarray(v)
    return type(v), a.shape, a.dtype.str, a.tobytes()


def quantity(q):
    base = q.base
    return (
        scalar(q),
        q.flags.num,
        q.strides,
        tuple(vars(q)),
        type(base),
        None if base is None else (base.flags.num, base.strides, base.dtype.str, type(base.base)),
        type(q.unit),
        q.unit.scale,
        tuple(q.unit.bases),
        tuple(q.unit.powers),
    )


def snapshot(c):
    aliases = (
        c.H0.unit is Model.H0.unit,
        c.Tcmb0.unit is u.K,
        c._inv_efunc_scalar_args[0] is c.Om0,
        c._inv_efunc_scalar_args[1] is c.Ode0,
    )
    assert c.critical_density0 is c.critical_density0
    result = []
    for key, v in vars(c).items():
        if isinstance(v, u.Quantity):
            item = quantity(v)
        elif type(v) is MethodType:
            assert v.__self__ is c
            item = v.__func__
        elif type(v) in (float, np.float64):
            item = scalar(v)
        else:
            item = v
        result.append((key, type(v), item))
    return type(c), aliases, tuple(result)


def observation(args, kwargs, extra):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            c = Model(*args, **kwargs)
        except (ValueError, TypeError, AttributeError, ArithmeticError, u.UnitsError) as exc:
            data = (type(exc), str(exc), type(exc.__cause__))
        else:
            if extra:
                init = snapshot(c)
                z = np.array([0.0, 0.1, 0.55, 1.5])
                science = [
                    quantity(fn(z))
                    for fn in (c.comoving_distance, c.H, c.critical_density, c.age, c.lookback_time)
                ]
                data = (init, repr(c), science, snapshot(c))
            else:
                data = (type(c), repr(c), tuple(vars(c)), quantity(c.critical_density0))
    return data, [(w.category, str(w.message)) for w in seen]


def compare(*args, native=True, **kwargs):
    previous = Model.__init__
    expected = observation(args, kwargs, native)
    with rastropy.capture_dispatch() as calls, rastropy.accelerate_flat_models():
        Model(68, 0.29)
        calls.clear()
        actual = observation(args, kwargs, native)
    assert Model.__init__ is previous
    assert actual == expected
    assert list(calls.values()) == [1]
    assert next(iter(calls))[1] == ("rust" if native else "astropy")


@pytest.mark.parametrize("form", ["positional", "mixed", "named"])
@pytest.mark.parametrize("h", [1, 73.021, np.float64(71.125), 200.0])
@pytest.mark.parametrize("m", [-0.0, 0, 0.28, np.float64(0.317), 1, 1.25, 2.0])
def test_all_state_and_evaluation(form, h, m):
    if form == "positional":
        compare(h, m)
    elif form == "mixed":
        compare(h, Om0=m)
    else:
        compare(Om0=m, H0=h)


@pytest.mark.parametrize(
    "args,kwargs",
    [
        ((), {}),
        ((70,), {}),
        ((70, 0.3), {"bogus": 1}),
        ((70,), {"H0": 70, "Om0": 0.3}),
        ((70, 0.3, 2.725), {}),
        ((70, 0.3), {"name": "named", "meta": {"refs": [1]}}),
        ((70, 0.3), {"Ob0": 0.5}),
        ((70, 0.3), {"Tcmb0": 0}),
        ((70 * u.km / u.s / u.Mpc, 0.3), {}),
        ((70 * u.m, 0.3), {}),
        ((np.array([70.0, 71.0]), 0.3), {}),
        ((np.float32(70.0), 0.3), {}),
        ((70, np.int64(1)), {}),
        ((True, False), {}),
        ((1 << 2000, 0.3), {}),
        ((0, 0.3), {}),
        ((-1.0, 0.3), {}),
        ((np.nextafter(1.0, 0.0), 0.3), {}),
        ((np.nextafter(200.0, np.inf), 0.3), {}),
        ((70, np.nextafter(2.0, np.inf)), {}),
        ((70, -np.nextafter(0.0, 1.0)), {}),
        ((np.inf, 0.3), {}),
        ((70, np.nan), {}),
        ((70, -np.inf), {}),
    ],
)
def test_declined_calls_and_exceptions(args, kwargs):
    compare(*args, **kwargs, native=False)


def test_identity_and_independence_after_exit():
    original = Model.__init__
    old_sig = inspect.signature(original)
    with rastropy.capture_dispatch() as calls, rastropy.accelerate_flat_models():
        assert inspect.signature(Model.__init__) == old_sig
        first, a, b = [Model(70, 0.3) for _ in range(3)]
        assert calls[(fast._OPERATION, "astropy", "first model")] == 1
        assert calls[(fast._OPERATION, "rust", "flat model")] == 2
    assert Model.__init__ is original
    assert a == b == first and snapshot(a) == snapshot(b) == snapshot(first)
    assert all(snapshot(a)[1])
    assert a._nu_info is not b._nu_info
    assert a.critical_density0.unit is not b.critical_density0.unit
    assert a.critical_density0.unit.bases is not b.critical_density0.unit.bases
    assert a.critical_density0.unit.powers is not b.critical_density0.unit.powers
    for k in ("H0", "Tcmb0", "critical_density0"):
        assert not np.shares_memory(getattr(a, k), getattr(b, k))
    assert snapshot(pickle.loads(pickle.dumps(a))) == snapshot(pickle.loads(pickle.dumps(first)))
    for c in (a, first):
        c.meta["catalog"] = [7]
        c.critical_density0[...] = 1.0 * u.g / u.cm**3
        with pytest.raises(ValueError):
            c.H0[...] = 2 * c.H0
        with pytest.raises(AttributeError):
            c.Om0 = 0.4
    assert not b.meta and b.critical_density0.value != 1.0
    assert snapshot(a) == snapshot(first)
    errors = []
    for model in (first, a):
        assert model.clone() is model
        with pytest.raises(TypeError) as err:
            model.clone(name="child", H0=80)
        errors.append(err.value.args)
    assert errors[0] == errors[1]


def test_second_init_follows_original_partial_mutation():
    baseline, candidate = Model(72, 0.3), Model(72, 0.3)
    for c, scope in ((baseline, nullcontext()), (candidate, rastropy.accelerate_flat_models())):
        c.meta["ref"] = 2
        with scope:
            Model(71, 0.32)
            with pytest.raises(AttributeError, match="cannot assign to field 'H0'"):
                Model.__init__(c, 77, 0.4, name="changed")
    assert snapshot(baseline) == snapshot(candidate)


@pytest.mark.parametrize("reason", ["disable", "forced", "err", "registry", "namespace", "base"])
def test_runtime_change_preserves_reference(monkeypatch, reason):
    previous = Model.__init__
    with rastropy.accelerate_flat_models():
        Model(70, 0.3)
        cm = nullcontext()
        if reason == "disable":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
        if reason == "forced":
            cm = rastropy.use_backend("astropy")
        if reason == "err":
            cm = np.errstate(under="warn")
        if reason == "registry":
            cm = u.add_enabled_equivalencies(u.spectral())
        if reason == "namespace":
            monkeypatch.setattr(u.cgs, "__doc__", "updated")
        if reason == "base":
            monkeypatch.setattr(u.cgs, "bases", set(u.cgs.bases) | {u.m})
        with cm, rastropy.capture_dispatch() as calls:
            expected = object.__new__(Model)
            previous(expected, 70.3, 0.28)
            actual = Model(70.3, 0.28)
            assert snapshot(actual) == snapshot(expected)
            assert all(key[1] != "rust" for key in calls)
    assert Model.__init__ is previous


def test_scopes_threads_and_binding_ownership(monkeypatch):
    original = Model.__init__

    def run():
        with rastropy.capture_dispatch() as calls:
            Model(69, 0.3)
        return list(calls)

    with pytest.raises(RuntimeError, match="exit"), rastropy.accelerate_flat_models():
        bound = Model.__init__
        Model(71, 0.3)
        with rastropy.accelerate_flat_models():
            assert Model.__init__ is bound and run()[0][1] == "rust"
            assert not Context().run(run)
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert not pool.submit(copy_context().run, run).result()
        raise RuntimeError("exit")
    assert Model.__init__ is original
    with monkeypatch.context() as patch:
        patch.setattr(Model, "__init__", original)
        with rastropy.accelerate_flat_models():
            Model.__init__ = foreign = lambda *a, **kw: None  # noqa: E731
        assert Model.__init__ is foreign
    assert Model.__init__ is original


def test_native_namespace_uses_identity():
    class Bomb:
        def __eq__(self, other):
            pytest.fail("comparison hook")

    d = {"a": Bomb(), "b": Bomb()}
    kernel = _native.flat_model_terms
    assert kernel(70.0, 0.3, d, d.copy()) is not None
    for other in ({}, dict(d, b=Bomb()), dict(reversed(d.items())), dict(d, c=Bomb())):
        assert kernel(70.0, 0.3, d, other) is None
