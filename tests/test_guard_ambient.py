"""Source-staged guard state observations; Root executes on the qualified ABI.

The original strict reducer after-state tests are retained separately.
"""

import ast
import copy
import ctypes
import gc
import types
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest

from rastropy import _native, accelerate_binning_pipeline
from rastropy import _timeseries_scope as p


@pytest.fixture
def runtime():
    if not _native._pnm_state_supported():
        pytest.skip("complete stored state requires the qualified ABI")
    original = _native._pnm_capture_state()
    enabled = gc.isenabled()
    gc.disable()
    libm = ctypes.CDLL("libm.so.6", use_errno=False)
    libc = ctypes.CDLL(None, use_errno=False)
    for name in ("fesetround", "feclearexcept", "feraiseexcept"):
        function = getattr(libm, name)
        function.argtypes, function.restype = [ctypes.c_int], ctypes.c_int
    location = getattr(libc, "__errno_location")
    location.argtypes, location.restype = [], ctypes.POINTER(ctypes.c_int)
    errno = location()
    left = np.array([0.25, 0.75], dtype=np.longdouble)

    def prepare():
        np.add(left, left)
        assert libm.fesetround(0) == 0
        assert libm.feclearexcept(0x3D) == 0
        assert libm.feraiseexcept(0x20) == 0
        errno.contents.value = 33
        state = _native._pnm_capture_state()
        return state

    def seed():
        # Reproduce one genuine nonzero input. Building it afresh involves
        # several ctypes calls during which the host can discard x87 history.
        # Check every byte before the guard as well as after it.
        _native._pnm_restore_state(prepared)
        state = _native._pnm_capture_state()
        assert _native._pnm_state_key(state) == _native._pnm_state_key(prepared)
        assert _native._pnm_state_key(state)[22:26] != bytes(4)
        return state

    try:
        # A context switch during preparation can clear the x87 instruction
        # pointer. Obtain a genuine nonzero fixture before any guard runs.
        # Never repeat the guard, its input validation or its output check.
        for _ in range(8):
            prepared = prepare()
            if _native._pnm_state_key(prepared)[22:26] != bytes(4):
                break
        else:
            pytest.fail("unable to prepare nonzero x87 instruction history")
        yield seed, libm, errno
    finally:
        _native._pnm_restore_state(original)
        if enabled:
            gc.enable()


@contextmanager
def admitted_owner(mode):
    if mode == "pipeline":
        with accelerate_binning_pipeline() as pipeline:
            assert pipeline.installed and pipeline.reduction_owner.installed
            yield pipeline.reduction_owner
        assert pipeline.restored
    else:
        with p.DownsamplingScope(default_mean=mode == "default") as owner:
            assert owner.installed
            yield owner
        assert owner.restored


@pytest.mark.parametrize("mode", ["legacy", "default", "pipeline"])
def test_read_only_guard_restores_complete_nonzero_metadata_and_actual_errno(runtime, mode):
    seed, _, _ = runtime
    assert len(p._EXPECTED_STATE) == 3  # Compatibility with existing consumers.
    with admitted_owner(mode) as owner:
        counts = owner.snapshot()
        for _ in range(24):
            before = seed()
            assert p._EXPECTED_GUARDS(owner) is True
            after = _native._pnm_capture_state()
            assert _native._pnm_state_key(after) == _native._pnm_state_key(before)
        assert owner.snapshot() == counts  # Admission performs no reducer work.


def test_passive_disable_check_retains_ambient_state(runtime, monkeypatch):
    seed, _, _ = runtime
    with admitted_owner("default") as owner:
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
        before = seed()
        assert p._EXPECTED_GUARDS(owner) is False
        after = _native._pnm_capture_state()
        assert _native._pnm_state_key(after) == _native._pnm_state_key(before)


def test_custom_environment_is_declined_without_calling_its_get(monkeypatch):
    calls = []

    class Environment:
        def get(self, *args):
            calls.append(args)
            raise AssertionError("custom environment must not be read")

    with admitted_owner("default") as owner, monkeypatch.context() as changed:
        changed.setattr(p.os, "environ", Environment())
        assert p._EXPECTED_GUARDS(owner) is False
        assert calls == []


def test_environment_method_code_drift_declines_before_execution(monkeypatch):
    def unexpected_getitem(self, key):
        raise AssertionError("changed environment method must not execute")

    with admitted_owner("default") as owner, monkeypatch.context() as changed:
        changed.setattr(p._GUARD_ENV_CLASS.__getitem__, "__code__", unexpected_getitem.__code__)
        assert p._EXPECTED_GUARDS(owner) is False


@pytest.mark.parametrize("kind", ["key", "value", "nonascii_flag"])
def test_exotic_raw_environment_declines_before_lookup_or_decode(monkeypatch, kind):
    calls = []

    class Key:
        def __hash__(self):
            return hash(b"RASTROPY_DISABLE_ACCELERATION")

        def __eq__(self, other):
            calls.append(other)
            return False

    data = dict(p._GUARD_ENV._data)
    if kind == "key":
        data[Key()] = b"ordinary"
    elif kind == "value":
        data[b"UNRELATED_EXOTIC_VALUE"] = object()
    else:
        data[b"RASTROPY_DISABLE_ACCELERATION"] = b"\xff"
    with admitted_owner("default") as owner, monkeypatch.context() as changed:
        changed.setattr(p._GUARD_ENV, "_data", data)
        calls.clear()
        assert p._EXPECTED_GUARDS(owner) is False
        assert calls == []


def test_changed_restore_binding_is_not_called(monkeypatch):
    calls = []

    def unexpected_restore(state):
        calls.append(state)
        raise AssertionError("unauthenticated restoration must not execute")

    with admitted_owner("default") as owner, monkeypatch.context() as changed:
        changed.setattr(_native, "_pnm_restore_state", unexpected_restore)
        assert p._EXPECTED_GUARDS(owner) is False
        assert calls == []


def test_bootstrap_rejects_custom_builtin_module_metadata_without_comparison(monkeypatch):
    calls = []

    class ModuleName(str):
        def __eq__(self, other):
            calls.append(other)
            return True

        def __ne__(self, other):
            calls.append(other)
            return False

    with admitted_owner("default") as owner:
        for function in (p._GUARD_CAPTURE, p._GUARD_RESTORE):
            with monkeypatch.context() as changed:
                changed.setattr(function, "__module__", ModuleName("rastropy._native"))
                assert p._EXPECTED_GUARDS(owner) is False
                assert calls == []


@pytest.mark.parametrize("kind", ["scope", "environment_instance", "data", "flag"])
def test_oversized_private_admission_state_declines_without_public_failure(monkeypatch, kind):
    with admitted_owner("default") as owner, monkeypatch.context() as changed:
        if kind == "scope":
            raw = dict(vars(owner))
            raw.update({f"oversized_{i}": None for i in range(4097)})
            changed.setattr(owner, "__dict__", raw)
        elif kind == "environment_instance":
            raw = dict(vars(p._GUARD_ENV))
            raw.update({f"oversized_{i}": None for i in range(4097)})
            changed.setattr(p._GUARD_ENV, "__dict__", raw)
        elif kind == "data":
            raw = {f"OVERSIZED_{i}".encode("ascii"): b"value" for i in range(4097)}
            changed.setattr(p._GUARD_ENV, "_data", raw)
        else:
            raw = dict(p._GUARD_ENV._data)
            raw[b"RASTROPY_DISABLE_ACCELERATION"] = b"x" * 1025
            changed.setattr(p._GUARD_ENV, "_data", raw)
        assert p._EXPECTED_GUARDS(owner) is False
        assert owner.snapshot()["default_mean_counts"]["accepted"] == 0


def test_guard_implementation_code_drift_cannot_gain_admission(monkeypatch):
    def always_accept(scope, *, entering=False):
        return True

    with admitted_owner("default") as owner, monkeypatch.context() as changed:
        changed.setattr(p._guards_impl, "__code__", always_accept.__code__)
        assert p._EXPECTED_GUARDS(owner) is False


def test_active_pipeline_admits_only_its_actual_aggregate_code(monkeypatch):
    def foreign_aggregate(*args, **kwargs):
        raise AssertionError("foreign aggregate must never execute")

    with accelerate_binning_pipeline() as pipeline:
        owner = pipeline.reduction_owner
        assert p._EXPECTED_GUARDS(owner) is True
        with monkeypatch.context() as changed:
            changed.setattr(p._AGGREGATE, "__code__", foreign_aggregate.__code__)
            assert p._EXPECTED_GUARDS(owner) is False
        assert p._EXPECTED_GUARDS(owner) is True


@pytest.mark.parametrize("restore_failure", [False, True])
def test_exception_cleanup_preserves_guard_error_in_isolated_fault_injection(
    runtime, restore_failure
):
    # This tests cleanup control flow in a separate namespace. It deliberately
    # bypasses authentication there; it does not establish production admission
    # for callbacks or claim that the genuine C ABI has a forced failure mode.
    seed, libm, errno = runtime

    class GuardFailure(Exception):
        pass

    def fail_guard(scope, *, entering=False):
        assert libm.feclearexcept(0x3D) == 0
        errno.contents.value = -7
        raise GuardFailure("guard failure remains primary")

    def fail_restore(state):
        raise RuntimeError("injected restoration failure")

    namespace = dict(vars(p))
    namespace.update(
        _LOCAL_BINDINGS=(),
        _guard_ambient_ready=lambda scope: True,
        _guards_impl=fail_guard,
    )
    # V3 deliberately authenticates genuine builtins before capture. Extract
    # its exact try/finally AST for this cleanup-only witness instead of spoofing
    # builtin authentication to inject a Python restoration failure.
    tree = ast.parse(Path(p.__file__).read_text())
    guard = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_guards"
    )
    cleanup = copy.deepcopy(next(node for node in guard.body if isinstance(node, ast.Try)))
    witness = copy.deepcopy(guard)
    witness.name = "_cleanup_witness"
    witness.body = ast.parse(
        "restore = _TEST_RESTORE\nstate = _TEST_CAPTURE()\nfailed = False\n"
    ).body + [cleanup]
    namespace["_TEST_CAPTURE"] = p._GUARD_CAPTURE
    namespace["_TEST_RESTORE"] = fail_restore if restore_failure else p._GUARD_RESTORE
    exec(
        compile(
            ast.fix_missing_locations(ast.Module(body=[witness], type_ignores=[])),
            "<guard-cleanup-only-witness>",
            "exec",
        ),
        namespace,
    )
    isolated = types.FunctionType(namespace["_cleanup_witness"].__code__, namespace)
    isolated.__kwdefaults__ = dict(p._EXPECTED_GUARDS.__kwdefaults__)
    before = seed()
    failure = None
    try:
        isolated(object())
    except GuardFailure as error:
        failure = error
    after = _native._pnm_capture_state()
    assert type(failure) is GuardFailure and "remains primary" in str(failure)
    if not restore_failure:
        assert _native._pnm_state_key(after) == _native._pnm_state_key(before)
