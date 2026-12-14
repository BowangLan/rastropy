"""Actual unsupported-runtime refusal and labelled supported-host guard controls.

Fresh normal -I subprocesses use the installed package. No interpreter or module
version is forged. An injected predicate-false case is a unit control only and
does not count as actual 3.11/3.13/nonpoint validation.
"""

import json
import subprocess
import sys

from rastropy_cosmology_test_runtime import RUNTIME, SCOPE_RUNTIME_SUPPORTED, declared_scope_runtime

SCRIPT = r"""
import inspect
import json
import platform
import sys
from importlib.metadata import version
import astropy.cosmology as reference
from astropy.cosmology._src.core import _COSMOLOGY_CLASSES

info = dict(implementation=platform.python_implementation(),
            python_minor=list(sys.version_info[:2]), python_version=platform.python_version(),
            platform=sys.platform,
            versions={name:version(name) for name in ('astropy','numpy','scipy')})
supported = (info['implementation']=='CPython' and info['python_minor']==[3,12]
             and info['platform'].startswith('linux')
             and info['versions']==dict(astropy='7.2.4',numpy='2.5.5',scipy='1.18.1'))
mode = sys.argv[1]
assert mode in ('actual_unsupported', 'injected_false_control')
assert supported == (mode == 'injected_false_control')
cls = reference.FlatLambdaCDM
names = ('_integral_comoving_distance_z1z2','_integral_lookback_time','_integral_age')
before = {name:(name in vars(cls),inspect.getattr_static(cls,name)) for name in names}
public_names = ('age','lookback_time','comoving_distance')
public = {name:inspect.getattr_static(cls,name) for name in public_names}
registry = dict(_COSMOLOGY_CLASSES)
from rastropy import accelerate_cosmology

scope = None
module = predicate = None
stage = error_type = error_message = None
try:
    if mode == 'injected_false_control':
        from rastropy import _cosmology_scope as module
        predicate = module._runtime_supported
        module._runtime_supported = lambda: False
    try:
        scope = accelerate_cosmology()
    except ImportError as error:
        # Some nonpoint7.2 installations may lack an optional private helper.
        # This is a construction-import refusal, NOT a tested entry fence.
        assert mode == 'actual_unsupported'
        assert (error.name or '').startswith('astropy.cosmology._src')
        stage = 'unsupported_private_Astropy_construction_import'
        error_type, error_message = type(error).__name__, str(error)
    else:
        try:
            scope.__enter__()
        except RuntimeError as error:
            assert 'requires audited CPython3.12/Astropy7.2.4 runtime' in str(error)
            stage = 'entry_runtime_refusal'
            error_type, error_message = type(error).__name__, str(error)
        else:
            scope.__exit__(None,None,None)
            raise AssertionError('unsupported admission unexpectedly succeeded')
finally:
    if predicate is not None:
        module._runtime_supported = predicate

assert stage is not None
assert cls is reference.FlatLambdaCDM
assert before == {name:(name in vars(cls),inspect.getattr_static(cls,name)) for name in names}
assert public == {name:inspect.getattr_static(cls,name) for name in public}
assert registry == _COSMOLOGY_CLASSES
if scope is not None:
    assert not scope.active and not scope.entered and not scope.installed
    assert scope.owner is None and scope.token is None
print(json.dumps(dict(mode=mode,actual_runtime=info,actual_runtime_supported=supported,
    refusal_stage=stage,error_type=error_type,error_message=error_message,
    original_class_and_bindings_unchanged=True,registry_unchanged=True,
    actual_unsupported_validation=(mode=='actual_unsupported'),
    synthetic_admission_control=(mode=='injected_false_control'),versions_modified=False)))
"""


def run_refusal(mode):
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", SCRIPT, mode], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    record = json.loads(result.stdout)
    assert record["actual_runtime"] == {**RUNTIME, "python_minor": list(RUNTIME["python_minor"])}
    assert record["versions_modified"] is False
    assert record["original_class_and_bindings_unchanged"] and record["registry_unchanged"]
    print(json.dumps({"original_cosmology_runtime_refusal": record}, sort_keys=True))
    return record


def test_gate_uses_actual_host_metadata_and_never_implementation_success_or_failure():
    assert SCOPE_RUNTIME_SUPPORTED == declared_scope_runtime(RUNTIME)
    assert set(RUNTIME["versions"]) == {"astropy", "numpy", "scipy"}
    assert tuple(RUNTIME["python_minor"]) == tuple(sys.version_info[:2])


def test_actual_unsupported_refusal_or_labelled_supported_host_control_in_fresh_process():
    mode = "injected_false_control" if SCOPE_RUNTIME_SUPPORTED else "actual_unsupported"
    record = run_refusal(mode)
    assert record["synthetic_admission_control"] is SCOPE_RUNTIME_SUPPORTED
    assert record["actual_unsupported_validation"] is not SCOPE_RUNTIME_SUPPORTED
    assert record["actual_runtime_supported"] is SCOPE_RUNTIME_SUPPORTED
    if SCOPE_RUNTIME_SUPPORTED:
        assert record["refusal_stage"] == "entry_runtime_refusal"
