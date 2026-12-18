"""Focused canonical stats import checks for the loaded package."""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import warnings
from pathlib import Path

import astropy.stats as reference
import numpy as np
import pytest
from rastropy_test_identity import (
    INITIAL_NATIVE_SHA256,
    PACKAGE_PARENT,
    PACKAGE_ROOT,
    assert_runtime_identity,
    package_runtime_identity,  # noqa: F401
)

import rastropy.stats as local
from rastropy import capture_dispatch, use_backend
from rastropy.stats import _mad_status174

SOURCE = PACKAGE_ROOT
NATIVE_SHA256 = INITIAL_NATIVE_SHA256
EXPORTS = {
    "sigma_clipping": ("sigma_clip", "sigma_clipped_stats"),
    "funcs": ("median_absolute_deviation", "mad_std", "bootstrap"),
    "biweight": ("biweight_location", "biweight_midvariance", "biweight_scale"),
    "histogram": ("histogram", "calculate_bin_edges"),
}
PRIVATE = {
    "sigma_clipping": "_sigma_clip_fast",
    "funcs": "_check_poisson_conf_inputs",
    "biweight": "_stat_functions",
    "histogram": "_KnuthF",
}


def test_loaded_package_and_native_binary_identity():
    assert_runtime_identity()


@pytest.mark.parametrize("module_name", EXPORTS)
def test_canonical_exports_and_reference_forwarding(module_name):
    module = importlib.import_module("rastropy.stats." + module_name)
    original = importlib.import_module("astropy.stats." + module_name)
    assert module is not original
    assert module.__name__ == "rastropy.stats." + module_name
    assert Path(module.__file__).resolve() == SOURCE / "stats" / (module_name + ".py")
    assert module.__all__ == original.__all__
    assert set(dir(original)) <= set(dir(module))
    for name in EXPORTS[module_name]:
        function = getattr(module, name)
        assert function is getattr(local, name)
        assert function is not getattr(original, name)
        assert function.__module__.startswith("rastropy.stats")
    for name in original.__all__:
        if name not in EXPORTS[module_name]:
            assert getattr(module, name) is getattr(original, name)
    name = PRIVATE[module_name]
    assert getattr(module, name) is getattr(original, name)
    namespace = {}
    exec("from rastropy.stats." + module_name + " import *", namespace)
    assert set(namespace) - {"__builtins__"} == set(module.__all__)
    for name in module.__all__:
        assert namespace[name] is getattr(module, name)


_FRESH_SCRIPT = r"""
import hashlib
import importlib
import json
import sys
from pathlib import Path

source = Path(sys.argv[1])
order = json.loads(sys.argv[2])
reference_first = sys.argv[3] == "reference_first"
exports = json.loads(sys.argv[4])
original_modules = {}
before = {}
original_public = {}
if reference_first:
    reference = importlib.import_module("astropy.stats")
    original_public = {n: getattr(reference, n) for names in exports.values() for n in names}
    for name in ("astropy.stats",) + tuple("astropy.stats." + m for m in exports):
        module = importlib.import_module(name)
        original_modules[name] = module
        before[name] = (dict(module.__dict__), module.__spec__, dict(module.__spec__.__dict__))
for name in order:
    importlib.import_module(name)
import rastropy
import rastropy.stats as stats
import astropy.stats as reference
assert Path(rastropy.__file__).resolve().is_relative_to(source)
assert hashlib.sha256(Path(rastropy._native.__file__).read_bytes()).hexdigest() == sys.argv[5]
for name, names in exports.items():
    module = importlib.import_module("rastropy.stats." + name)
    original = importlib.import_module("astropy.stats." + name)
    assert module is not original
    assert module.__name__ == "rastropy.stats." + name
    for function in names:
        assert getattr(module, function) is getattr(stats, function)
        assert getattr(reference, function).__module__.startswith("astropy.stats")
        assert getattr(stats, function) is not getattr(reference, function)
import rastropy.stats.histogram as dotted_alias
from rastropy.stats import histogram as package_alias
from rastropy.stats.histogram import histogram as function_alias
module_alias = importlib.import_module("rastropy.stats.histogram")
assert dotted_alias is package_alias is function_alias is stats.histogram
assert module_alias.histogram is stats.histogram
assert callable(stats.histogram)
import astropy.stats.histogram as original_dotted
assert original_dotted is reference.histogram
if reference_first:
    assert all(getattr(reference, n) is value for n, value in original_public.items())
    for name, (old_dict, spec, old_spec_dict) in before.items():
        module = original_modules[name]
        assert sys.modules[name] is module
        assert module.__dict__.keys() == old_dict.keys(), name
        assert all(module.__dict__[key] is value for key, value in old_dict.items()), name
        assert module.__spec__ is spec
        assert module.__spec__.__dict__ == old_spec_dict
print("fresh import order and reference metadata passed")
"""


@pytest.mark.parametrize(
    "order,reference_first",
    [
        (["rastropy.stats"], True),
        (["rastropy.stats.sigma_clipping", "rastropy.stats.histogram"], False),
        (["rastropy.stats.funcs", "rastropy.stats.biweight"], True),
        (["rastropy.stats.biweight", "rastropy.stats.sigma_clipping"], False),
        (["rastropy.stats.histogram", "rastropy.stats.funcs"], True),
        (["rastropy.stats.histogram", "rastropy.stats"], False),
    ],
)
def test_fresh_import_orders_and_unchanged_reference_metadata(order, reference_first):
    env = dict(
        os.environ,
        PYTHONPATH=str(PACKAGE_PARENT),
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            _FRESH_SCRIPT,
            str(SOURCE),
            json.dumps(order),
            "reference_first" if reference_first else "rastropy_first",
            json.dumps(EXPORTS),
            NATIVE_SHA256,
        ],
        cwd=PACKAGE_PARENT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "fresh import order and reference metadata passed" in completed.stdout


def _array_state(value):
    if isinstance(value, np.ndarray):
        return (
            type(value),
            value.shape,
            value.dtype.str,
            value.strides,
            value.flags.writeable,
            value.data.tobytes() if isinstance(value, np.ma.MaskedArray) else value.tobytes(),
            np.ma.getmaskarray(value).tobytes() if isinstance(value, np.ma.MaskedArray) else None,
        )
    return type(value), value


def _observe(function, factory):
    args, kwargs = factory()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = function(*args, **kwargs)
            error = None
        except Exception as exc:
            result = None
            error = type(exc), str(exc)
    return (
        result,
        [(type(w.message), str(w.message)) for w in caught],
        error,
        [_array_state(v) for v in args],
    )


def _assert_output_equal(actual, expected):
    assert type(actual) is type(expected)
    if isinstance(actual, tuple):
        assert len(actual) == len(expected)
        for left, right in zip(actual, expected, strict=True):
            _assert_output_equal(left, right)
    elif isinstance(actual, np.ma.MaskedArray):
        assert actual.dtype == expected.dtype
        np.testing.assert_array_equal(actual.data, expected.data)
        np.testing.assert_array_equal(np.ma.getmaskarray(actual), np.ma.getmaskarray(expected))
    elif isinstance(actual, (np.ndarray, np.generic)):
        assert actual.dtype == expected.dtype
        np.testing.assert_array_equal(actual, expected)
    else:
        assert actual == expected


@pytest.mark.parametrize(
    "module_name,name,factory",
    [
        (
            "sigma_clipping",
            "sigma_clip",
            lambda: ((np.array([1.0, np.nan, np.inf, 2.0]),), {"copy": False}),
        ),
        ("sigma_clipping", "sigma_clipped_stats", lambda: ((np.array([1.0, np.nan, 2.0]),), {})),
        ("sigma_clipping", "sigma_clip", lambda: ((np.arange(8.0),), {"axis": 9})),
        ("funcs", "median_absolute_deviation", lambda: ((np.arange(8.0),), {"axis": 9})),
        (
            "funcs",
            "mad_std",
            lambda: ((np.ma.array([1.0, 2.0, 99.0], mask=[False, False, True]),), {}),
        ),
        ("biweight", "biweight_location", lambda: ((np.array([1.0, np.nan, 2.0]),), {})),
        ("biweight", "biweight_midvariance", lambda: ((np.array(["bad", "input"]),), {})),
        ("histogram", "histogram", lambda: ((np.array([1.0, np.nan]),), {})),
        ("histogram", "calculate_bin_edges", lambda: ((np.arange(8.0),), {"bins": "unknown"})),
        (
            "histogram",
            "histogram",
            lambda: ((np.arange(8.0),), {"bins": "blocks", "weights": np.ones(8)}),
        ),
    ],
)
def test_unsupported_outputs_failures_warnings_and_input_state(module_name, name, factory):
    deep = getattr(importlib.import_module("rastropy.stats." + module_name), name)
    original = getattr(importlib.import_module("astropy.stats." + module_name), name)
    actual, observed_warnings, observed_error, input_state = _observe(deep, factory)
    expected, expected_warnings, expected_error, expected_state = _observe(original, factory)
    assert observed_warnings == expected_warnings
    assert observed_error == expected_error
    assert input_state == expected_state
    _assert_output_equal(actual, expected)


@pytest.mark.parametrize(
    "module_name,name",
    [
        ("sigma_clipping", "sigma_clip"),
        ("sigma_clipping", "sigma_clipped_stats"),
        ("funcs", "median_absolute_deviation"),
        ("funcs", "mad_std"),
        ("biweight", "biweight_location"),
        ("biweight", "biweight_midvariance"),
        ("biweight", "biweight_scale"),
    ],
)
def test_small_actual_native_dispatch(module_name, name):
    data = np.linspace(-2.0, 2.0, 1024)
    saved = data.copy()
    function = getattr(importlib.import_module("rastropy.stats." + module_name), name)
    with capture_dispatch() as dispatch:
        actual = function(data)
    expected = getattr(reference, name)(data.copy())
    if name in ("median_absolute_deviation", "mad_std") and not _mad_status174._SOURCE_READY:
        assert dispatch == {("stats." + name, "astropy", "unsupported domain or disabled"): 1}
    else:
        assert dispatch[("stats." + name, "rust", "")] == 1
    np.testing.assert_array_equal(data, saved)
    if isinstance(actual, np.ma.MaskedArray):
        _assert_output_equal(actual, expected)
    else:
        np.testing.assert_allclose(actual, expected, rtol=2e-12, atol=2e-12)


def test_deep_histogram_blocks_reaches_existing_native_dp():
    rng = np.random.default_rng(2026)
    data = np.concatenate([rng.uniform(0.0, 1.0, 32), rng.uniform(5.0, 6.0, 32)])
    module = importlib.import_module("rastropy.stats.histogram")
    with capture_dispatch() as dispatch:
        actual = module.histogram(data, bins="blocks")
    expected = reference.histogram(data.copy(), bins="blocks")
    _assert_output_equal(actual, expected)
    assert dispatch[("stats.bayesian_blocks", "rust", "")] == 1


def test_disabled_backend_and_reference_classes_remain_reference():
    module = importlib.import_module("rastropy.stats.sigma_clipping")
    assert module.SigmaClip is reference.SigmaClip
    assert module.SigmaClippedStats is reference.SigmaClippedStats
    data = np.linspace(-2.0, 2.0, 512)
    with use_backend("astropy"), capture_dispatch() as dispatch:
        actual = module.sigma_clip(data)
    _assert_output_equal(actual, reference.sigma_clip(data.copy()))
    assert not any(key[1] == "rust" for key in dispatch)
    with capture_dispatch() as dispatch:
        module.SigmaClip()(data)
    assert not dispatch


def test_remaining_bayesian_blocks_deep_module_is_reference():
    # Explicit remaining scope boundary: no canonical bayesian_blocks.py shim.
    module = importlib.import_module("rastropy.stats.bayesian_blocks")
    original = importlib.import_module("astropy.stats.bayesian_blocks")
    assert module is original
    assert module.bayesian_blocks is reference.bayesian_blocks
    assert module.bayesian_blocks is not local.bayesian_blocks


def test_parent_reload_keeps_public_and_deep_bindings_coherent():
    importlib.reload(local)
    for module_name, names in EXPORTS.items():
        module = importlib.import_module("rastropy.stats." + module_name)
        for name in names:
            assert getattr(module, name) is getattr(local, name)
    assert callable(local.histogram)
