"""Original Astropy realization methods retain their public scalar semantics."""

import importlib
import inspect
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path
from types import MethodType

import astropy.cosmology as reference
import numpy as np
import pytest
from astropy import units as u

import rastropy.cosmology as fast
from rastropy._config import capture_dispatch
from rastropy.cosmology._brent_forward import forward_ready, resolve_forward

_NAMES = ("Planck13", "Planck15", "Planck18", "WMAP1", "WMAP3", "WMAP5", "WMAP7", "WMAP9")
_METHODS = (
    "comoving_distance",
    "luminosity_distance",
    "distmod",
    "comoving_volume",
    "lookback_time",
    "age",
)
_REALIZATIONS = importlib.import_module("astropy.cosmology.realizations")
_CORE = importlib.import_module("astropy.cosmology._src.core")


def _array_state(value):
    array = np.asarray(value)
    return (
        array.dtype.str,
        array.shape,
        array.strides,
        array.tobytes(),
        tuple(bool(array.flags[key]) for key in ("C", "F", "O", "W", "A", "X")),
    )


def _state(value):
    if isinstance(value, u.Quantity):
        return (type(value), value.unit.to_string(), _array_state(value))
    if isinstance(value, np.ndarray):
        return (type(value), _array_state(value))
    if isinstance(value, np.generic):
        return (type(value), value.tobytes())
    if isinstance(value, dict):
        return (type(value), tuple((key, _state(item)) for key, item in value.items()))
    if isinstance(value, (tuple, list)):
        return (type(value), tuple(_state(item) for item in value))
    if callable(value):
        return (type(value), id(value))
    return (type(value), value)


@pytest.mark.parametrize("name", _NAMES)
@pytest.mark.parametrize("method", _METHODS)
def test_only_exact_original_realizations_map_to_fast_evaluators(name, method):
    original = getattr(getattr(reference, name), method)
    evaluator = resolve_forward(original)
    assert evaluator is not None
    assert type(evaluator.__self__) is fast.FlatLambdaCDM
    assert evaluator.__self__ is not getattr(fast, name)
    assert evaluator.__self__ is not original.__self__
    assert _state(vars(evaluator.__self__)) == _state(vars(getattr(fast, name)))
    assert evaluator.__func__ is original.__func__
    assert not forward_ready(original)
    assert not forward_ready(evaluator)
    assert resolve_forward(evaluator) is None
    canonical = getattr(getattr(fast, name), method)
    assert forward_ready(canonical)
    assert resolve_forward(canonical) is canonical


def test_clones_subclasses_and_unbound_functions_are_not_mapped():
    class Custom(reference.FlatLambdaCDM):
        @classmethod
        def _register_cls(cls):
            pass

    custom = Custom(**dict(reference.Planck18.parameters))
    for function in (
        reference.Planck18.clone(name="clone").age,
        fast.Planck18.clone(name="clone").age,
        custom.age,
        reference.FlatLambdaCDM.age,
        lambda points: points,
    ):
        assert resolve_forward(function) is None


@pytest.mark.parametrize("name", ("Planck18", "WMAP9"))
@pytest.mark.parametrize("method", _METHODS)
def test_original_call_keeps_complete_auxiliary_fast_state_with_cold_caches(name, method):
    original = getattr(reference, name)
    auxiliary = getattr(fast, name)
    function = getattr(original, method)
    target = function(np.linspace(0.07, 3.8, 32))
    initial = dict(vars(auxiliary))
    try:
        vars(auxiliary).pop("hubble_time", None)
        vars(auxiliary).pop("hubble_distance", None)
        before_bindings = dict(vars(auxiliary))
        before_state = _state(vars(auxiliary))
        reference.z_at_value(function, target)
        assert _state(vars(auxiliary)) == before_state
        with capture_dispatch() as audit:
            fast.z_at_value(function, target)
        assert audit[("cosmology.z_at_value", "rust", "batched reference Brent algorithm")] == 1
        assert _state(vars(auxiliary)) == before_state
        assert set(vars(auxiliary)) == set(before_bindings)
        assert all(vars(auxiliary)[key] is value for key, value in before_bindings.items())
        assert "hubble_time" not in vars(auxiliary)
        assert "hubble_distance" not in vars(auxiliary)
    finally:
        vars(auxiliary).clear()
        vars(auxiliary).update(initial)


def test_original_scratch_evaluator_bypasses_constructor_and_copy_hooks(monkeypatch):
    calls = []

    def replacement(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("scratch evaluator invoked a construction/copy hook")

    with monkeypatch.context() as patch:
        patch.setattr(fast.FlatLambdaCDM, "__init__", replacement)
        patch.setattr(fast.FlatLambdaCDM, "__copy__", replacement, raising=False)
        patch.setattr(fast.FlatLambdaCDM, "__deepcopy__", replacement, raising=False)
        patch.setattr(fast.FlatLambdaCDM, "__reduce_ex__", replacement)
        evaluator = resolve_forward(reference.Planck18.age)
        assert evaluator is not None
        assert calls == []
        scratch_state = vars(evaluator.__self__)
        assert scratch_state is not vars(fast.Planck18)
        assert all(scratch_state[key] is value for key, value in vars(fast.Planck18).items())


@pytest.mark.parametrize("name", ("Planck18", "WMAP9"))
@pytest.mark.parametrize("method", _METHODS)
def test_original_public_call_matches_literal_cache_state_and_does_not_alias(name, method):
    original = getattr(reference, name)
    accelerated = getattr(fast, name)
    function = getattr(original, method)
    redshifts = np.linspace(0.07, 3.8, 32)
    target = function(redshifts)
    target_before = _state(target)
    redshifts_before = _state(redshifts)
    original_state = dict(vars(original))
    model_bindings = {key: getattr(_REALIZATIONS, key) for key in _NAMES}
    registry = dict(vars(_CORE)["_COSMOLOGY_CLASSES"])
    try:
        # Scalar calls populate the same late cache as the literal reference.
        # Remove it after target creation so a warm target cannot hide a gap.
        vars(original).pop("hubble_time", None)
        vars(original).pop("hubble_distance", None)
        cold = dict(vars(original))
        before = _state(cold)
        assert resolve_forward(function) is not None
        assert _state(vars(original)) == before

        expected = reference.z_at_value(function, target)
        expected_after = _state(vars(original))
        expected_new = set(vars(original)) - set(cold)
        vars(original).clear()
        vars(original).update(cold)
        with capture_dispatch() as audit:
            actual = fast.z_at_value(function, target)
        assert audit[("cosmology.z_at_value", "rust", "batched reference Brent algorithm")] == 1
        assert _state(vars(original)) == expected_after
        assert set(vars(original)) - set(cold) == expected_new
        assert expected_new == {
            "hubble_time" if method in ("age", "lookback_time") else "hubble_distance"
        }
        assert type(actual) is type(expected)
        assert actual.unit is expected.unit
        assert actual.dtype == expected.dtype
        assert actual.shape == expected.shape
        assert actual.strides == expected.strides
        assert actual.flags == expected.flags
        assert np.all(np.abs(actual.value - expected.value) <= 2e-10 + 2e-8 * abs(expected.value))
        assert not np.shares_memory(actual, target)
        assert not np.shares_memory(actual, redshifts)
        assert not np.shares_memory(original.m_nu, accelerated.m_nu)
        if original._nu_info.nu_y is not None:
            assert not np.shares_memory(original._nu_info.nu_y, accelerated._nu_info.nu_y)
            assert original._nu_info.nu_y_list is not accelerated._nu_info.nu_y_list
        assert _state(target) == target_before
        assert _state(redshifts) == redshifts_before
        assert dict(vars(_CORE)["_COSMOLOGY_CLASSES"]) == registry
        assert all(getattr(_REALIZATIONS, key) is value for key, value in model_bindings.items())
    finally:
        vars(original).clear()
        vars(original).update(original_state)


@pytest.mark.parametrize("kind", ("class_private", "instance_private", "instance_scalar"))
def test_modified_original_callbacks_have_exact_reference_fallback_traces(kind, monkeypatch):
    model = reference.Planck18
    calls = []
    redshifts = np.linspace(0.2, 2.0, 32)

    def private(owner, redshift):
        points = np.asanyarray(redshift)
        calls.append((points.ndim, points.shape, points.dtype.str, points.tobytes()))
        return (1.0 + points) * 1000 * u.Gyr

    def scalar(redshift, *arguments):
        points = np.asanyarray(redshift)
        calls.append((points.ndim, points.shape, points.dtype.str, points.tobytes()))
        return 1.0

    with monkeypatch.context() as patch:
        if kind == "class_private":
            patch.setattr(reference.FlatLambdaCDM, "_age", private)
            function = model.age
            target = (1.0 + redshifts) * 1000 * u.Gyr
        elif kind == "instance_private":
            patch.setitem(vars(model), "_age", MethodType(private, model))
            function = model.age
            target = (1.0 + redshifts) * 1000 * u.Gyr
        else:
            patch.setitem(vars(model), "_inv_efunc_scalar", scalar)
            function = model.comoving_distance
            target = model.hubble_distance * redshifts
        assert resolve_forward(function) is None
        assert calls == []
        target_before = _state(target)

        calls.clear()
        expected = reference.z_at_value(function, target)
        expected_calls = list(calls)
        calls.clear()
        with capture_dispatch() as audit:
            actual = fast.z_at_value(function, target)
        assert calls == expected_calls
        assert all(ndim == 0 for ndim, *_ in calls)
        assert len(calls) >= len(redshifts)
        assert _array_state(actual) == _array_state(expected)
        assert actual.unit is expected.unit
        assert _state(target) == target_before
        assert not np.shares_memory(actual, target)
        assert audit[("cosmology.z_at_value", "astropy", "outside batched Brent domain")] == 1
        assert not any(
            op == "cosmology.z_at_value" and backend == "rust" for op, backend, _ in audit
        )


@pytest.mark.parametrize("which", ("original", "fast"))
@pytest.mark.parametrize("key", ("H0", "m_nu", "Ode0", "_nu_info", "hubble_time"))
def test_modified_physics_on_either_model_declines_without_callbacks(which, key, monkeypatch):
    model = reference.Planck18 if which == "original" else fast.Planck18
    replacements = {
        "H0": 71.0 * u.km / u.Mpc / u.s,
        "m_nu": [0.0, 0.0, 0.1] * u.eV,
        "Ode0": 0.7,
        "_nu_info": model._nu_info._replace(n_massless_nu=1),
        "hubble_time": 12.0 * u.Gyr,
    }
    with monkeypatch.context() as patch:
        patch.setitem(vars(model), key, replacements[key])
        assert resolve_forward(reference.Planck18.age) is None


def test_mutated_neutrino_arguments_and_arrays_decline(monkeypatch):
    model = reference.Planck18
    with monkeypatch.context() as patch:
        patch.setitem(
            vars(model), "_inv_efunc_scalar_args", (*model._inv_efunc_scalar_args[:-1], [1.0])
        )
        assert resolve_forward(model.age) is None
    masses = model.m_nu.copy()
    nu_y = model._nu_info.nu_y.copy()
    with monkeypatch.context() as patch:
        patch.setitem(vars(model), "m_nu", masses)
        patch.setitem(vars(model), "_nu_info", model._nu_info._replace(nu_y=nu_y))
        assert resolve_forward(model.age) is not None
        masses.value[0] = 0.01
        assert resolve_forward(model.age) is None
        masses.value[0] = 0.0
        nu_y[0] = 1.0
        assert resolve_forward(model.age) is None
    assert resolve_forward(model.age) is not None


@pytest.mark.parametrize("owner", (reference.FlatLambdaCDM, fast.FlatLambdaCDM))
def test_replaced_physical_descriptor_is_rejected_without_invocation(owner, monkeypatch):
    calls = []

    def replacement(model):
        calls.append(model)
        raise AssertionError("admission evaluated a physical descriptor")

    with monkeypatch.context() as patch:
        patch.setattr(owner, "hubble_time", property(replacement))
        assert resolve_forward(reference.Planck18.age) is None
        assert calls == []
    descriptor = inspect.getattr_static(owner, "hubble_time")
    with monkeypatch.context() as patch:
        patch.setattr(descriptor, "func", replacement)
        assert resolve_forward(reference.Planck18.age) is None
        assert calls == []


def test_replaced_original_export_is_not_treated_as_canonical(monkeypatch):
    original = reference.Planck18
    clone = original.clone(name="clone")
    with monkeypatch.context() as patch:
        patch.setattr(reference, "Planck18", clone)
        assert resolve_forward(clone.age) is None
        assert resolve_forward(original.age) is None
    with monkeypatch.context() as patch:
        patch.setattr(_REALIZATIONS, "Planck18", clone)
        assert resolve_forward(clone.age) is None
        assert resolve_forward(original.age) is None
    assert resolve_forward(original.age) is not None


def test_preimport_original_private_callback_is_rejected_without_speculative_calls():
    code = textwrap.dedent(
        """
        import json
        import sys
        import astropy.cosmology as reference
        import numpy as np
        from astropy import units as u

        calls = []
        def replacement(self, z):
            points = np.asanyarray(z)
            calls.append((points.ndim, points.shape, points.tobytes()))
            return (1.0 + points) * 1000 * u.Gyr
        reference.FlatLambdaCDM._age = replacement
        sys.path.insert(0, sys.argv[1])
        import rastropy.cosmology as fast
        from rastropy.cosmology._brent_forward import resolve_forward
        assert resolve_forward(reference.Planck18.age) is None
        assert calls == []
        target = np.linspace(1200.0, 3000.0, 32) * u.Gyr
        expected = reference.z_at_value(reference.Planck18.age, target)
        expected_calls = list(calls)
        calls.clear()
        actual = fast.z_at_value(reference.Planck18.age, target)
        assert calls == expected_calls
        assert all(ndim == 0 for ndim, *_ in calls)
        assert actual.value.tobytes() == expected.value.tobytes()
        print(json.dumps({'mapped': False, 'calls_match': True}))
        """
    )
    environment = dict(os.environ)
    for name in (
        "BLIS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "RAYON_NUM_THREADS",
    ):
        environment[name] = "1"
    package_parent = Path(__file__).resolve().parents[1] / "src"
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(package_parent)],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert json.loads(result.stdout) == {"mapped": False, "calls_match": True}
