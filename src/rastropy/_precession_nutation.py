# ruff: noqa: E402
"""Explicit original-ERFA matrix reuse on the observed ordinary array domain.

ERFA remains the sole precession/nutation calculation. Each state-aware key
includes the caller's opaque native floating environment and errno; hits replay
the corresponding genuine post-state. The earlier state-blind implementation
has a retained FE_INEXACT mismatch. Arbitrary GC/finalizer interleaving, traps,
signals, allocator identity, ABI assumptions and complete state remain unproved.
"""

if "_PNM_INITIALIZED" in globals():
    raise RuntimeError("precession/nutation ownership module cannot be reloaded")
_PNM_INITIALIZED = True

import hashlib
import sys
import threading
import types
from collections import Counter
from contextvars import ContextVar
from pathlib import Path

import erfa
import numpy as np

from . import _ephemeris as _epv

if erfa.pnm06a is not erfa.core.pnm06a:
    raise RuntimeError("canonical original PNM06A binding required before lazy import")

_MODULE = sys.modules[__name__]
_CORE = erfa.core
_ORIGINAL = _CORE.pnm06a
_ORIGINAL_CODE = getattr(_ORIGINAL, "__code__", None)
_RAW = _CORE.ufunc.pnm06a
_UFUNC_MODULE = _CORE.ufunc
_ARRAY = np.ndarray
_F64 = np.dtype("float64")
_U8 = np.dtype("uint8")
_NP_ARRAY = np.array
_FROMBUFFER = np.frombuffer
_RESHAPE = np.ndarray.reshape
_VIEW = np.ndarray.view
_NATIVE = _epv.native
# Older binaries enter passively and preserve original calls. Native acceptance
# tests separately require the new symbol; absence cannot count as native proof.
_CACHE = vars(_NATIVE).get("Pnm06aCache")
_CACHE_MEMBERS = vars(_CACHE) if type(_CACHE) is type else {}
_PROBE = _CACHE_MEMBERS.get("probe")
_STORE = _CACHE_MEMBERS.get("store")
_PROBE_STATE = _CACHE_MEMBERS.get("probe_state")
_STORE_STATE = _CACHE_MEMBERS.get("store_state")
_CLEAR = _CACHE_MEMBERS.get("clear")
_STATS = _CACHE_MEMBERS.get("stats")
_NEW = _CACHE_MEMBERS.get("__new__")
_INIT = _CACHE_MEMBERS.get("__init__")
_STATE_NAMES = (
    "_pnm_state_supported",
    "_pnm_capture_state",
    "_pnm_restore_state",
    "_pnm_state_key",
)
_STATE_FUNCTIONS = tuple(vars(_NATIVE).get(name) for name in _STATE_NAMES)
_STATE_SUPPORTED, _CAPTURE_STATE, _RESTORE_STATE, _STATE_KEY = _STATE_FUNCTIONS


def _genuine_state_builtin(function, name):
    return (
        type(function) is types.BuiltinFunctionType
        and function.__self__ is _NATIVE
        and function.__module__ == "rastropy._native"
        and function.__name__ == name
        and function.__qualname__ == name
    )


_STATE_EXPORTS_OK = all(
    _genuine_state_builtin(function, name) for name, function in zip(_STATE_NAMES, _STATE_FUNCTIONS)
)
_EPV_GUARDS = _epv._guards
_EPV_GUARDS_CODE = _EPV_GUARDS.__code__
_EPV_RUNTIME = _epv._runtime_supported
_EPV_RUNTIME_CODE = _EPV_RUNTIME.__code__
_EPV_DISABLED = _epv._disabled
_EPV_DISABLED_CODE = _EPV_DISABLED.__code__
_GETLOCAL = _epv._MONITOR_GETLOCAL
_CONTEXT = ContextVar("rastropy_precession_nutation_reuse", default=None)
_INSTALL = threading.Lock()
_ACTIVE = None


class ScopeError(RuntimeError):
    pass


def _source_matches():
    try:
        path = Path(_CORE.__file__)
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != _epv._CORE_SHA:
            return False
        compiled = compile(raw, str(path), "exec", dont_inherit=True)
        code = next(
            value
            for value in compiled.co_consts
            if type(value) is types.CodeType and value.co_name == "pnm06a"
        )
        return (
            type(_ORIGINAL) is types.FunctionType
            and _ORIGINAL.__globals__ is vars(_CORE)
            and _ORIGINAL.__defaults__ is None
            and _ORIGINAL.__kwdefaults__ is None
            and _epv._code(_ORIGINAL.__code__) == _epv._code(code)
        )
    except Exception:
        return False


_SOURCE_OK = _source_matches()
_NATIVE_OK = (
    type(_CACHE) is type
    and type(_CACHE_MEMBERS.get("__module__")) is str
    and _CACHE_MEMBERS["__module__"] == "rastropy._native"
    and _CACHE.__name__ == "Pnm06aCache"
    and all(
        type(method) is types.MethodDescriptorType and method.__objclass__ is _CACHE
        for method in (_PROBE, _STORE, _PROBE_STATE, _STORE_STATE, _CLEAR, _STATS)
    )
    and type(_NEW) is types.BuiltinFunctionType
    and _NEW.__self__ is _CACHE
    and _INIT is None
)
_RAW_OK = type(_RAW) is np.ufunc and _RAW.__name__ == "pnm06a" and _RAW.nin == 2 and _RAW.nout == 1


def _shared_bindings():
    return (
        _epv._guards is _EPV_GUARDS
        and _EPV_GUARDS.__code__ is _EPV_GUARDS_CODE
        and _epv._runtime_supported is _EPV_RUNTIME
        and _EPV_RUNTIME.__code__ is _EPV_RUNTIME_CODE
        and _epv._disabled is _EPV_DISABLED
        and _EPV_DISABLED.__code__ is _EPV_DISABLED_CODE
        and _epv._MONITOR_GETLOCAL is _GETLOCAL
    )


def _runtime_supported():
    return (
        _shared_bindings()
        and _EPV_RUNTIME()
        and _NATIVE_OK
        and _RAW_OK
        and _SOURCE_OK
        and _STATE_EXPORTS_OK
        and all(
            alias is original
            for alias, original in zip(
                (_STATE_SUPPORTED, _CAPTURE_STATE, _RESTORE_STATE, _STATE_KEY), _STATE_FUNCTIONS
            )
        )
        and all(
            vars(_NATIVE).get(name) is function
            for name, function in zip(_STATE_NAMES, _STATE_FUNCTIONS)
        )
        and _STATE_SUPPORTED()
        and sys.modules.get(__name__) is _MODULE
        and vars(_NATIVE).get("Pnm06aCache") is _CACHE
        and _CACHE_MEMBERS.get("probe") is _PROBE
        and _CACHE_MEMBERS.get("store") is _STORE
        and _CACHE_MEMBERS.get("probe_state") is _PROBE_STATE
        and _CACHE_MEMBERS.get("store_state") is _STORE_STATE
        and _CACHE_MEMBERS.get("clear") is _CLEAR
        and _CACHE_MEMBERS.get("stats") is _STATS
        and _CACHE_MEMBERS.get("__new__") is _NEW
        and _CACHE_MEMBERS.get("__init__") is _INIT
    )


def _local_quiet():
    # The inherited guard rejects registered tools/global events and checks its
    # own fixed family. Add every new PNM wrapper/lifecycle/helper nested code.
    # Unknown orphan instrumentation elsewhere remains outside this guarantee.
    for namespace, name, function, code in _LOCAL_BINDINGS:
        if namespace.get(name) is not function or function.__code__ is not code:
            return False
    for tool in range(6):
        for code in _LOCAL_CODES:
            if _GETLOCAL(tool, code) != 0:
                return False
    return True


def _guards():
    return (
        _runtime_supported()
        and _EPV_GUARDS()
        and _local_quiet()
        and _CORE.pnm06a is _ORIGINAL
        and _ORIGINAL.__code__ is _ORIGINAL_CODE
        and _ORIGINAL.__defaults__ is None
        and _ORIGINAL.__kwdefaults__ is None
        and _CORE.ufunc is _UFUNC_MODULE
        and _UFUNC_MODULE.pnm06a is _RAW
        and np.ndarray is _ARRAY
        and np.array is _NP_ARRAY
        and np.frombuffer is _FROMBUFFER
        and _ARRAY.reshape is _RESHAPE
        and _ARRAY.view is _VIEW
    )


def _arrays(a, b):
    return (
        all(
            type(value) is _ARRAY
            and value.ndim == 1
            and value.dtype is _F64
            and value.dtype.metadata is None
            and value.flags.c_contiguous
            and value.flags.aligned
            and (value.size in (3, 100) or 256 <= value.size <= 131072)
            for value in (a, b)
        )
        and a.shape == b.shape
    )


def _outputs(value, n):
    return (
        type(value) is _ARRAY
        and value.dtype is _F64
        and value.dtype.metadata is None
        and value.shape == (n, 3, 3)
        and value.strides == (72, 24, 8)
        and value.flags.owndata
        and value.base is None
        and value.flags.writeable
        and value.flags.aligned
        and value.flags.c_contiguous
    )


class PrecessionNutationScope:
    """One bounded main-thread/context owner of the primary PNM06A slot.

    It composes with ``reuse_ephemerides`` because each owner has a different
    slot, lock, ContextVar and cache. The two retained budgets are additive.
    """

    def __init__(self, *, max_bytes=64 * 2**20, max_entries=16):
        if (
            type(max_bytes) is not int
            or type(max_entries) is not int
            or not 32768 <= max_bytes <= 134217728
            or not 1 <= max_entries <= 32
        ):
            raise ValueError("bounded plain integer budget/entry count required")
        self.cache = _CACHE(max_bytes, max_entries) if _runtime_supported() else None
        self.max_bytes = max_bytes
        self.max_entries = max_entries
        self.active = False
        self.entered = False
        self.installed = False
        self.owner = None
        self.token = None
        self.restored = False
        self.counts = Counter()
        self.fallbacks = Counter()
        self.issues = []
        self.last_request_state_key = None
        scope = self
        _, capture_state, restore_state, encode_state = _STATE_FUNCTIONS

        def wrapped(*args, **kwargs):
            # Captured genuine builtins are used before Python policy, key,
            # counter or allocation work. Live bindings are validated below;
            # replaced Python helpers are never called. Unsupported old native
            # binaries never install this wrapper.
            before = capture_state() if _STATE_EXPORTS_OK else None
            if before is None:
                return _ORIGINAL(*args, **kwargs)
            if (
                not scope.active
                or threading.get_ident() != scope.owner
                or _CONTEXT.get() is not scope
            ):
                restore_state(before)
                return _ORIGINAL(*args, **kwargs)
            scope.last_request_state_key = encode_state(before).hex()

            def fallback(reason):
                scope.fallbacks[reason] += 1
                restore_state(before)
                return _ORIGINAL(*args, **kwargs)

            if kwargs or len(args) != 2:
                return fallback("signature")
            if not _guards():
                return fallback("global_policy_or_binding")
            a, b = args
            if not _arrays(a, b):
                return fallback("array_domain")
            try:
                eligible, learned = _PROBE_STATE(scope.cache, a, b, before)
            except Exception:
                return fallback("cache_lookup_failure")
            if not eligible:
                return fallback("date_domain")
            if learned is not None:
                payload, after = learned
                try:
                    view = _RESHAPE(_FROMBUFFER(payload, dtype=_F64), (a.size, 3, 3))
                    result = _NP_ARRAY(view, copy=True, order="C", subok=False)
                except Exception:
                    return fallback("cache_copy_failure")
                scope.counts["hits"] += 1
                restore_state(after)
                return result
            scope.counts["misses"] += 1
            restore_state(before)
            try:
                result = _ORIGINAL(*args, **kwargs)
            except BaseException:
                after = capture_state()
                if after is None:
                    raise
                scope.counts["original_errors"] += 1
                restore_state(after)
                raise
            after = capture_state()
            if after is None:
                # Capture itself preserves the entry state. With no usable
                # post-state, do no bookkeeping and learn no cache entry.
                return result
            if _outputs(result, a.size):
                try:
                    matrix_bytes = _RESHAPE(_VIEW(result, _U8), (-1,))
                    if _STORE_STATE(scope.cache, a, b, before, after, matrix_bytes):
                        scope.counts["stores"] += 1
                except Exception:
                    scope.counts["cache_store_failures"] += 1
            else:
                scope.counts["unsupported_outputs"] += 1
            restore_state(after)
            return result

        self.wrapped = wrapped

    def __enter__(self):
        global _ACTIVE
        with _INSTALL:
            if sys.modules.get(__name__) is not _MODULE:
                raise ScopeError("stale precession/nutation module namespace rejected")
            if threading.current_thread() is not threading.main_thread():
                raise ScopeError("main-thread installation required")
            if _ACTIVE is not None or self.entered:
                raise ScopeError("nested/concurrent/reused installation rejected")
            if erfa.pnm06a is not _ORIGINAL or _CORE.pnm06a is not _ORIGINAL:
                raise ScopeError("canonical PNM06A binding changed")
            install = _runtime_supported() and not _EPV_DISABLED()
            token = None
            wrapper = self.wrapped
            try:
                token = _CONTEXT.set(self)
                self.token = token
                self.owner = threading.get_ident()
                self.entered = self.active = True
                _ACTIVE = self
                if install:
                    erfa.pnm06a = wrapper
                    self.installed = True
                return self
            except BaseException:
                if install and vars(erfa).get("pnm06a") is wrapper:
                    erfa.pnm06a = _ORIGINAL
                if _ACTIVE is self:
                    _ACTIVE = None
                if token is not None:
                    _CONTEXT.reset(token)
                self.token = self.owner = None
                self.entered = self.active = self.installed = False
                if self.cache is not None:
                    _CLEAR(self.cache)
                raise

    def __exit__(self, kind, value, tb):
        global _ACTIVE
        with _INSTALL:
            if not self.active or _ACTIVE is not self or threading.get_ident() != self.owner:
                raise ScopeError("inactive/foreign exit rejected before mutation")
            try:
                _CONTEXT.reset(self.token)
            except (ValueError, RuntimeError) as error:
                raise ScopeError("exit must occur in owning Context") from error
            drift = self.installed and erfa.pnm06a is not self.wrapped
            if self.installed:
                erfa.pnm06a = _ORIGINAL
            self.active = False
            _ACTIVE = None
            self.restored = True
            if self.cache is not None:
                _CLEAR(self.cache)
            if drift:
                self.issues.append("top-level PNM06A binding drift; original restored")
        if drift and kind is None:
            raise ScopeError(self.issues[-1])
        return False

    def snapshot(self):
        cache = (
            _STATS(self.cache)
            if self.cache is not None
            else {
                "native_available": False,
                "entries": 0,
                "payload_bytes": 0,
                "accounted_bytes": 0,
                "max_bytes": self.max_bytes,
                "max_entries": self.max_entries,
            }
        )
        return {
            "backend": "rust",
            "counts": dict(self.counts),
            "fallbacks": dict(self.fallbacks),
            "cache": cache,
            "active": self.active,
            "entered": self.entered,
            "installed": self.installed,
            "restored": self.restored,
            "issues": list(self.issues),
            "distinct_from_EPV00_scope": True,
            "budgets_are_additive_when_composed": True,
            "cache_key_includes_opaque_native_input_state_and_errno": True,
            "learned_genuine_post_state_restored_after_helpers": True,
            "last_request_state_key": self.last_request_state_key,
            "FENV_errno_and_hidden_state_equivalence_proven": False,
        }


def reuse_precession_nutation(*, max_bytes=64 * 2**20, max_entries=16):
    """Reuse exact original-ERFA matrices for repeated ordinary time grids."""
    return PrecessionNutationScope(max_bytes=max_bytes, max_entries=max_entries)


_LOCAL_ROOTS = (
    _ORIGINAL,
    _genuine_state_builtin,
    _shared_bindings,
    _runtime_supported,
    _local_quiet,
    _guards,
    _arrays,
    _outputs,
    PrecessionNutationScope.__init__,
    PrecessionNutationScope.__enter__,
    PrecessionNutationScope.__exit__,
    PrecessionNutationScope.snapshot,
    reuse_precession_nutation,
)
_LOCAL_BINDINGS = tuple(
    (globals(), name, globals()[name], globals()[name].__code__)
    for name in (
        "_shared_bindings",
        "_genuine_state_builtin",
        "_runtime_supported",
        "_local_quiet",
        "_guards",
        "_arrays",
        "_outputs",
    )
)


def _fixed_code_family():
    seen, codes = set(), []

    def visit(code):
        if id(code) not in seen:
            seen.add(id(code))
            codes.append(code)
            for item in code.co_consts:
                if type(item) is types.CodeType:
                    visit(item)

    for function in _LOCAL_ROOTS:
        if type(function) is types.FunctionType:
            visit(function.__code__)
    return tuple(codes)


_LOCAL_CODES = _fixed_code_family()
