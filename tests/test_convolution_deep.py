"""Import order and routing checks against the unchanged release kernel."""

import importlib
import json
import os
import pickle
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest
from rastropy_test_identity import (
    INITIAL_NATIVE_SHA256,
    PACKAGE_PARENT,
    PACKAGE_ROOT,
    package_runtime_identity,  # noqa: F401
)

SOURCE = PACKAGE_ROOT


def isolated(source):
    suffix = f"""
import hashlib as _identity_hashlib
from pathlib import Path as _identity_Path
import rastropy as _identity_rastropy
from rastropy import _native as _identity_native
_identity_root = _identity_Path({str(PACKAGE_ROOT)!r})
assert _identity_Path(_identity_rastropy.__file__).resolve().parent == _identity_root
assert _identity_Path(_identity_native.__file__).resolve().is_relative_to(_identity_root)
_identity_sha = _identity_hashlib.sha256(
    _identity_Path(_identity_native.__file__).read_bytes()).hexdigest()
assert _identity_sha == {INITIAL_NATIVE_SHA256!r}
"""
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(source) + suffix],
        capture_output=True,
        text=True,
        timeout=30,
        env={
            **os.environ,
            "PYTHONPATH": str(PACKAGE_PARENT),
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
        },
        cwd=PACKAGE_PARENT,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout) if result.stdout else None


@pytest.mark.parametrize("order", ["astropy", "rastropy", "deep", "from"])
def test_fresh_import_orders_preserve_parent_callable_and_reference_metadata(order):
    isolated(f"""
        import importlib
        import inspect
        import pathlib
        import sys
        import astropy.convolution as reference
        original = importlib.import_module('astropy.convolution.convolve')
        metadata = (original.__spec__, original.__loader__, original.__package__, original.__name__)
        convolve, convolve_fft = reference.convolve, reference.convolve_fft
        order = {order!r}
        if order == 'rastropy':
            import rastropy
        elif order == 'deep':
            importlib.import_module('rastropy.convolution.convolve')
        elif order == 'from':
            from rastropy.convolution.convolve import convolve as initial
        import rastropy.convolution as parent
        deep = importlib.import_module('rastropy.convolution.convolve')
        package_root = pathlib.Path({str(SOURCE)!r})
        assert pathlib.Path(parent.__file__).resolve() == package_root / 'convolution/__init__.py'
        assert pathlib.Path(deep.__file__).resolve() == package_root / 'convolution/convolve.py'
        assert callable(parent.convolve)
        assert deep is not original
        assert deep.convolve is parent.convolve
        assert deep.convolve.__name__ == 'convolve'
        assert inspect.signature(deep.convolve) == inspect.signature(convolve)
        assert deep.convolve_fft is parent.convolve_fft is convolve_fft
        assert reference.convolve is convolve
        assert reference.convolve_fft is convolve_fft
        assert sys.modules['astropy.convolution.convolve'] is original
        after = (original.__spec__, original.__loader__, original.__package__, original.__name__)
        assert after == metadata
        exports = getattr(original, '__all__', [n for n in dir(original) if not n.startswith('_')])
        assert deep.__all__ == exports
        assert set(dir(original)) <= set(dir(deep))
        for name in exports:
            if name == 'interpolate_replace_nans':
                assert deep.interpolate_replace_nans is parent.interpolate_replace_nans
                assert inspect.signature(parent.interpolate_replace_nans) == inspect.signature(
                    original.interpolate_replace_nans)
            elif name != 'convolve':
                assert getattr(deep, name) is getattr(original, name), name
        import rastropy.convolution.convolve as qualified_binding
        assert qualified_binding is parent.convolve
        importlib.reload(deep)
        importlib.reload(parent)
        assert callable(parent.convolve) and parent.convolve is deep.convolve
        assert reference.convolve is convolve
    """)


def test_canonical_deep_convolution_uses_existing_native_object_and_contract():
    import rastropy.convolution as parent
    from rastropy import capture_dispatch

    deep = importlib.import_module("rastropy.convolution.convolve")
    assert Path(parent.__file__).resolve() == SOURCE / "convolution/__init__.py"
    assert Path(deep.__file__).resolve() == SOURCE / "convolution/convolve.py"
    values = np.random.default_rng(42).normal(size=(64, 64))
    original = values.copy()
    kernel = np.ones((25, 25), dtype=np.float64)
    with capture_dispatch() as routes:
        actual = deep.convolve(values, kernel)
    expected = parent.convolve(values, kernel)
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(values, original)
    assert actual.dtype == values.dtype
    assert not np.shares_memory(actual, values)
    assert any(backend == "rust" for _, backend, _ in routes)
    assert pickle.loads(pickle.dumps(deep.convolve)) is parent.convolve


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "kernel_only",
        "array_only",
        "unknown",
        "duplicate",
        "too_many",
        "unknown_without_array",
        "boundary",
        "dimension",
    ],
)
def test_deep_fallback_preserves_specified_reference_failures(case):
    import astropy.convolution as reference

    from rastropy import capture_dispatch

    deep = importlib.import_module("rastropy.convolution.convolve")
    arguments = {
        "missing": ((), {}),
        "kernel_only": ((), {"kernel": np.ones(3)}),
        "array_only": ((np.ones(3),), {}),
        "unknown": ((np.ones(3), np.ones(3)), {"unexpected": True}),
        "duplicate": ((np.ones(3), np.ones(3)), {"array": np.ones(3)}),
        "too_many": ((np.ones(3), np.ones(3), "fill", 0.0, "fill", True, None, False, 1e-8, 9), {}),
        "unknown_without_array": ((), {"unexpected": True}),
        "boundary": ((np.ones((3, 3)), np.ones((3, 3))), {"boundary": "invalid"}),
        "dimension": ((np.ones((3, 3)), np.ones(3)), {}),
    }
    args, kwargs = arguments[case]

    def failure(function):
        try:
            function(*args, **kwargs)
        except Exception as error:
            return type(error), str(error)
        raise AssertionError("fixture must raise")

    expected = failure(reference.convolve)
    with capture_dispatch():
        actual = failure(deep.convolve)
    assert actual == expected
