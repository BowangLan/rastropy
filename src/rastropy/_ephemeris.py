# ruff: noqa: E402
"""Opt-in exact-byte EPV00 reuse; original ERFA performs all astronomy.

Imported lazily by reuse_ephemerides. Reloading this ownership module is
unsupported and is rejected before any live registry/Context/lock reset.
"""

if "_EPHEMERIS_INITIALIZED" in globals():
    raise RuntimeError("rastropy ephemeris ownership module cannot be reloaded")
_EPHEMERIS_INITIALIZED = True
import hashlib
import os
import struct
import sys
import threading
import types
from collections import Counter, OrderedDict
from contextvars import ContextVar
from pathlib import Path

import astropy as _astropy
import erfa
import numpy as np
from numpy._core import _ufunc_config as _ERRCONFIG
from numpy._core import fromnumeric as _FROMNUMERIC
from numpy._core import multiarray as _MULTIARRAY
from numpy._core._multiarray_umath import _ArrayFunctionDispatcher

from . import _config as _CONFIG
from . import _native as native

# A second namespace must not capture/reset ownership during an existing scope.
if erfa.epv00 is not erfa.core.epv00:
    raise RuntimeError("canonical ERFA epv00 binding required before lazy import")
_MODULE = sys.modules[__name__]
_PACKAGE = sys.modules[__package__]
_PACKAGE_VERSION = vars(_PACKAGE)["__version__"]
_CONFIG_BACKEND = _CONFIG._backend
_CORE = erfa.core
_ORIGINAL = _CORE.epv00
_CHECK = _CORE.check_errwarn
_RAW = _CORE.ufunc.epv00
_DT = erfa.dt_pv
_NP_ANY = np.any
_NP_ALL = np.all
_U64 = np.dtype("uint64")
_NP_ARRAY = np.array
_NP_FROMBUFFER = np.frombuffer
_GETERR = np.geterr
_GETERRCALL = np.geterrcall
_F64 = np.dtype("float64")
_NATIVE_CACHE = native.EphemerisCache
_PROBE = native.EphemerisCache.probe
_STORE = native.EphemerisCache.store
_CLEAR = native.EphemerisCache.clear
_ROUND = native.ephemeris_rounding_nearest
_INFO = native.ephemeris_cache_info
_NATIVE_BINDINGS_OK = (
    type(_NATIVE_CACHE) is type
    and _NATIVE_CACHE.__module__ == "rastropy._native"
    and _NATIVE_CACHE.__name__ == "EphemerisCache"
    and type(_ROUND) is types.BuiltinFunctionType
    and type(_INFO) is types.BuiltinFunctionType
)
try:
    _RELEASE_INFO = _INFO() if _NATIVE_BINDINGS_OK else {}
except Exception:
    _RELEASE_INFO = {}
_RUNTIME_OK = (
    _RELEASE_INFO.get("debug_assertions") is False
    and _RELEASE_INFO.get("crate_version") == _PACKAGE_VERSION
)
_DEFAULT_ERR = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
_CONTEXT = ContextVar("private_epv00_across_cache", default=None)
_INSTALL = threading.Lock()
_ACTIVE = None
_CORE_SHA = "1e07ca928accb0eaff3caf6d8a38f48ba38dcc26d96425213017044ddd31c119"


class ScopeError(RuntimeError):
    pass


def _constant(value):
    if type(value) is types.CodeType:
        return ("code", _code(value))
    if type(value) in (str, bytes, int, bool, type(None)):
        return (type(value).__name__, value)
    if type(value) is float:
        return ("float", struct.pack(">d", value))
    if type(value) is tuple:
        return ("tuple", tuple(_constant(v) for v in value))
    raise ValueError("unknown code constant")


def _code(code):
    return tuple(
        getattr(code, name)
        for name in (
            "co_argcount",
            "co_posonlyargcount",
            "co_kwonlyargcount",
            "co_nlocals",
            "co_stacksize",
            "co_flags",
            "co_code",
            "co_names",
            "co_varnames",
            "co_freevars",
            "co_cellvars",
            "co_filename",
            "co_name",
            "co_qualname",
            "co_firstlineno",
            "co_linetable",
            "co_exceptiontable",
        )
    ) + (tuple(_constant(v) for v in code.co_consts),)


def _source_matches():
    try:
        path = Path(_CORE.__file__)
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != _CORE_SHA:
            return False
        compiled = compile(raw, str(path), "exec", dont_inherit=True)
        codes = {v.co_name: v for v in compiled.co_consts if type(v) is types.CodeType}
        return all(
            type(fn) is types.FunctionType
            and fn.__globals__ is vars(_CORE)
            and _code(fn.__code__) == _code(codes[name])
            for name, fn in [("epv00", _ORIGINAL), ("check_errwarn", _CHECK)]
        )
    except Exception:
        return False


_SOURCE_OK = _source_matches()
_ORIGINAL_CODE = getattr(_ORIGINAL, "__code__", None)
_CHECK_CODE = getattr(_CHECK, "__code__", None)
_EXPECTED_DTYPE = np.dtype([("p", "f8", (3,)), ("v", "f8", (3,))], align=True)


def _current_dtype():
    if type(_DT) is not np.dtypes.VoidDType or _DT.metadata is not None or _DT.itemsize != 48:
        return False
    names = _DT.names
    if (
        type(names) is not tuple
        or any(type(name) is not str for name in names)
        or names != ("p", "v")
    ):
        return False
    for name, offset in (("p", 0), ("v", 24)):
        field = _DT.fields[name]
        if len(field) != 2 or field[1] != offset:
            return False
        sub = field[0].subdtype
        if sub is None or sub[1] != (3,) or sub[0] is not _F64:
            return False
    return _DT.isalignedstruct and _DT.alignment == 8


_DTYPE_OK = _current_dtype()
_HELPERS_OK = (
    type(_RAW) is np.ufunc
    and _RAW.__name__ == "epv00"
    and _RAW.nin == 2
    and _RAW.nout == 3
    and type(_NP_ARRAY) is types.BuiltinFunctionType
    and _NP_ARRAY is _MULTIARRAY.array
    and type(_NP_FROMBUFFER) is types.BuiltinFunctionType
    and _NP_FROMBUFFER is _MULTIARRAY.frombuffer
    and type(_NP_ANY) is _ArrayFunctionDispatcher
    and _NP_ANY is _FROMNUMERIC.any
    and type(_NP_ALL) is _ArrayFunctionDispatcher
    and _NP_ALL is _FROMNUMERIC.all
    and _GETERR is _ERRCONFIG.geterr
    and _GETERRCALL is _ERRCONFIG.geterrcall
)


# CPython3.12 monitoring-aware private Python-policy revision; native unchanged.
# sys.monitoring is a namespace owned by sys, not a sys.modules entry.
_MONITOR_SYS = sys
_MONITOR_MODULES = sys.modules
_MONITOR_NAMESPACE = vars(sys).get("monitoring")
_MONITOR_GETPROFILE = vars(sys).get("getprofile")
_MONITOR_GETTRACE = vars(sys).get("gettrace")
_MONITOR_GETTOOL = (
    vars(_MONITOR_NAMESPACE).get("get_tool")
    if type(_MONITOR_NAMESPACE) is types.ModuleType
    else None
)
_MONITOR_GETEVENTS = (
    vars(_MONITOR_NAMESPACE).get("get_events")
    if type(_MONITOR_NAMESPACE) is types.ModuleType
    else None
)
_MONITOR_GETLOCAL = (
    vars(_MONITOR_NAMESPACE).get("get_local_events")
    if type(_MONITOR_NAMESPACE) is types.ModuleType
    else None
)


def _trusted_builtin(function, owner, module, name):
    return (
        type(function) is types.BuiltinFunctionType
        and function.__self__ is owner
        and function.__module__ == module
        and function.__name__ == name
        and function.__qualname__ == name
    )


_MONITOR_CAPI_OK = (
    type(_MONITOR_SYS) is types.ModuleType
    and type(_MONITOR_MODULES) is dict
    and _MONITOR_MODULES.get("sys") is _MONITOR_SYS
    and sys.version_info[:2] == (3, 12)
    and type(_MONITOR_NAMESPACE) is types.ModuleType
    and vars(_MONITOR_NAMESPACE).get("__name__") == "sys.monitoring"
    and _trusted_builtin(_MONITOR_GETPROFILE, _MONITOR_SYS, "sys", "getprofile")
    and _trusted_builtin(_MONITOR_GETTRACE, _MONITOR_SYS, "sys", "gettrace")
    and _trusted_builtin(_MONITOR_GETTOOL, _MONITOR_NAMESPACE, "sys.monitoring", "get_tool")
    and _trusted_builtin(_MONITOR_GETEVENTS, _MONITOR_NAMESPACE, "sys.monitoring", "get_events")
    and _trusted_builtin(
        _MONITOR_GETLOCAL, _MONITOR_NAMESPACE, "sys.monitoring", "get_local_events"
    )
)
_HELPERS_OK = _HELPERS_OK and _MONITOR_CAPI_OK


def _python_runtime_quiet():
    # No replaced Python query is called. Any registered tool is unsupported,
    # even when inactive or only local events/callbacks are configured. Orphan
    # global events and local events on a fixed admitted code family are rejected.
    # No public all-code listing exists; orphan local instrumentation on unknown
    # other code remains outside admission. No profiler callback is normalized.
    if not _MONITOR_CAPI_OK:
        return False
    if (
        sys is not _MONITOR_SYS
        or vars(sys).get("modules") is not _MONITOR_MODULES
        or _MONITOR_MODULES.get("sys") is not _MONITOR_SYS
        or vars(sys).get("monitoring") is not _MONITOR_NAMESPACE
        or vars(sys).get("getprofile") is not _MONITOR_GETPROFILE
        or vars(sys).get("gettrace") is not _MONITOR_GETTRACE
        or vars(_MONITOR_NAMESPACE).get("get_tool") is not _MONITOR_GETTOOL
        or vars(_MONITOR_NAMESPACE).get("get_events") is not _MONITOR_GETEVENTS
        or vars(_MONITOR_NAMESPACE).get("get_local_events") is not _MONITOR_GETLOCAL
    ):
        return False
    for namespace, name, function, code in _LOCAL_BINDINGS:
        if namespace.get(name) is not function or function.__code__ is not code:
            return False
    if _MONITOR_GETPROFILE() is not None or _MONITOR_GETTRACE() is not None:
        return False
    for tool_id in range(6):
        if _MONITOR_GETTOOL(tool_id) is not None or _MONITOR_GETEVENTS(tool_id) != 0:
            return False
    for tool_id in range(6):
        for code in _LOCAL_CODES:
            if _MONITOR_GETLOCAL(tool_id, code) != 0:
                return False
    return True


def _disabled():
    if os.environ.get("RASTROPY_DISABLE_ACCELERATION", "").lower() in {"1", "true", "yes"}:
        return True
    config = sys.modules.get("rastropy._config")
    if config is not _CONFIG or vars(config).get("_backend") is not _CONFIG_BACKEND:
        return True
    value = _CONFIG_BACKEND.get()
    return type(value) is not str or value != "auto"


def _runtime_supported():
    # Exact, observed reference/runtime scope. Wider Main dependency ranges do
    # not widen this optional cache's admission or claim additional validation.
    return (
        _RUNTIME_OK
        and _NATIVE_BINDINGS_OK
        and sys.implementation.name == "cpython"
        and sys.version_info[:2] == (3, 12)
        and sys.platform == "linux"
        and vars(_astropy).get("__version__") == "7.2.4"
        and vars(np).get("__version__") == "2.5.5"
        and vars(erfa).get("__version__") == "2.0.1.5"
        and sys.modules.get(__package__) is _PACKAGE
        and vars(_PACKAGE).get("__version__") == _PACKAGE_VERSION
        and sys.modules.get(__name__) is _MODULE
        and vars(native).get("ephemeris_cache_info") is _INFO
    )


def _guards():
    return (
        not _disabled()
        and _runtime_supported()
        and _python_runtime_quiet()
        and _SOURCE_OK
        and _DTYPE_OK
        and _current_dtype()
        and _HELPERS_OK
        and _CORE.epv00 is _ORIGINAL
        and _ORIGINAL.__code__ is _ORIGINAL_CODE
        and _CORE.check_errwarn is _CHECK
        and _CHECK.__code__ is _CHECK_CODE
        and _CORE.np is np
        and _CORE.ufunc.epv00 is _RAW
        and erfa.dt_pv is _DT
        and np.any is _NP_ANY
        and np.all is _NP_ALL
        and np.array is _NP_ARRAY
        and np.frombuffer is _NP_FROMBUFFER
        and np.geterr is _GETERR
        and np.geterrcall is _GETERRCALL
        and _GETERR() == _DEFAULT_ERR
        and _GETERRCALL() is None
        and vars(native).get("EphemerisCache") is _NATIVE_CACHE
        and _NATIVE_CACHE.probe is _PROBE
        and _NATIVE_CACHE.store is _STORE
        and _NATIVE_CACHE.clear is _CLEAR
        and vars(native).get("ephemeris_rounding_nearest") is _ROUND
        and _ROUND()
        and vars(native).get("ephemeris_cache_info") is _INFO
    )


def _arrays(a, b):
    return (
        all(
            type(v) is np.ndarray
            and v.ndim == 1
            and v.dtype is _F64
            and v.dtype.isnative
            and v.flags.c_contiguous
            and v.flags.aligned
            and (v.size in (3, 100) or 256 <= v.size <= 131072)
            for v in (a, b)
        )
        and a.shape == b.shape
    )


def _outputs(result, n):
    return (
        type(result) is tuple
        and len(result) == 2
        and all(
            type(v) is np.ndarray
            and v.shape == (n,)
            and v.dtype is _DT
            and v.dtype.metadata is None
            and v.flags.owndata
            and v.base is None
            and v.flags.writeable
            and v.flags.aligned
            and v.flags.c_contiguous
            and v.strides == (48,)
            for v in result
        )
    )


class _PythonByteCache:
    """Independent NumPy bit predicate + Python byte-key/LRU storage control."""

    def __init__(self, max_bytes, max_entries):
        self.values = OrderedDict()
        self.max_bytes = max_bytes
        self.max_entries = max_entries
        self.hits = self.misses = self.rejected = self.stores = self.evictions = 0

    @staticmethod
    def key(a, b):
        return (a.tobytes(order="C"), b.tobytes(order="C"))

    @staticmethod
    def eligible(key):
        # No native cache/domain calls. Only exact uint64 comparisons/bit masks.
        a = _NP_FROMBUFFER(key[0], dtype=_U64)
        b = _NP_FROMBUFFER(key[1], dtype=_U64)
        if a.size != b.size or not (a.size in (3, 100) or 256 <= a.size <= 131072):
            return False
        lo = struct.unpack("=Q", struct.pack("=d", 2415021.0))[0]
        hi = struct.unpack("=Q", struct.pack("=d", 2488069.0))[0]
        half = struct.unpack("=Q", struct.pack("=d", 0.5))[0]
        absolute = b & 0x7FFFFFFFFFFFFFFF
        return bool(
            _NP_ALL((a >= lo) & (a <= hi) & ((a & ((1 << 31) - 1)) == 0))
            and _NP_ALL((absolute <= half) & ((absolute == 0) | ((absolute >> 52) != 0)))
        )

    def accounted(self):
        # Exact owned bytes/tuples plus OrderedDict's reported retained size;
        # allocator arenas, class/counter metadata and caller outputs excluded.
        return sys.getsizeof(self.values) + sum(
            sys.getsizeof(k)
            + sum(sys.getsizeof(v) for v in k)
            + sys.getsizeof(value)
            + sum(sys.getsizeof(v) for v in value)
            for k, value in self.values.items()
        )

    def probe(self, a, b):
        key = self.key(a, b)
        if not self.eligible(key):
            self.rejected += 1
            return False, None
        if key in self.values:
            self.hits += 1
            self.values.move_to_end(key)
            return True, self.values[key]
        self.misses += 1
        return True, None

    def store(self, a, b, left, right):
        if a.size * 112 > self.max_bytes:
            return False
        key = self.key(a, b)
        if not self.eligible(key):
            return False
        if left.size != a.size * 48 or right.size != a.size * 48:
            raise ValueError("two exact n*48 byte outputs required")
        value = (left.tobytes(order="C"), right.tobytes(order="C"))
        singleton = OrderedDict([(key, value)])
        minimum = (
            sys.getsizeof(singleton)
            + sys.getsizeof(key)
            + sum(sys.getsizeof(v) for v in key)
            + sys.getsizeof(value)
            + sum(sys.getsizeof(v) for v in value)
        )
        if minimum > self.max_bytes:
            return False
        self.values.pop(key, None)
        self.values[key] = value
        while len(self.values) > self.max_entries or self.accounted() > self.max_bytes:
            self.values.popitem(last=False)
            self.evictions += 1
        stored = key in self.values
        if stored:
            self.stores += 1
        return stored

    def clear(self):
        self.values.clear()

    def stats(self):
        payload = sum(
            sum(len(v) for v in key) + sum(len(v) for v in value)
            for key, value in self.values.items()
        )
        total = self.accounted()
        return {
            "entries": len(self.values),
            "payload_bytes": payload,
            "entry_capacity_bytes": total - payload,
            "accounted_bytes": total,
            "max_bytes": self.max_bytes,
            "max_entries": self.max_entries,
            "hits": self.hits,
            "misses": self.misses,
            "rejected": self.rejected,
            "stores": self.stores,
            "evictions": self.evictions,
        }


class _EphemerisReuse:
    def __init__(self, *, max_bytes=64 * 2**20, max_entries=16, backend="rust"):
        if (
            type(max_bytes) is not int
            or type(max_entries) is not int
            or not 32768 <= max_bytes <= 134217728
            or not 1 <= max_entries <= 32
        ):
            raise ValueError("bounded integer budget/entry count required")
        if type(backend) is not str or backend not in {"rust", "numpy_exact_bytes"}:
            raise ValueError("known ephemeris cache backend required")
        self.backend = backend
        if backend == "rust":
            self.cache = _NATIVE_CACHE(max_bytes, max_entries)
            self._probe = _PROBE
            self._store = _STORE
            self._clear = _CLEAR
        else:
            self.cache = _PythonByteCache(max_bytes, max_entries)
            self._probe = _PythonByteCache.probe
            self._store = _PythonByteCache.store
            self._clear = _PythonByteCache.clear
        self.active = False
        self.entered = False
        self.owner = None
        self.token = None
        self.installed = False
        self.counts = Counter()
        self.fallbacks = Counter()
        self.issues = []
        self.restored = False
        scope = self

        def wrapped(*args, **kwargs):
            if (
                not scope.active
                or threading.get_ident() != scope.owner
                or _CONTEXT.get() is not scope
            ):
                return _ORIGINAL(*args, **kwargs)

            def fallback(reason):
                scope.fallbacks[reason] += 1
                return _ORIGINAL(*args, **kwargs)

            if kwargs or len(args) != 2:
                return fallback("signature")
            if not _guards():
                return fallback("global_policy_or_binding")
            a, b = args
            if not _arrays(a, b):
                return fallback("array_domain")
            try:
                eligible, payload = scope._probe(scope.cache, a, b)
            except Exception:
                return fallback("cache_lookup_failure")
            if not eligible:
                return fallback("date_domain")
            if payload is not None:
                scope.counts["hits"] += 1
                # frombuffer is a transient immutable byte view. np.array copies
                # each PV into a fresh owned/writeable/base-None structured array.
                return tuple(
                    _NP_ARRAY(_NP_FROMBUFFER(raw, dtype=_DT), copy=True, order="C", subok=False)
                    for raw in payload
                )
            scope.counts["misses"] += 1
            try:
                result = _ORIGINAL(*args, **kwargs)
            except BaseException:
                scope.counts["original_errors"] += 1
                raise
            if _outputs(result, a.size):
                try:
                    if scope._store(
                        scope.cache, a, b, result[0].view(np.uint8), result[1].view(np.uint8)
                    ):
                        scope.counts["stores"] += 1
                except Exception:
                    scope.counts["cache_store_failures"] += 1
            else:
                scope.counts["unsupported_outputs"] += 1
            return result

        self.wrapped = wrapped

    def __enter__(self):
        global _ACTIVE
        with _INSTALL:
            if sys.modules.get(__name__) is not _MODULE:
                raise ScopeError("stale ephemeris module namespace rejected")
            if threading.current_thread() is not threading.main_thread():
                raise ScopeError("main-thread installation required")
            if _ACTIVE is not None or self.entered:
                raise ScopeError("nested/concurrent/reused installation rejected")
            if erfa.epv00 is not _ORIGINAL or _CORE.epv00 is not _ORIGINAL:
                raise ScopeError("canonical function binding changed")
            install = not _disabled() and _runtime_supported()
            token = None
            wrapper = self.wrapped
            try:
                token = _CONTEXT.set(self)
                self.token = token
                self.owner = threading.get_ident()
                self.entered = True
                self.active = True
                _ACTIVE = self
                # Disabled/unsupported version/native entry is passive. Dynamic
                # policy changes still decline each call of an installed wrapper.
                if install:
                    erfa.epv00 = wrapper
                    self.installed = True
                return self
            except BaseException:
                # A failed __enter__ has no automatic __exit__. Roll back only
                # this owner's setup, including a binding assignment interrupted
                # before self.installed was set. External trace return hooks and
                # arbitrary asynchronous interruption atomicity are not promised.
                if install and vars(erfa).get("epv00") is wrapper:
                    erfa.epv00 = _ORIGINAL
                if _ACTIVE is self:
                    _ACTIVE = None
                if token is not None:
                    _CONTEXT.reset(token)
                self.token = None
                self.owner = None
                self.entered = False
                self.active = False
                self.installed = False
                self._clear(self.cache)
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
            drift = self.installed and erfa.epv00 is not self.wrapped
            if self.installed:
                erfa.epv00 = _ORIGINAL
            self.active = False
            _ACTIVE = None
            self.restored = True
            self._clear(self.cache)
            if drift:
                self.issues.append("top-level binding drift; original restored")
        if drift and kind is None:
            raise ScopeError(self.issues[-1])
        return False

    def snapshot(self):
        return {
            "backend": self.backend,
            "shared_native_rounding_query": True,
            "counts": dict(self.counts),
            "fallbacks": dict(self.fallbacks),
            "cache": self.cache.stats(),
            "active": self.active,
            "installed": self.installed,
            "restored": self.restored,
            "issues": list(self.issues),
            "source_guard": _SOURCE_OK,
            "dtype_guard": _DTYPE_OK,
            "helper_admission": _HELPERS_OK,
            "scope": "explicit original-class original-math EPV00 reuse; selected observables only",
        }


# Fixed roots only: original skipped ERFA Python code and this helper's actual
# scoped-call/wrapper path. Walking only these roots' co_consts includes their
# nested wrapper/fallback/generator code, not arbitrary process/module code.
_LOCAL_ROOTS = (
    ("original_erfa_epv00", _ORIGINAL),
    ("original_check_errwarn", _CHECK),
    ("runtime_quiet", _python_runtime_quiet),
    ("disabled", _disabled),
    ("runtime_supported", _runtime_supported),
    ("guards", _guards),
    ("arrays", _arrays),
    ("outputs", _outputs),
    ("byte_cache_key", _PythonByteCache.key),
    ("byte_cache_eligible", _PythonByteCache.eligible),
    ("byte_cache_probe", _PythonByteCache.probe),
    ("byte_cache_store", _PythonByteCache.store),
    ("byte_cache_accounted", _PythonByteCache.accounted),
    ("scope_init", _EphemerisReuse.__init__),
)
_LOCAL_BINDINGS = tuple(
    (globals(), name, globals()[name], globals()[name].__code__)
    for name in (
        "_python_runtime_quiet",
        "_disabled",
        "_runtime_supported",
        "_guards",
        "_arrays",
        "_outputs",
    )
)


def _fixed_code_family():
    seen = set()
    codes = []

    def visit(code):
        if id(code) in seen:
            return
        seen.add(id(code))
        codes.append(code)
        for item in code.co_consts:
            if type(item) is types.CodeType:
                visit(item)

    for name, function in _LOCAL_ROOTS:
        if type(function) is types.FunctionType:
            visit(function.__code__)
    return tuple(codes)


_LOCAL_CODES = _fixed_code_family()
