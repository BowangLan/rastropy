"""Native opaque FENV/real-errno storage and replay under its qualified ABI.

These are finite empirical checks. They do not certify arbitrary signal,
allocator, x87 register-stack, monitoring or trap configurations. Scope-level
original-call comparisons are tested separately from this native primitive.
"""

import ctypes
import gc
import platform
import queue
import struct
import sys
import threading

import erfa
import numpy as np
import pytest

from rastropy import _native

FE_ALL_EXCEPT = 0x3D
FE_INEXACT = 0x20


def dates(n=256):
    return np.full(n, 2461383.0, dtype=np.float64), np.full(n, 0.125, dtype=np.float64)


class RuntimeOps:
    def __init__(self):
        self.libm = ctypes.CDLL("libm.so.6", use_errno=False)
        self.libc = ctypes.CDLL(None, use_errno=False)
        for name in ("feclearexcept", "feraiseexcept", "fesetround"):
            function = getattr(self.libm, name)
            function.argtypes = [ctypes.c_int]
            function.restype = ctypes.c_int
        errno_location = getattr(self.libc, "__errno_location")
        errno_location.argtypes = []
        errno_location.restype = ctypes.POINTER(ctypes.c_int)
        self.errno_pointer = errno_location()

    def arm(self, flags, errno, rounding=0):
        assert self.libm.fesetround(rounding) == 0
        assert self.libm.feclearexcept(FE_ALL_EXCEPT) == 0
        if flags:
            assert self.libm.feraiseexcept(flags) == 0
        self.errno_pointer.contents.value = errno
        return _native._pnm_capture_state()


@pytest.fixture
def runtime():
    # A missing new native helper fails on the old binary rather than skipping.
    if not _native._pnm_state_supported():
        pytest.skip("opaque runtime states unsupported on this native platform")
    initial = _native._pnm_capture_state()
    assert initial is not None
    gc_enabled = gc.isenabled()
    gc.disable()
    try:
        yield RuntimeOps()
    finally:
        if gc_enabled:
            gc.enable()
        # Restoration is deliberately the final native action in cleanup.
        _native._pnm_restore_state(initial)


def key(state):
    return _native._pnm_state_key(state)


def test_qualified_abi_supported_or_explicitly_passive():
    supported = _native._pnm_state_supported()
    assert type(supported) is bool
    if (
        sys.platform == "linux"
        and platform.machine() == "x86_64"
        and platform.libc_ver()[0] == "glibc"
    ):
        assert supported
    if not supported:
        assert _native._pnm_capture_state() is None


def test_opaque_state_has_no_constructor_mutator_or_bytes_restore_path(runtime):
    state = runtime.arm(0, 73)
    assert state is not None
    assert not hasattr(_native, "_PnmRuntimeState")
    state_type = type(state)
    with pytest.raises(TypeError):
        state_type()
    with pytest.raises(TypeError):
        object.__new__(state_type)
    with pytest.raises(TypeError):
        type("ForgedState", (state_type,), {})
    with pytest.raises(AttributeError):
        state.environment = bytes(32)
    with pytest.raises(TypeError):
        _native._pnm_restore_state(bytes(46))
    with pytest.raises(TypeError):
        _native._pnm_state_key({"environment": bytes(32), "errno": 73})


@pytest.mark.parametrize("flags,errno", [(0, 0), (FE_INEXACT, 33), (0x05, -123456)])
def test_capture_and_key_preserve_full_entry_image_and_actual_errno(runtime, flags, errno):
    before = runtime.arm(flags, errno)
    serialized = key(before)
    assert type(serialized) is bytes and serialized.startswith(b"PNM-FENV1\0")
    assert len(serialized) == 46
    assert struct.unpack("=i", serialized[-4:])[0] == errno
    _native._pnm_restore_state(before)
    for _ in range(12):
        captured = _native._pnm_capture_state()
        assert key(captured) == serialized
        assert _native._pnm_state_supported()
        assert key(_native._pnm_capture_state()) == serialized
    # `use_errno=False` above addresses libc's actual thread-local value, not
    # ctypes' independently maintained private error-number copy.
    assert runtime.errno_pointer.contents.value == errno


def test_full_fenv_flags_rounding_and_errno_make_distinct_keys(runtime):
    initial = runtime.arm(0, 0)
    cases = []
    for flags, errno, rounding in [
        (0, 0, 0),
        (FE_INEXACT, 0, 0),
        (0, 33, 0),
        (0, 0, 0x400),
        (0, 0, 0xC00),
    ]:
        _native._pnm_restore_state(initial)
        cases.append(key(runtime.arm(flags, errno, rounding)))
    assert len(set(cases)) == len(cases)


@pytest.mark.parametrize(
    "flags,errno,rounding", [(0, 0, 0), (FE_INEXACT, 33, 0), (0x05, 34, 0), (0, -111, 0x400)]
)
def test_learned_original_matrix_and_complete_after_state_replay(runtime, flags, errno, rounding):
    a, b = dates()
    values = _native.Pnm06aCache()
    before = runtime.arm(flags, errno, rounding)
    assert values.probe_state(a, b, before) == (True, None)
    _native._pnm_restore_state(before)
    original = erfa.pnm06a(a, b)
    after = _native._pnm_capture_state()
    after_key = key(after)
    original_bytes = original.tobytes()
    assert values.store_state(a, b, before, after, original.view(np.uint8).reshape(-1))

    # Re-enter the exact saved before-state, then capture it afresh; neither
    # sticky flags nor errno are normalized to a preferred initial setting.
    _native._pnm_restore_state(before)
    fresh_before = _native._pnm_capture_state()
    assert key(fresh_before) == key(before)
    eligible, hit = values.probe_state(a, b, fresh_before)
    assert eligible and hit is not None
    payload, learned_after = hit
    copied = np.array(np.frombuffer(payload, dtype=np.float64).reshape(a.size, 3, 3), copy=True)
    assert copied.tobytes() == original_bytes
    assert copied.flags.owndata and copied.base is None
    assert not np.shares_memory(copied, original)
    # Output reconstruction must finish before the caller replays after-state.
    _native._pnm_restore_state(learned_after)
    observed_after = _native._pnm_capture_state()
    assert key(observed_after) == after_key
    assert (
        struct.unpack("=i", key(observed_after)[-4:])[0] == struct.unpack("=i", after_key[-4:])[0]
    )


def test_raw_and_stateful_namespaces_cannot_poison_one_another(runtime):
    a, b = dates(3)
    values = _native.Pnm06aCache()
    before = runtime.arm(0, 0)
    raw_bytes = np.full(a.size * 72, 17, dtype=np.uint8)
    state_bytes = np.full(a.size * 72, 91, dtype=np.uint8)
    assert values.store(a, b, raw_bytes)
    assert values.probe_state(a, b, before) == (True, None)
    assert values.store_state(a, b, before, before, state_bytes)
    assert values.probe(a, b)[1] == raw_bytes.tobytes()
    assert values.probe_state(a, b, before)[1][0] == state_bytes.tobytes()
    stats = values.stats()
    assert stats["entries"] == 2
    assert stats["payload_bytes"] >= 2 * a.size * 88 + 84
    assert stats["accounted_bytes"] <= stats["max_bytes"]
    assert stats["entry_capacity_bytes"] == 16 * 80


def test_stateful_oversize_and_malformed_output_preserve_existing_entries(runtime):
    a, b = dates(3)
    large = dates(4320)
    before = runtime.arm(0, 12)
    values = _native.Pnm06aCache(max_bytes=32768)
    payload = np.full(a.size * 72, 19, dtype=np.uint8)
    assert values.store_state(a, b, before, before, payload)
    previous = values.stats()
    assert not values.store_state(*large, before, before, np.zeros(4320 * 72, dtype=np.uint8))
    assert values.stats() == previous
    with pytest.raises(ValueError, match="n\\*72"):
        values.store_state(a, b, before, before, payload[:-1])
    assert values.stats() == previous
    assert values.probe_state(a, b, before)[1][0] == payload.tobytes()


def test_foreign_thread_state_and_cache_ownership_are_rejected(runtime):
    a, b = dates(3)
    before = runtime.arm(0, 23)
    payload = np.full(a.size * 72, 19, dtype=np.uint8)
    values = _native.Pnm06aCache()
    assert values.store_state(a, b, before, before, payload)
    result = queue.Queue()

    def worker():
        foreign = _native._pnm_capture_state()
        operations = [
            lambda: _native._pnm_restore_state(before),
            lambda: _native._pnm_state_key(before),
            lambda: values.probe_state(a, b, before),
            lambda: values.store_state(a, b, before, before, payload),
            lambda: values.probe_state(a, b, foreign),
            lambda: values.store_state(a, b, foreign, foreign, payload),
        ]
        errors = []
        for operation in operations:
            try:
                operation()
            except Exception as error:
                errors.append((type(error).__name__, str(error)))
            else:
                errors.append(None)
        result.put(errors)

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    errors = result.get_nowait()
    assert len(errors) == 6
    assert all(kind == "ValueError" and "another thread" in message for kind, message in errors)
    assert values.probe_state(a, b, before)[1][0] == payload.tobytes()
