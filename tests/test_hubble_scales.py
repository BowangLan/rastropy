"""Lazy Hubble properties including ordering, identity, mutation and fallback."""

import itertools
import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import cosmology as c
from astropy import units as u
from astropy.cosmology import units as cu

import rastropy as rt
from rastropy import _hubble_scales as impl

NAMES = ("h", "hubble_distance", "hubble_time")
F = c.FlatLambdaCDM


@pytest.fixture(autouse=True)
def ordinary(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    with rt.use_backend("auto"), u.set_enabled_equivalencies(cu.dimensionless_redshift()):
        yield


def values(model, names=NAMES):
    results = []
    with warnings.catch_warnings(record=True) as observed:
        warnings.simplefilter("always")
        for name in names:
            try:
                value = getattr(model, name)
            except (ValueError, TypeError, ZeroDivisionError, ArithmeticError, u.UnitsError) as e:
                results.append((type(e), str(e), tuple(vars(model))))
                continue
            assert value is vars(model)[name] is getattr(model, name)
            if isinstance(value, u.Quantity):
                target = u.Gyr if name == "hubble_time" else u.Mpc
                assert value.unit == target
                results.append(
                    (
                        type(value),
                        value.unit,
                        value.unit is target,
                        value.shape,
                        value.strides,
                        value.dtype,
                        value.flags.num,
                        tuple(vars(value)),
                        type(value.base),
                        value.base.flags.num if isinstance(value.base, np.ndarray) else None,
                        type(getattr(value.base, "base", None)),
                        np.asarray(value).tobytes(),
                    )
                )
            else:
                results.append((type(value), np.asarray(value).tobytes()))
            results.append(tuple(vars(model)))
    return results, [(w.category, str(w.message)) for w in observed]


def warm():
    m = F(68, 0.31)
    values(m)


@pytest.mark.parametrize("order", list(itertools.permutations(NAMES)))
@pytest.mark.parametrize("h", [1, np.nextafter(1.0, 2), 73.021, np.nextafter(200.0, 0), 200])
def test_insertion_order_and_reaccess(order, h):
    baseline = F(h, 0.3)
    before = tuple(vars(baseline))
    expected = values(baseline, order)
    original = tuple(getattr(c.FLRW, k) for k in NAMES)
    with rt.accelerate_hubble_scales():
        with rt.capture_dispatch() as first:
            warm()
        assert len(first) == 3 and all(k[2] == "first access" for k in first)
        with rt.capture_dispatch() as calls:
            candidate = F(h, 0.3)
            assert tuple(vars(candidate)) == before
            assert values(candidate, order) == expected
            assert values(candidate) == values(baseline)
        assert calls == {("cosmology.FLRW." + k, "rust", ""): 1 for k in NAMES}
    assert tuple(getattr(c.FLRW, k) for k in NAMES) == original
    assert not set(NAMES).intersection(vars(c.FLRW))
    assert values(candidate) == values(baseline)
    # Deserialization can reconstruct an equivalent but distinct unit.
    assert values(pickle.loads(pickle.dumps(candidate))) == values(
        pickle.loads(pickle.dumps(baseline))
    )


@pytest.mark.parametrize("cls", impl._MODELS)
def test_all_standard_flrw_classes(cls):
    args = (70, 0.31) if cls.__name__.startswith("Flat") else (70, 0.31, 0.67)
    first, second = (cls(*args, Tcmb0=2.725, Ob0=0.049) for _ in range(2))
    expected = values(first)
    with rt.accelerate_hubble_scales():
        warm()
        with rt.capture_dispatch() as calls:
            assert values(second) == expected
        assert calls == {("cosmology.FLRW." + k, "rust", ""): 1 for k in NAMES}


def test_fresh_mutable_quantities_and_prior_cache():
    models = [F(70, 0.3) for _ in range(3)]
    existing = models[0].hubble_distance
    existing[...] = 42 * u.Mpc
    with rt.accelerate_hubble_scales():
        warm()
        with rt.capture_dispatch() as calls:
            a, b, d = (m.hubble_distance for m in models)
            assert a is existing and a.value == 42
            assert b is not d and not np.shares_memory(b, d) and b == d
            b[...] = 19 * u.Mpc
            assert b.value == 19 and d.value != 19
            del vars(models[1])["hubble_distance"]
            assert models[1].hubble_distance == d
    assert calls == {("cosmology.FLRW.hubble_distance", "rust", ""): 3}


@pytest.mark.parametrize(
    "h",
    [0.0, -3.0, np.nextafter(1.0, 0), np.nextafter(200.0, np.inf), float("nan"), -np.inf, np.inf],
)
def test_boundaries_and_warning_order(h):
    with np.errstate(all="ignore"):
        first, second = F(h, 0.3), F(h, 0.3)
    expected = values(first)
    with rt.accelerate_hubble_scales():
        warm()
        with rt.capture_dispatch() as calls:
            assert values(second) == expected
    assert len(calls) == 3 and all(k[1] == "astropy" for k in calls)


@pytest.mark.parametrize(
    "mode",
    [
        "subclass",
        "registry",
        "error",
        "writeable",
        "units",
        "disabled",
        "backend",
        "unit_info",
        "bad_shape",
    ],
)
def test_delegation(monkeypatch, mode):
    class Child(F):
        pass

    cls = Child if mode == "subclass" else F
    a, b = cls(70, 0.30), cls(70, 0.30)
    cm = nullcontext()
    if mode == "registry":
        cm = u.add_enabled_equivalencies(u.spectral())
    if mode == "error":
        cm = np.errstate(over="raise")
    if mode == "backend":
        cm = rt.use_backend("astropy")
    for model in a, b:
        if mode == "writeable":
            model.H0.setflags(write=True)
        if mode == "units":
            vars(model)["H0"] = 50 * u.m
        if mode == "unit_info":
            model.H0.info.name = "Hubble rate"
        if mode == "bad_shape":
            vars(model)["H0"] = np.array([60.0, 70.0]) * F.H0.unit
    with rt.accelerate_hubble_scales():
        warm()
        if mode == "disabled":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "yes")
        # Read with a separate context to avoid bypassing the test's default registry.
        with cm:
            with rt.use_backend("astropy"):
                expected = values(a)
            with rt.capture_dispatch() as calls:
                assert values(b) == expected
    assert not any(k[1] == "rust" for k in calls)


def test_exception_context_and_competing_binding():
    orig = c.FLRW.hubble_time

    def run():
        with rt.capture_dispatch() as calls:
            F(69, 0.31).hubble_time
        return calls

    with pytest.raises(RuntimeError, match="exit"), rt.accelerate_hubble_scales():
        warm()
        with rt.accelerate_hubble_scales():
            assert run() == {("cosmology.FLRW.hubble_time", "rust", ""): 1}
        assert not Context().run(run)
        with ThreadPoolExecutor(1) as pool:
            assert not pool.submit(copy_context().run, run).result()
        raise RuntimeError("exit")
    assert c.FLRW.hubble_time is orig
    try:
        with rt.accelerate_hubble_scales():
            c.FLRW.hubble_time = replacement = object()
        assert c.FLRW.hubble_time is replacement
    finally:
        del c.FLRW.hubble_time
    assert c.FLRW.hubble_time is orig
