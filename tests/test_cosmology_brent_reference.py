"""The Brent guard rejects solver replacement before and after its import."""

import importlib
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import astropy.cosmology as reference
import pytest
import scipy.optimize

from rastropy.cosmology._brent_reference import reference_ready

_ASTROPY_OPTIMIZE = importlib.import_module("astropy.cosmology._src.funcs.optimize")
_MINIMIZE = importlib.import_module("scipy.optimize._minimize")
_OPTIMIZE = importlib.import_module("scipy.optimize._optimize")


def test_unmodified_installed_reference_is_admitted():
    assert reference_ready()


@pytest.mark.parametrize(
    "owner,name",
    [
        (reference, "z_at_value"),
        (_ASTROPY_OPTIMIZE, "z_at_value"),
        (_ASTROPY_OPTIMIZE, "_z_at_scalar_value"),
        (scipy.optimize, "minimize_scalar"),
        (_MINIMIZE, "minimize_scalar"),
        (_MINIMIZE, "_recover_from_bracket_error"),
        (_OPTIMIZE, "_recover_from_bracket_error"),
        (_MINIMIZE, "_minimize_scalar_brent"),
        (_OPTIMIZE, "_minimize_scalar_brent"),
        (_OPTIMIZE, "bracket"),
        (_OPTIMIZE.Brent, "__init__"),
        (_OPTIMIZE.Brent, "set_bracket"),
        (_OPTIMIZE.Brent, "get_bracket_info"),
        (_OPTIMIZE.Brent, "optimize"),
        (_OPTIMIZE.Brent, "get_result"),
    ],
    ids=lambda value: getattr(value, "__name__", value),
)
def test_late_binding_replacement_declines_and_restores(owner, name, monkeypatch):
    assert reference_ready()

    def replacement(*args, **kwargs):
        raise AssertionError("admission must not invoke a replaced solver")

    with monkeypatch.context() as patch:
        patch.setattr(owner, name, replacement)
        assert not reference_ready()
    assert reference_ready()


@pytest.mark.parametrize("change", ["code", "defaults", "keyword_defaults", "keyword_in_place"])
def test_late_function_state_change_declines_and_restores(change, monkeypatch):
    assert reference_ready()
    with monkeypatch.context() as patch:
        if change == "code":

            def replacement(*args, **kwargs):
                raise AssertionError("admission must not invoke replaced code")

            patch.setattr(_OPTIMIZE.bracket, "__code__", replacement.__code__)
        elif change == "defaults":
            patch.setattr(_OPTIMIZE.bracket, "__defaults__", (0.0, 2.0, (), 110.0, 1000))
        elif change == "keyword_defaults":
            patch.setattr(reference.z_at_value, "__kwdefaults__", {"verbose": True})
        else:
            patch.setitem(reference.z_at_value.__kwdefaults__, "verbose", True)
        assert not reference_ready()
    assert reference_ready()


def test_preimport_solver_callback_declines_and_preserves_literal_reference():
    code = textwrap.dedent(
        """
        import json
        import sys
        import warnings

        import astropy.cosmology as reference
        import numpy as np
        import scipy.optimize

        sys.path.insert(0, sys.argv[1])
        calls = []

        def replacement(fun, *args, **kwargs):
            calls.append((kwargs['method'], kwargs['bounds'], kwargs['bracket'],
                          int(kwargs['options']['maxiter']),
                          float(kwargs['options']['xtol'])))
            warnings.warn(f'pre-import solver callback lane {len(calls)}', RuntimeWarning)
            return scipy.optimize.OptimizeResult(
                x=0.5 + len(calls) / 100, fun=fun(0.75), success=True,
                nit=1, nfev=1, message='instrumented solver',
            )

        # The replacement predates every Rastropy import, so saving a current
        # function identity at import would incorrectly trust this callback.
        scipy.optimize.minimize_scalar = replacement
        import rastropy.cosmology as fast
        from rastropy._config import capture_dispatch
        from rastropy.cosmology._brent_reference import reference_ready

        assert not reference_ready()
        target = reference.Planck18.comoving_distance(np.linspace(0.1, 3.8, 32))

        def observe(function):
            calls.clear()
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                result = function(fast.Planck18.comoving_distance, target)
            observed = [(type(item.message).__module__,
                         type(item.message).__qualname__, str(item.message))
                        for item in caught]
            return result, observed, list(calls)

        expected, expected_warnings, expected_calls = observe(reference.z_at_value)
        with capture_dispatch() as audit:
            actual, actual_warnings, actual_calls = observe(fast.z_at_value)
        assert len(expected_calls) == len(actual_calls) == 32
        assert actual_calls == expected_calls
        assert actual_warnings == expected_warnings
        assert len(actual_warnings) == 32
        assert type(actual) is type(expected)
        assert actual.unit is expected.unit
        assert actual.dtype == expected.dtype
        assert actual.shape == expected.shape
        assert actual.strides == expected.strides
        assert actual.flags == expected.flags
        assert actual.value.tobytes() == expected.value.tobytes()
        assert audit[('cosmology.z_at_value', 'astropy', 'outside batched Brent domain')] == 1
        assert not any(operation == 'cosmology.z_at_value' and backend == 'rust'
                       for operation, backend, reason in audit)
        print(json.dumps({
            'ready': reference_ready(), 'reference_calls': len(expected_calls),
            'wrapper_calls': len(actual_calls), 'warnings': len(actual_warnings),
            'fallbacks': audit[('cosmology.z_at_value', 'astropy',
                               'outside batched Brent domain')],
        }))
        """
    )
    environment = dict(os.environ)
    for name in (
        "BLIS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "RAYON_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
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
    assert json.loads(result.stdout) == {
        "ready": False,
        "reference_calls": 32,
        "wrapper_calls": 32,
        "warnings": 32,
        "fallbacks": 1,
    }
