"""Canonical forward-hook admission before any speculative batch evaluation."""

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
from rastropy.cosmology._brent_forward import forward_ready

_BASE = importlib.import_module("astropy.cosmology._src.flrw.base")
_NAMES = ("Planck13", "Planck15", "Planck18", "WMAP1", "WMAP3", "WMAP5", "WMAP7", "WMAP9")
_METHODS = (
    "comoving_distance",
    "luminosity_distance",
    "distmod",
    "comoving_volume",
    "lookback_time",
    "age",
)


@pytest.mark.parametrize("name", _NAMES)
@pytest.mark.parametrize("method", _METHODS)
def test_original_canonical_forward_methods_are_admitted(name, method):
    assert forward_ready(getattr(getattr(fast, name), method))


def test_clones_and_reference_models_remain_outside_guard():
    assert not forward_ready(fast.Planck18.clone(name="custom").age)
    assert not forward_ready(reference.Planck18.age)
    assert not forward_ready(lambda points: points)


@pytest.mark.parametrize(
    "owner,name",
    [
        (fast.FlatLambdaCDM, "_integral_age"),
        (fast.FlatLambdaCDM, "_integral_lookback_time"),
        (fast.FlatLambdaCDM, "_integral_comoving_distance_z1z2"),
        (fast.FlatLambdaCDM, "_native_integrals"),
        (fast.FlatLambdaCDM, "_native_tail_integrals67"),
        (fast.FlatLambdaCDM, "_native_model_eligible"),
        (fast.FlatLambdaCDM, "_comoving_distance_z1z2"),
        (fast.FlatLambdaCDM, "_age"),
        (fast.FlatLambdaCDM, "_lookback_time"),
        (_BASE.FLRW, "_age"),
        (_BASE.FLRW, "_lookback_time_integrand_scalar"),
        (_BASE.FLRW, "comoving_distance"),
    ],
)
def test_class_callback_replacement_is_rejected_without_invocation(owner, name, monkeypatch):
    calls = []

    def replacement(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("admission invoked replacement")

    with monkeypatch.context() as patch:
        patch.setattr(owner, name, replacement)
        assert not forward_ready(fast.Planck18.age)
        assert not calls
    assert forward_ready(fast.Planck18.age)


@pytest.mark.parametrize(
    "name", ["_integral_age", "_comoving_distance_z1z2", "_age", "_inv_efunc_scalar"]
)
def test_instance_callback_shadowing_is_rejected_without_invocation(name, monkeypatch):
    calls = []

    def replacement(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("admission invoked replacement")

    with monkeypatch.context() as patch:
        patch.setitem(vars(fast.Planck18), name, MethodType(replacement, fast.Planck18))
        assert not forward_ready(fast.Planck18.age)
        assert not calls
    assert forward_ready(fast.Planck18.age)


def test_code_change_is_rejected_and_restored(monkeypatch):
    function = fast.FlatLambdaCDM._native_integrals

    def replacement(*args, **kwargs):
        raise AssertionError("changed hook must not be invoked")

    with monkeypatch.context() as patch:
        patch.setattr(function, "__code__", replacement.__code__)
        assert not forward_ready(fast.Planck18.age)
    assert forward_ready(fast.Planck18.age)


def test_public_decorator_target_change_is_rejected(monkeypatch):
    decorator = inspect.getattr_static(fast.FlatLambdaCDM, "age")

    def replacement(*args, **kwargs):
        raise AssertionError("changed decorator target must not be invoked")

    with monkeypatch.context() as patch:
        patch.setitem(vars(decorator), "__wrapped__", replacement)
        assert not forward_ready(fast.Planck18.age)
    assert forward_ready(fast.Planck18.age)


def test_mutated_scalar_callback_arguments_are_rejected(monkeypatch):
    arguments = fast.Planck18._inv_efunc_scalar_args
    with monkeypatch.context() as patch:
        patch.setitem(vars(fast.Planck18), "_inv_efunc_scalar_args", (*arguments[:-1], [1.0]))
        assert not forward_ready(fast.Planck18.age)
    assert forward_ready(fast.Planck18.age)


def test_private_callback_fallback_has_exact_scalar_calls_and_storage(monkeypatch):
    # This callback exposes 32 scalar-lane semantics. Admission must reject it
    # before speculative guard endpoints can invoke it on a full-size vector.
    from rastropy.cosmology._inverse_brent import z_at_value

    target = np.linspace(0.2, 2.0, 32)
    original_target = target.copy()
    calls = []

    def instrumented(model, redshift):
        points = np.asanyarray(redshift)
        calls.append((points.ndim, points.shape, points.tobytes()))
        return (1.0 + points) * 1000 * u.Gyr

    def observe(function):
        calls.clear()
        result = function(fast.Planck18.age, (1.0 + target) * 1000 * u.Gyr)
        return result, list(calls)

    with monkeypatch.context() as patch:
        patch.setattr(fast.FlatLambdaCDM, "_age", instrumented)
        assert not forward_ready(fast.Planck18.age)
        expected, expected_calls = observe(reference.z_at_value)
        actual, actual_calls = observe(z_at_value)
    assert expected_calls == actual_calls
    assert len(actual_calls) >= 32
    assert all(ndim == 0 for ndim, _, _ in actual_calls)
    assert actual.value.tobytes() == expected.value.tobytes()
    assert actual.shape == expected.shape
    assert actual.strides == expected.strides
    assert actual.flags == expected.flags
    np.testing.assert_array_equal(target, original_target)


def test_preimport_private_callback_is_not_trusted():
    code = textwrap.dedent(
        """
        import importlib
        import json
        import sys
        import astropy.cosmology as reference
        from astropy import units as u
        import numpy as np

        sys.path.insert(0, sys.argv[1])
        base = importlib.import_module('astropy.cosmology._src.flrw.base')
        calls = []
        def replacement(self, z):
            points = np.asanyarray(z)
            calls.append(points.ndim)
            return (1.0 + points) * 1000 * u.Gyr
        base.FLRW._age = replacement
        import rastropy.cosmology as fast
        from rastropy.cosmology._brent_forward import forward_ready
        from rastropy.cosmology._inverse_brent import z_at_value
        assert not forward_ready(fast.Planck18.age)
        target = np.linspace(1200.0, 3000.0, 32) * u.Gyr
        def observe(function):
            calls.clear()
            result = function(fast.Planck18.age, target)
            return result, list(calls)
        expected, expected_calls = observe(reference.z_at_value)
        actual, actual_calls = observe(z_at_value)
        assert actual_calls == expected_calls
        assert all(value == 0 for value in actual_calls)
        assert actual.value.tobytes() == expected.value.tobytes()
        print(json.dumps({'ready': False, 'calls_match': True}))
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
    assert json.loads(result.stdout) == {"ready": False, "calls_match": True}


def test_admission_does_not_invoke_replaced_descriptor(monkeypatch):
    calls = []

    def descriptor(model):
        calls.append(model)
        raise AssertionError("admission evaluated a private descriptor")

    with monkeypatch.context() as patch:
        patch.setattr(fast.FlatLambdaCDM, "_native_model_eligible", property(descriptor))
        assert not forward_ready(fast.Planck18.age)
        assert calls == []
    assert forward_ready(fast.Planck18.age)


def test_replaced_exported_realization_is_not_canonical(monkeypatch):
    original = fast.Planck18
    clone = original.clone(name="clone")
    with monkeypatch.context() as patch:
        patch.setattr(fast, "Planck18", clone)
        assert not forward_ready(clone.age)
        assert not forward_ready(original.age)
    assert forward_ready(original.age)
