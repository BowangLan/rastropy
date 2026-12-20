"""Tiny fresh-process import/reload regressions; no installs or native builds."""

import json
import os
import subprocess
import sys

import pytest
from rastropy_test_identity import (
    INITIAL_NATIVE_SHA256,
    PACKAGE_PARENT,
    PACKAGE_ROOT,
    package_runtime_identity,  # noqa: F401
)

NATIVE = INITIAL_NATIVE_SHA256
GROUPS = {
    "stats": {
        "sigma_clipping": ["sigma_clip", "sigma_clipped_stats"],
        "funcs": ["median_absolute_deviation", "mad_std"],
        "biweight": ["biweight_location", "biweight_midvariance", "biweight_scale"],
        "histogram": ["histogram", "calculate_bin_edges"],
    },
    "convolution": {"convolve": ["convolve", "convolve_fft", "interpolate_replace_nans"]},
    "time": {"core": ["Time"]},
    "coordinates": {"sky_coordinate": ["SkyCoord"]},
    "table": {"table": ["Table", "QTable"], "operations": ["hstack", "join", "unique", "vstack"]},
    "wcs": {"wcs": ["WCS"]},
}
SCRIPT = r"""
import hashlib
import importlib
import json
import pickle
import sys
from pathlib import Path

source = Path(sys.argv[1])
namespace = sys.argv[2]
exports = json.loads(sys.argv[3])
reference_parent = importlib.import_module("astropy." + namespace)
reference_modules = {
    leaf: importlib.import_module("astropy." + namespace + "." + leaf)
    for leaf in exports
}
def metadata(module):
    return (module.__name__, module.__package__, module.__file__, module.__loader__,
            module.__spec__, dict(module.__spec__.__dict__))
reference_metadata = {leaf: metadata(module) for leaf, module in reference_modules.items()}
reference_values = {leaf: {name: getattr(module, name) for name in names}
                    for leaf, names in exports.items()
                    for module in [reference_modules[leaf]]}
from astropy.time import Time as ReferenceTime, TimeDelta
from astropy.coordinates import frame_transform_graph
from astropy.coordinates import representation
time_formats = dict(ReferenceTime.FORMATS)
delta_formats = dict(TimeDelta.FORMATS)
representations = dict(representation.REPRESENTATION_CLASSES)
differentials = dict(representation.DIFFERENTIAL_CLASSES)
graph_edges = {(left, right): transform for left, row in frame_transform_graph._graph.items()
               for right, transform in row.items()}

# Ordinary from-parent imports must work before an explicit canonical import.
early = {}
for leaf in exports:
    ns = {}
    exec("from rastropy." + namespace + " import " + leaf + " as early", ns)
    early[leaf] = ns["early"]
import rastropy
parent = importlib.import_module("rastropy." + namespace)
assert Path(rastropy.__file__).resolve().is_relative_to(source)
deep = {leaf: importlib.import_module("rastropy." + namespace + "." + leaf) for leaf in exports}
for leaf, names in exports.items():
    module = deep[leaf]
    assert module.__name__ == "rastropy." + namespace + "." + leaf
    assert Path(module.__file__).resolve() == source / namespace / (leaf + ".py")
    if leaf in names:  # Intentional histogram/convolve module/callable collision.
        assert early[leaf] is getattr(module, leaf) is getattr(parent, leaf)
        ns = {}
        exec("import rastropy." + namespace + "." + leaf + " as dotted", ns)
        assert ns["dotted"] is getattr(parent, leaf)
    else:
        assert early[leaf] is module is getattr(parent, leaf)
    for name in names:
        assert getattr(module, name) is getattr(parent, name)

# Reload only the parent, with the canonical modules already cached.
cached = dict(deep)
importlib.reload(parent)
for leaf, names in exports.items():
    module = deep[leaf]
    assert sys.modules["rastropy." + namespace + "." + leaf] is cached[leaf]
    for name in names:
        assert getattr(module, name) is getattr(parent, name), (namespace, leaf, name)
        pickle.dumps(getattr(module, name))
    if leaf in names:
        assert getattr(parent, leaf) is getattr(module, leaf)
        assert callable(getattr(parent, leaf))
    else:
        assert getattr(parent, leaf) is module
    bindings = {name: getattr(module, name) for name in names}
    assert importlib.reload(module) is module
    assert all(getattr(module, name) is value for name, value in bindings.items())

# Construction through current cached canonical classes remains serializable.
if namespace == "time":
    value = deep["core"].Time("2000-01-01", format="iso")
elif namespace == "coordinates":
    value = deep["sky_coordinate"].SkyCoord([0.0], [0.0], unit="deg")
elif namespace == "table":
    value = deep["table"].Table({"value": [1]})
elif namespace == "wcs":
    value = deep["wcs"].WCS(naxis=2)
else:
    value = None
if value is not None:
    assert type(pickle.loads(pickle.dumps(value))) is type(value)

# Check original metadata, original export classes/functions and scientific
# registries. Existing parent Time YAML representers are a separate0.6 effect.
for leaf, module in reference_modules.items():
    assert metadata(module) == reference_metadata[leaf]
    assert all(getattr(module, name) is value for name, value in reference_values[leaf].items())
assert all(ReferenceTime.FORMATS[name] is value for name, value in time_formats.items())
assert ReferenceTime.FORMATS.keys() == time_formats.keys()
assert all(TimeDelta.FORMATS[name] is value for name, value in delta_formats.items())
assert TimeDelta.FORMATS.keys() == delta_formats.keys()
assert representation.REPRESENTATION_CLASSES == representations
assert representation.DIFFERENTIAL_CLASSES == differentials
assert {(left, right): transform for left, row in frame_transform_graph._graph.items()
        for right, transform in row.items()} == graph_edges

# A stale alias must fail closed before bindings can touch its Astropy object.
if namespace == "stats":
    from rastropy._compat import bind_local_exports
    key = "rastropy.stats.funcs"
    old_module = sys.modules[key]
    original = reference_modules["funcs"]
    before = dict(original.__dict__)
    sys.modules[key] = original
    try:
        try:
            bind_local_exports(parent.__name__, "funcs", ("mad_std",))
        except ImportError as exc:
            assert "non-local module" in str(exc)
        else:
            raise AssertionError("expected non-local-module rejection")
        assert original.__dict__.keys() == before.keys()
        assert all(original.__dict__[name] is value for name, value in before.items())
    finally:
        sys.modules[key] = old_module

from rastropy import _native
assert hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest() == sys.argv[4]
print(json.dumps({"namespace": namespace, "canonical_modules": len(exports),
                  "from_parent": "passed", "parent_reload": "passed",
                  "deep_reload": "passed", "reference_metadata": "unchanged"}))
"""


@pytest.mark.parametrize("namespace", GROUPS)
def test_all_ten_shims_have_coherent_routes_and_reload_bindings(namespace):
    env = dict(
        os.environ,
        PYTHONPATH=str(PACKAGE_PARENT),
        PYTHONDONTWRITEBYTECODE="1",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            SCRIPT,
            str(PACKAGE_ROOT),
            namespace,
            json.dumps(GROUPS[namespace]),
            NATIVE,
        ],
        cwd=PACKAGE_PARENT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    result = json.loads(completed.stdout)
    assert result["canonical_modules"] == len(GROUPS[namespace])
