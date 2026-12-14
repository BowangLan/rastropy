"""Exact matrix/reuse/lifecycle checks; no whole-state or speed claim."""

import cProfile
import ctypes
import gc
import importlib
import struct
import subprocess
import sys
import threading
import types
import warnings
from contextvars import copy_context

import astropy
import erfa
import numpy as np
import pytest

import rastropy._precession_nutation as p
from rastropy import reuse_ephemerides, use_backend

ORIGINAL = erfa.core.pnm06a
EPV = erfa.core.epv00
NATIVE = pytest.mark.skipif(not p._runtime_supported(), reason="exact PNM native runtime required")


def dates(n=3):
    return np.full(n, 2457577.0), np.linspace(-0.3, 0.3, n)


def same(actual, reference):
    assert type(actual) is type(reference) is np.ndarray
    assert actual.dtype is reference.dtype
    assert actual.shape == reference.shape and actual.strides == reference.strides
    assert actual.flags == reference.flags
    assert actual.base is reference.base is None
    assert actual.tobytes() == reference.tobytes()


def capture(function, *args, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = function(*args, **kwargs)
            failure = None
        except Exception as error:
            result, failure = None, (type(error), str(error))
    return result, failure, [(type(w.message), str(w.message)) for w in caught]


def child(source):
    result = subprocess.run([sys.executable, "-B", "-c", source], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def from_state(state, function, *args, **kwargs):
    """Matched fixture input state; no helper work after the explicit restore."""
    p._RESTORE_STATE(state)
    return function(*args, **kwargs)


def state_key(state):
    return p._STATE_KEY(state)


def test_expected_new_native_symbol_is_not_replaced_with_silent_test_skip():
    assert p._CACHE is not None
    assert p._CACHE.__module__ == "rastropy._native" and p._CACHE.__name__ == "Pnm06aCache"
    assert p._STATE_EXPORTS_OK
    assert type(p._PROBE_STATE) is type(p._PROBE)
    assert type(p._STORE_STATE) is type(p._STORE)


def test_declared_reference_runtime_requires_genuine_native_admission():
    if (
        sys.version_info[:2] == (3, 12)
        and sys.platform == "linux"
        and astropy.__version__ == "7.2.4"
        and np.__version__ == "2.5.5"
        and erfa.__version__ == "2.0.1.5"
        and p._STATE_EXPORTS_OK
        and p._STATE_SUPPORTED()
    ):
        assert p._runtime_supported() and p._SOURCE_OK and p._RAW_OK and p._NATIVE_OK


@NATIVE
@pytest.mark.parametrize("n", [3, 100, 256, 4320])
def test_miss_hit_exact_owned_matrices_and_input_state(n):
    a, b = dates(n)
    a.flags.writeable = b.flags.writeable = False
    flags = ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
    before = (
        a.tobytes(),
        b.tobytes(),
        tuple(a.flags[x] for x in flags),
        tuple(b.flags[x] for x in flags),
    )
    reference = ORIGINAL(a, b)
    state = p._CAPTURE_STATE()
    scope = p.reuse_precession_nutation()
    with scope:
        first = from_state(state, erfa.pnm06a, a, b)
        second = from_state(state, erfa.pnm06a, a.copy(), b.copy())
        same(first, reference)
        same(second, reference)
        assert not np.shares_memory(first, second)
        first[0, 0, 0] = 99.0
        same(from_state(state, erfa.pnm06a, a, b), reference)
        assert scope.counts == {"misses": 1, "stores": 1, "hits": 2}
        assert scope.cache.stats()["accounted_bytes"] <= 64 * 2**20
    assert erfa.pnm06a is ORIGINAL and scope.restored and not scope.active
    assert scope.cache.stats()["entries"] == scope.cache.stats()["payload_bytes"] == 0
    assert before == (
        a.tobytes(),
        b.tobytes(),
        tuple(a.flags[x] for x in flags),
        tuple(b.flags[x] for x in flags),
    )
    assert scope.snapshot()["FENV_errno_and_hidden_state_equivalence_proven"] is False


@NATIVE
@pytest.mark.parametrize(
    "case",
    [
        "scalar",
        "zero_dim",
        "one",
        "two_dim",
        "broadcast",
        "strided",
        "unaligned",
        "float32",
        "big_endian",
        "metadata",
        "subclass",
        "date_low",
        "date_high",
        "fraction",
        "infinity",
    ],
)
def test_unsupported_array_date_domains_delegate_literal_results_or_failures(case):
    a, b = dates()
    if case == "scalar":
        a, b = 2457577.0, 0.1
    elif case == "zero_dim":
        a, b = np.array(2457577.0), np.array(0.1)
    elif case == "one":
        a, b = dates(1)
    elif case == "two_dim":
        a, b = a[None, :], b[None, :]
    elif case == "broadcast":
        b = b[:1]
    elif case == "strided":
        a, b = dates(6)
        a, b = a[::2], b[::2]
    elif case == "unaligned":
        a = np.ndarray((3,), dtype="float64", buffer=bytearray(25), offset=1)
        a[:] = 2457577.0
    elif case == "float32":
        a, b = a.astype("float32"), b.astype("float32")
    elif case == "big_endian":
        a, b = a.astype(">f8"), b.astype(">f8")
    elif case == "metadata":
        a = a.view(np.dtype("float64", metadata={"test": 1}))
    elif case == "subclass":

        class Custom(np.ndarray):
            pass

        a = a.view(Custom)
    elif case == "date_low":
        a[0] = 2415020.0
    elif case == "date_high":
        a[0] = 2488070.0
    elif case == "fraction":
        b[0] = np.nextafter(0.5, np.inf)
    elif case == "infinity":
        b[0] = np.inf
    expected = capture(ORIGINAL, a, b)
    with p.reuse_precession_nutation() as scope:
        actual = capture(erfa.pnm06a, a, b)
        assert not scope.counts
        assert sum(scope.fallbacks.values()) == 1
    assert actual[1:] == expected[1:]
    if expected[1] is None:
        assert type(actual[0]) is type(expected[0])
        assert actual[0].dtype == expected[0].dtype and actual[0].shape == expected[0].shape
        assert actual[0].tobytes() == expected[0].tobytes()


@NATIVE
def test_keywords_and_bad_signature_errors_retain_original_text():
    a, b = dates()
    for args, kwargs in [((), {"date1": a, "date2": b}), ((a,), {}), ((a, b, 1), {})]:
        expected = capture(ORIGINAL, *args, **kwargs)
        with p.reuse_precession_nutation() as scope:
            actual = capture(erfa.pnm06a, *args, **kwargs)
            assert scope.fallbacks == {"signature": 1} and not scope.counts
        assert actual[1:] == expected[1:]
        if expected[1] is None:
            same(actual[0], expected[0])


@NATIVE
def test_reference_backend_and_environment_disable_are_passive(monkeypatch):
    a, b = dates()
    for context in (use_backend("astropy"), monkeypatch.context()):
        with context as manager:
            if hasattr(manager, "setenv"):
                manager.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            with p.reuse_precession_nutation() as scope:
                assert not scope.installed and erfa.pnm06a is ORIGINAL
                same(erfa.pnm06a(a, b), ORIGINAL(a, b))
                assert not scope.counts and not scope.fallbacks


@NATIVE
def test_hot_scope_observes_backend_error_policy_and_resumes():
    a, b = dates()
    reference = ORIGINAL(a, b)
    state = p._CAPTURE_STATE()
    with p.reuse_precession_nutation() as scope:
        from_state(state, erfa.pnm06a, a, b)
        with use_backend("astropy"):
            same(from_state(state, erfa.pnm06a, a, b), reference)
        with np.errstate(invalid="raise"):
            same(from_state(state, erfa.pnm06a, a, b), reference)
        same(from_state(state, erfa.pnm06a, a, b), reference)
        assert scope.counts == {"misses": 1, "stores": 1, "hits": 1}
        assert scope.fallbacks == {"global_policy_or_binding": 2}


@NATIVE
@pytest.mark.parametrize("name", ["array", "frombuffer"])
def test_changed_numpy_copy_helpers_are_never_called_on_hot_hit(monkeypatch, name):
    a, b = dates()
    reference = ORIGINAL(a, b)
    state = p._CAPTURE_STATE()
    called = []

    def bad(*args, **kwargs):
        called.append(1)
        raise AssertionError("replaced helper must not run")

    with p.reuse_precession_nutation() as scope:
        from_state(state, erfa.pnm06a, a, b)
        with monkeypatch.context() as patch:
            patch.setattr(np, name, bad)
            same(from_state(state, erfa.pnm06a, a, b), reference)
        assert not called and scope.counts.get("hits", 0) == 0


@NATIVE
def test_changed_original_ufunc_uses_literal_current_callback_once(monkeypatch):
    a, b = dates()
    calls = []
    raw = erfa.core.ufunc.pnm06a

    def observed(*args, **kwargs):
        calls.append(1)
        return raw(*args, **kwargs)

    with p.reuse_precession_nutation() as scope:
        erfa.pnm06a(a, b)
        with monkeypatch.context() as patch:
            patch.setattr(erfa.core.ufunc, "pnm06a", observed)
            actual = erfa.pnm06a(a, b)
        assert calls == [1] and scope.counts.get("hits", 0) == 0
        same(actual, ORIGINAL(a, b))


@NATIVE
def test_cprofile_preserves_one_original_call_and_does_not_use_hit():
    a, b = dates()
    with p.reuse_precession_nutation() as scope:
        erfa.pnm06a(a, b)
        profiler = cProfile.Profile()
        actual = profiler.runcall(erfa.pnm06a, a, b)
        same(actual, ORIGINAL(a, b))
        assert (
            sum(row.callcount for row in profiler.getstats() if row.code is ORIGINAL.__code__) == 1
        )
        assert scope.counts.get("hits", 0) == 0


@NATIVE
def test_new_wrapper_orphan_local_events_decline_beyond_epv_fixed_roots():
    a, b = dates()
    monitor, tool = sys.monitoring, 3
    assert monitor.get_tool(tool) is None
    state = p._CAPTURE_STATE()
    with p.reuse_precession_nutation() as scope:
        from_state(state, erfa.pnm06a, a, b)
        code = scope.wrapped.__code__
        assert code in p._LOCAL_CODES and code not in p._epv._LOCAL_CODES
        monitor.use_tool_id(tool, "PNM-local-test")
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        monitor.free_tool_id(tool)
        try:
            assert p._epv._python_runtime_quiet()
            assert not p._guards()
            same(from_state(state, erfa.pnm06a, a, b), ORIGINAL(a, b))
            assert scope.counts.get("hits", 0) == 0
        finally:
            monitor.use_tool_id(tool, "PNM-local-cleanup")
            monitor.set_local_events(tool, code, 0)
            monitor.set_events(tool, 0)
            monitor.free_tool_id(tool)
        same(from_state(state, erfa.pnm06a, a, b), ORIGINAL(a, b))
        assert scope.counts["hits"] == 1


@NATIVE
@pytest.mark.parametrize("epv_first", [False, True])
def test_composed_scopes_keep_independent_owners_counters_budgets_and_slots(epv_first):
    a, b = dates()
    state = p._CAPTURE_STATE()
    epv, pnm = reuse_ephemerides(), p.reuse_precession_nutation()
    first, second = (epv, pnm) if epv_first else (pnm, epv)
    with first:
        with second:
            for _ in range(2):
                erfa.epv00(a, b)
                from_state(state, erfa.pnm06a, a, b)
            assert epv.counts == pnm.counts == {"misses": 1, "stores": 1, "hits": 1}
            assert epv.cache is not pnm.cache
            assert epv.cache.stats()["max_bytes"] == pnm.cache.stats()["max_bytes"] == 64 * 2**20
        assert (erfa.epv00 is EPV) == (second is epv)
        assert (erfa.pnm06a is ORIGINAL) == (second is pnm)
    assert epv.restored and pnm.restored and erfa.epv00 is EPV and erfa.pnm06a is ORIGINAL


@NATIVE
def test_nested_reused_foreign_context_and_body_error_cleanup():
    scope = p.reuse_precession_nutation()
    with scope:
        with pytest.raises(p.ScopeError, match="nested"):
            p.reuse_precession_nutation().__enter__()
        with pytest.raises(p.ScopeError, match="owning Context"):
            copy_context().run(scope.__exit__, None, None, None)
        assert scope.active and erfa.pnm06a is scope.wrapped
    with pytest.raises(p.ScopeError, match="reused"):
        scope.__enter__()
    error = RuntimeError("body-original-error")
    with pytest.raises(RuntimeError) as caught:
        with p.reuse_precession_nutation() as failed:
            erfa.pnm06a(*dates())
            raise error
    assert caught.value is error and failed.restored and erfa.pnm06a is ORIGINAL
    assert failed.cache.stats()["payload_bytes"] == 0


def test_non_main_thread_entry_refuses_before_binding_change():
    failures = []
    scope = p.reuse_precession_nutation()

    def enter():
        try:
            scope.__enter__()
        except Exception as error:
            failures.append(error)

    thread = threading.Thread(target=enter)
    thread.start()
    thread.join()
    assert len(failures) == 1 and isinstance(failures[0], p.ScopeError)
    assert erfa.pnm06a is ORIGINAL and not scope.active


@NATIVE
def test_entry_failure_after_assignment_rolls_back_only_owned_PNM_slot():
    original_class = erfa.__class__

    class Failing(types.ModuleType):
        def __setattr__(self, name, value):
            super().__setattr__(name, value)
            if name == "pnm06a" and value is not ORIGINAL:
                raise RuntimeError("entry assignment interrupted")

    scope = p.reuse_precession_nutation()
    erfa.__class__ = Failing
    try:
        with pytest.raises(RuntimeError, match="entry assignment interrupted"):
            scope.__enter__()
    finally:
        erfa.__class__ = original_class
    assert erfa.pnm06a is ORIGINAL and erfa.epv00 is EPV and p._ACTIVE is None
    assert not scope.active and not scope.entered and not scope.installed


@pytest.mark.parametrize(
    "options",
    [
        {"max_bytes": True},
        {"max_bytes": 32767},
        {"max_entries": False},
        {"max_entries": 0},
        {"max_entries": 33},
    ],
)
def test_invalid_budget_before_global_binding_mutation(options):
    with pytest.raises(ValueError, match="bounded"):
        p.reuse_precession_nutation(**options)
    assert erfa.pnm06a is ORIGINAL


def test_reload_refuses_before_owner_state_reset():
    with p.reuse_precession_nutation() as scope:
        with pytest.raises(RuntimeError, match="cannot be reloaded"):
            importlib.reload(p)
        assert scope.active
    assert scope.restored and erfa.pnm06a is ORIGINAL


def test_missing_native_class_is_passive_and_keeps_original_calls():
    child("""
import erfa, numpy as np
from rastropy import _native
if hasattr(_native, 'Pnm06aCache'):
    del _native.Pnm06aCache
from rastropy import _precession_nutation as p
assert not p._runtime_supported()
with p.reuse_precession_nutation() as scope:
    assert scope.cache is None and not scope.installed
    assert erfa.pnm06a is erfa.core.pnm06a
    result=erfa.pnm06a(np.full(3,2457577.),np.zeros(3))
assert result.shape==(3,3,3) and scope.restored
assert scope.snapshot()['cache']['native_available'] is False
""")


def test_python_class_masquerading_as_native_never_runs_constructor():
    child("""
import erfa
from rastropy import _native
calls=[]
class Pnm06aCache:
    __module__='rastropy._native'
    def __init__(self,*args):calls.append('constructor')
    def probe(self,*args):raise AssertionError('fake native method')
    store=clear=stats=probe
_native.Pnm06aCache=Pnm06aCache
from rastropy import _precession_nutation as p
assert not p._NATIVE_OK and not p._runtime_supported()
with p.reuse_precession_nutation() as scope:
    assert scope.cache is None and not scope.installed
    assert erfa.pnm06a is erfa.core.pnm06a
assert not calls
""")


@NATIVE
def test_changed_native_constructor_is_rejected_before_invocation():
    child("""
import erfa
from rastropy import _precession_nutation as p
assert p._runtime_supported()
calls=[]
def changed(cls,*args,**kwargs):
    calls.append('constructor')
    raise AssertionError('changed constructor must not execute')
p._CACHE.__new__=changed
assert not p._runtime_supported()
with p.reuse_precession_nutation() as scope:
    assert scope.cache is None and not scope.installed
    assert erfa.pnm06a is erfa.core.pnm06a
assert not calls
""")


@NATIVE
def test_live_keyword_defaults_change_declines_a_hot_cached_call(monkeypatch):
    a, b = dates()
    reference = ORIGINAL(a, b)
    with p.reuse_precession_nutation() as scope:
        erfa.pnm06a(a, b)
        with monkeypatch.context() as patch:
            patch.setattr(ORIGINAL, "__kwdefaults__", {})
            same(erfa.pnm06a(a, b), reference)
        assert scope.counts.get("hits", 0) == 0
        assert scope.fallbacks == {"global_policy_or_binding": 1}


def test_modified_original_before_import_is_passive_with_literal_callback_counts():
    child(r"""
import erfa, numpy as np
namespace={}
exec('def changed(a,b):\n global _pnm_calls\n _pnm_calls+=1\n return ufunc.pnm06a(a,b)',namespace)
erfa.core._pnm_calls=0
erfa.core.pnm06a.__code__=namespace['changed'].__code__
from rastropy import _precession_nutation as p
assert not p._SOURCE_OK and not p._runtime_supported()
with p.reuse_precession_nutation() as scope:
    assert not scope.installed
    for _ in range(2):erfa.pnm06a(np.full(3,2457577.),np.zeros(3))
assert erfa.core._pnm_calls==2 and scope.restored
""")


@NATIVE
@pytest.mark.parametrize("matched", [False, True], ids=["ambient", "matched"])
def test_original_Astropy_coordinate_classes_reach_matrix_reuse_without_rewriting_imports(
    matched, monkeypatch
):
    import astropy.units as u
    from astropy.coordinates import AltAz, EarthLocation, SkyCoord
    from astropy.time import Time
    from astropy.utils import iers

    times = Time("2016-07-07T02:00", scale="utc") + np.arange(3) * u.hour
    site = EarthLocation.from_geodetic(-105.8203 * u.deg, 32.7803 * u.deg, 2788 * u.m)
    targets = [SkyCoord(ra=ra * u.deg, dec=20 * u.deg, frame="icrs") for ra in (10, 25)]
    with iers.conf.set_temp("auto_download", False):
        reference = [target.transform_to(AltAz(obstime=times, location=site)) for target in targets]
        actual, keys = [], []
        with p.reuse_precession_nutation() as scope, monkeypatch.context() as patch:
            if matched:
                # Control the input at the cache boundary. A whole transform
                # runs other FP operations before pnm06a, notably JD conversion.
                # Retain the same real wrapper and the complete state key.
                initial = p._CAPTURE_STATE()
                real_call = erfa.pnm06a

                def controlled(*args):
                    return from_state(initial, real_call, *args)

                patch.setattr(erfa, "pnm06a", controlled)
            for target in targets:
                actual.append(target.transform_to(AltAz(obstime=times, location=site)))
                keys.append(scope.last_request_state_key)
    for left, right in zip(actual, reference):
        assert type(left) is type(right) is SkyCoord
        assert type(left.frame) is type(right.frame) is AltAz
        for name in ("az", "alt"):
            x, y = getattr(left, name), getattr(right, name)
            assert type(x) is type(y) and x.unit is y.unit
            assert (
                x.dtype == y.dtype and x.shape == y.shape and x.value.tobytes() == y.value.tobytes()
            )
    assert None not in keys
    if matched:
        assert keys[0] == keys[1] == state_key(initial).hex()
    if keys[0] == keys[1]:
        assert scope.counts == {"misses": 1, "stores": 1, "hits": 1}, keys
    else:
        # A hit under different ambient keys would replay the wrong state.
        assert scope.counts == {"misses": 2, "stores": 2}, keys


@NATIVE
@pytest.mark.parametrize("n", [3, 100])
def test_all_five_standard_initial_flag_combinations_and_errno_match_genuine_post_state(n):
    """Finite controlled observations, not a proof of arbitrary fenv/traps/GC."""
    libm = ctypes.CDLL("libm.so.6")
    libc = ctypes.CDLL(None)
    for name in ("feclearexcept", "feraiseexcept"):
        function = getattr(libm, name)
        function.argtypes = [ctypes.c_int]
        function.restype = ctypes.c_int
    libm.fesetenv.argtypes = [ctypes.c_void_p]
    libm.fesetenv.restype = ctypes.c_int
    libc.__errno_location.restype = ctypes.POINTER(ctypes.c_int)
    errno_location = libc.__errno_location()
    a, b = dates(n)
    gc_enabled = gc.isenabled()
    caller = p._CAPTURE_STATE()
    gc.disable()
    try:
        # The pinned glibc x86-64 ABI defines FE_DFL_ENV as (fenv_t *) -1.
        # A previous test may leave a nonzero x87 instruction pointer. On
        # this host even original ERFA can lose it across a context switch.
        # Control this input, keeping the full post-state comparison below.
        # See docs/benchmarks/development215/STATE.md for the ambient run.
        assert libm.fesetenv(ctypes.c_void_p(-1)) == 0
        baseline = p._CAPTURE_STATE()
        assert state_key(baseline)[22:26] == bytes(4)
        with p.reuse_precession_nutation() as scope:
            for combination in range(32):
                mask = sum(
                    flag
                    for index, flag in enumerate((1, 4, 8, 16, 32))
                    if combination & (1 << index)
                )
                for requested_errno in (0, 7, 123):
                    p._RESTORE_STATE(baseline)
                    assert libm.feclearexcept(61) == 0
                    assert libm.feraiseexcept(mask) == 0
                    errno_location.contents.value = requested_errno
                    before = p._CAPTURE_STATE()
                    p._RESTORE_STATE(before)
                    reference = ORIGINAL(a, b)
                    reference_after = p._CAPTURE_STATE()
                    p._RESTORE_STATE(before)
                    first = erfa.pnm06a(a, b)
                    first_after = p._CAPTURE_STATE()
                    first_request_key = scope.last_request_state_key
                    hits = scope.counts.get("hits", 0)
                    p._RESTORE_STATE(before)
                    second = erfa.pnm06a(a, b)
                    second_after = p._CAPTURE_STATE()
                    second_request_key = scope.last_request_state_key
                    same(first, reference)
                    same(second, reference)
                    assert (
                        state_key(first_after)
                        == state_key(second_after)
                        == state_key(reference_after)
                    )
                    assert first_request_key == second_request_key == state_key(before).hex()
                    assert scope.counts["hits"] == hits + 1
                    encoded = state_key(before)
                    assert len(encoded) == 46 and encoded.startswith(b"PNM-FENV1\0")
                    assert struct.unpack("<i", encoded[-4:])[0] == requested_errno
    finally:
        if gc_enabled:
            gc.enable()
        p._RESTORE_STATE(caller)


@NATIVE
def test_distinct_input_environment_or_errno_never_reuses_another_transition():
    libm, libc = ctypes.CDLL("libm.so.6"), ctypes.CDLL(None)
    libc.__errno_location.restype = ctypes.POINTER(ctypes.c_int)
    errno_location = libc.__errno_location()
    a, b = dates()
    caller = p._CAPTURE_STATE()
    gc_enabled = gc.isenabled()
    gc.disable()
    try:
        with p.reuse_precession_nutation() as scope:
            initial_states = []
            for mask, number in ((0, 0), (32, 0), (0, 123)):
                p._RESTORE_STATE(caller)
                assert libm.feclearexcept(61) == 0
                assert libm.feraiseexcept(mask) == 0
                errno_location.contents.value = number
                initial_states.append(p._CAPTURE_STATE())
            assert len({state_key(state) for state in initial_states}) == 3
            for initial in initial_states:
                from_state(initial, erfa.pnm06a, a, b)
            assert scope.counts == {"misses": 3, "stores": 3}
            for initial in initial_states:
                from_state(initial, erfa.pnm06a, a, b)
                assert scope.last_request_state_key == state_key(initial).hex()
            assert scope.counts == {"misses": 3, "stores": 3, "hits": 3}
    finally:
        if gc_enabled:
            gc.enable()
        p._RESTORE_STATE(caller)


@NATIVE
@pytest.mark.parametrize("name", p._STATE_NAMES)
def test_changed_public_state_helper_never_calls_replacement_and_uses_literal_original(
    monkeypatch, name
):
    a, b = dates()
    state = p._CAPTURE_STATE()
    called = []

    def bad(*args, **kwargs):
        called.append(1)
        raise AssertionError("changed state helper was called")

    with p.reuse_precession_nutation() as scope:
        from_state(state, erfa.pnm06a, a, b)
        with monkeypatch.context() as patch:
            patch.setattr(p._NATIVE, name, bad)
            from_state(state, erfa.pnm06a, a, b)
        from_state(state, erfa.pnm06a, a, b)
        assert not called
        assert scope.fallbacks == {"global_policy_or_binding": 1}
        assert scope.counts == {"misses": 1, "stores": 1, "hits": 1}


def test_preimport_python_state_helper_masquerader_is_passive_without_callback():
    child("""
import erfa, numpy as np
from rastropy import _native
calls=[]
def bad():
    calls.append(1)
    raise AssertionError('Python state helper must not be called')
_native._pnm_capture_state=bad
from rastropy import _precession_nutation as p
assert not p._STATE_EXPORTS_OK and not p._runtime_supported()
with p.reuse_precession_nutation() as scope:
    assert scope.cache is None and not scope.installed
    erfa.pnm06a(np.full(3,2457577.),np.zeros(3))
assert not calls and scope.restored
""")


@NATIVE
@pytest.mark.parametrize(
    "name", ["_STATE_SUPPORTED", "_CAPTURE_STATE", "_RESTORE_STATE", "_STATE_KEY"]
)
def test_changed_private_state_alias_never_executes_replacement(monkeypatch, name):
    a, b = dates()
    capture_state, restore_state = p._CAPTURE_STATE, p._RESTORE_STATE
    state = capture_state()
    called = []

    def bad(*args, **kwargs):
        called.append(1)
        raise AssertionError("rebound state alias must not run")

    reference = ORIGINAL(a, b)
    with p.reuse_precession_nutation() as scope:
        restore_state(state)
        erfa.pnm06a(a, b)
        with monkeypatch.context() as patch:
            patch.setattr(p, name, bad)
            restore_state(state)
            actual = erfa.pnm06a(a, b)
        same(actual, reference)
        assert not called
        assert scope.fallbacks == {"global_policy_or_binding": 1}
        assert scope.counts == {"misses": 1, "stores": 1}
