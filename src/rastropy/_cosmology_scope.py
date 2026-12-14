"""Explicit original-object Lambda-CDM interoperability; no import-time patch.

Only the owning Context/main thread may use the shared bounded engine. Private
descriptors are temporarily visible process-wide; reflection, stack frames and
complete hidden/FENV state are not promised equivalent. No model is copied.
"""

# ruff: noqa: E402
# Refuse every explicit reload before imports can rebind live wrapper globals.
# Ordinary cached imports/factory calls do not execute this module again.
if globals().get("_SCOPE_MODULE_LOADED", False):
    raise RuntimeError("original-cosmology scope module reload is unsupported")
_SCOPE_MODULE_LOADED = True

import ast
import builtins as _builtins
import collections as _source_collections
import functools
import inspect
import platform
import sys
import threading
import types
import weakref
from collections import Counter
from contextvars import ContextVar
from pathlib import Path

import astropy
import astropy.cosmology as _reference
import numpy as np
import scipy
from astropy.cosmology._src.flrw import scalar_inv_efuncs as _scalar
from astropy.cosmology._src.flrw.base import FLRW as _FLRW
from astropy.cosmology._src.flrw.base import NeutrinoInfo as _NeutrinoInfo
from astropy.cosmology._src.flrw.lambdacdm import FlatLambdaCDM as _ReferenceClass
from astropy.cosmology._src.signature_deprecations import _depr_kws_wrap as _DeprecatedKeywords
from astropy.cosmology._src.utils import aszarr as _aszarr
from astropy.table import Column as _Column
from astropy.table import column as _column_module
from astropy.table.column import BaseColumn as _BaseColumn
from astropy.table.column import ColumnInfo as _ColumnInfo
from astropy.utils.data_info import BaseColumnInfo as _BaseColumnInfo
from astropy.utils.data_info import DataInfo as _DataInfo
from astropy.utils.metadata.core import MetaData as _MetaData

from . import _cosmology_integrals as _engine
from ._config import acceleration_enabled, record_dispatch

_ACTIVE = None
_CONTEXT = ContextVar("original_cosmology209_scope", default=None)
_LOCK = threading.Lock()
_MISSING = object()
_SOURCE_CACHE_LIMIT = 16
_SOURCE_CACHE_MAX_BYTES = 1 << 20
_SOURCE_ARTIFACTS = ()
_SOURCE_ARTIFACTS_EXPECTED = _SOURCE_ARTIFACTS
_SOURCE_AST_MODULE = ast
_SOURCE_BUILTINS_MODULE = _builtins
_SOURCE_COLLECTIONS_MODULE = _source_collections
_SOURCE_DEQUE = _source_collections.deque
_SOURCE_COMPILE = _builtins.compile
_METHODS = {
    "distance": "_integral_comoving_distance_z1z2",
    "lookback": "_integral_lookback_time",
    "age": "_integral_age",
}
_OPERATIONS = {
    "distance": "cosmology.original.FlatLambdaCDM.comoving_distance",
    "lookback": "cosmology.original.FlatLambdaCDM.lookback_time",
    "age": "cosmology.original.FlatLambdaCDM.age",
}
_NDARRAY = np.ndarray
_NDARRAY_VIEW = np.ndarray.view
_COLUMN_CLASSES = (_Column, _BaseColumn, _ColumnInfo, _BaseColumnInfo, _DataInfo, _MetaData)
# Descriptor identities and function code/defaults are checked independently.
# Mutable info descriptor cache state is not used as an admission input.
_COLUMN_BINDINGS = tuple((cls, tuple(vars(cls).items())) for cls in _COLUMN_CLASSES)
_COLUMN_MROS = tuple((cls, cls.__mro__) for cls in _COLUMN_CLASSES)
_COLUMN_FUNCTIONS = tuple(
    dict.fromkeys(
        fn
        for cls in _COLUMN_CLASSES
        for key, value in vars(cls).items()
        for fn in ((value.fget, value.fset, value.fdel) if type(value) is property else (value,))
        if type(fn) is types.FunctionType
        and key
        in (
            "__array_finalize__",
            "__array_wrap__",
            "_copy_attrs",
            "name",
            "unit",
            "parent_table",
            "__get__",
            "__set__",
            "_parent",
        )
    )
)


# Admission-only exact native input bits from unchanged Main Rust fixtures.
# These are not new numerical coefficients or a universal approximation proof.
_CANONICAL_ARGUMENT_BITS = (
    (
        4599204201988138027,
        4604402717401254018,
        4543070933830863427,
        4607251473994303755,
        2,
        (4645004072811220559,),
    ),
    (
        4599211047459571630,
        4604399282784816960,
        4543077973572771863,
        4607251473994303755,
        2,
        (4645004072811220559,),
    ),
    (
        4599249958560352111,
        4604379795475208319,
        4543096792019458644,
        4607251473994303755,
        2,
        (4645004072811220559,),
    ),
    (4598301320334842790, 4604866842791604395, 4545574177535442047, 0, 0, ()),
    (4598643593906522948, 4604695666128204637, 4545900854504329718, 0, 0, ()),
    (4598661608305032430, 4604686661108813571, 4545882997061104496, 0, 0, ()),
    (4598571536312485020, 4604731701436980042, 4545847510195562090, 0, 0, ()),
    (4598832745090872508, 4604601073208029006, 4546042805487310338, 0, 0, ()),
)


def _codes(code):
    yield code
    for item in code.co_consts:
        if type(item) is types.CodeType:
            yield from _codes(item)


def _literal(value):
    if type(value) in (type(None), bool, int, float, str, bytes):
        return type(value), value
    if type(value) in (tuple, list):
        return type(value), tuple(_literal(item) for item in value)
    if type(value) is dict:
        return type(value), tuple((_literal(k), _literal(v)) for k, v in value.items())
    raise RuntimeError("nonliteral helper defaults")


def _build_source_artifacts(path, data):
    """The unchanged compiler/default parser, returning only immutable facts."""
    codes = {
        (c.co_qualname, c.co_firstlineno): c for c in _codes(_SOURCE_COMPILE(data, path, "exec"))
    }
    defaults = {}
    for node in ast.walk(ast.parse(data)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            line = (
                min(node.lineno, *(d.lineno for d in node.decorator_list))
                if node.decorator_list
                else node.lineno
            )
            try:
                positional = tuple(ast.literal_eval(v) for v in node.args.defaults) or None
                keyword = {
                    arg.arg: ast.literal_eval(value)
                    for arg, value in zip(node.args.kwonlyargs, node.args.kw_defaults)
                    if value is not None
                } or None
            except (ValueError, TypeError):
                continue
            defaults[node.name, line] = _literal(positional), _literal(keyword)
    return tuple(codes.items()), tuple(defaults.items())


def _source_default_state(value):
    """Freeze helper defaults without equality on an unknown object's type."""
    kind = type(value)
    if (
        kind is type(None)
        or kind is bool
        or kind is int
        or kind is float
        or kind is str
        or kind is bytes
    ):
        return kind, value
    if kind is tuple or kind is list:
        return kind, tuple(_source_default_state(item) for item in value)
    if kind is dict:
        return kind, tuple(
            (_source_default_state(key), _source_default_state(item)) for key, item in value.items()
        )
    raise RuntimeError("nonliteral source-artifact helper default")


def _source_artifact_guard():
    """Authenticate aliases before invoking compiler/parser/cache helpers."""
    if (
        _SOURCE_LOCAL_BINDINGS is not _SOURCE_LOCAL_BINDINGS_EXPECTED
        or type(_SOURCE_LOCAL_BINDINGS) is not tuple
        or _SOURCE_AST_BINDINGS is not _SOURCE_AST_BINDINGS_EXPECTED
        or type(_SOURCE_AST_BINDINGS) is not tuple
        or sys.modules.get("ast") is not _SOURCE_AST_MODULE
        or sys.modules.get("builtins") is not _SOURCE_BUILTINS_MODULE
        or sys.modules.get("collections") is not _SOURCE_COLLECTIONS_MODULE
        or ast is not _SOURCE_AST_MODULE
        or type(ast) is not types.ModuleType
        or _builtins is not _SOURCE_BUILTINS_MODULE
        or type(_builtins) is not types.ModuleType
        or _source_collections is not _SOURCE_COLLECTIONS_MODULE
        or type(_source_collections) is not types.ModuleType
        or _source_collections.deque is not _SOURCE_DEQUE
        or _builtins.compile is not _SOURCE_COMPILE
        or globals().get("compile", _SOURCE_COMPILE) is not _SOURCE_COMPILE
        or vars(ast).get("compile", _SOURCE_COMPILE) is not _SOURCE_COMPILE
        or type(_SOURCE_COMPILE) is not types.BuiltinFunctionType
        or _SOURCE_AST_PRIMITIVES is not _SOURCE_AST_PRIMITIVES_EXPECTED
        or type(_SOURCE_AST_PRIMITIVES) is not tuple
        or _SOURCE_ARTIFACTS is not _SOURCE_ARTIFACTS_EXPECTED
        or type(_SOURCE_ARTIFACTS) is not tuple
        or type(_SOURCE_CACHE_LIMIT) is not int
        or _SOURCE_CACHE_LIMIT != 16
        or type(_SOURCE_CACHE_MAX_BYTES) is not int
        or _SOURCE_CACHE_MAX_BYTES != 1 << 20
        or len(_SOURCE_ARTIFACTS) > _SOURCE_CACHE_LIMIT
    ):
        raise RuntimeError("cosmology source-artifact binding/cache drift")
    if any(vars(ast).get(name) is not value for name, value in _SOURCE_AST_PRIMITIVES):
        raise RuntimeError("cosmology source-artifact AST binding drift")
    # Check all objects/code before calling the exact-type-only default freezer.
    for namespace, bindings in (
        (globals(), _SOURCE_LOCAL_BINDINGS),
        (vars(ast), _SOURCE_AST_BINDINGS),
    ):
        for name, function, code, _defaults, _keywords in bindings:
            if namespace.get(name) is not function or function.__code__ is not code:
                raise RuntimeError("cosmology source-artifact helper drift")
    for _namespace, bindings in (
        (globals(), _SOURCE_LOCAL_BINDINGS),
        (vars(ast), _SOURCE_AST_BINDINGS),
    ):
        for _name, function, _code, defaults, keywords in bindings:
            if (
                _source_default_state(function.__defaults__),
                _source_default_state(function.__kwdefaults__),
            ) != (
                defaults,
                keywords,
            ):
                raise RuntimeError("cosmology source-artifact helper-default drift")


def _source_artifacts(path, data):
    """Exact fresh bytes+path memo; FIFO,16 entries, no mutable cached facts."""
    global _SOURCE_ARTIFACTS, _SOURCE_ARTIFACTS_EXPECTED
    # The caller authenticated all aliases before reaching this function.
    if type(path) is not str or type(data) is not bytes:
        raise RuntimeError("noncanonical source-artifact key")
    for old_path, old_data, facts in _SOURCE_ARTIFACTS:
        if path == old_path and data == old_data:
            return facts
    facts = _build_source_artifacts(path, data)
    # Larger files retain genuine uncached behavior rather than a new failure.
    if len(data) <= _SOURCE_CACHE_MAX_BYTES:
        updated = (*_SOURCE_ARTIFACTS, (path, data, facts))[-_SOURCE_CACHE_LIMIT:]
        _SOURCE_ARTIFACTS = updated
        _SOURCE_ARTIFACTS_EXPECTED = updated
    return facts


def _source_function(function, cache):
    """Fresh source bytes and live code/default comparison on every entry."""
    binding = _SOURCE_GUARD_BINDING
    if (
        binding is not _SOURCE_GUARD_BINDING_EXPECTED
        or type(binding) is not tuple
        or len(binding) != 2
        or binding[0] is not _source_artifact_guard
        or type(binding[0]) is not types.FunctionType
        or binding[0].__code__ is not binding[1]
        or binding[0].__defaults__ is not None
        or binding[0].__kwdefaults__ is not None
    ):
        raise RuntimeError("cosmology source-artifact guard drift")
    binding[0]()
    if type(function) is not types.FunctionType:
        raise RuntimeError("noncanonical reference/helper function")
    module = sys.modules.get(function.__globals__.get("__name__"))
    if module is None or function.__globals__ is not vars(module):
        raise RuntimeError("noncanonical function globals")
    if type(cache) is not dict:
        raise RuntimeError("noncanonical per-entry source cache")
    path = Path(function.__code__.co_filename)
    if path not in cache:
        data = path.read_bytes()  # Never reuse a previous entry's read/mtime/hash.
        facts = _source_artifacts(str(path), data)
        cache[path] = dict(facts[0]), dict(facts[1])
    codes, defaults = cache[path]
    code = function.__code__
    if code != codes.get((code.co_qualname, code.co_firstlineno)):
        raise RuntimeError("noncanonical reference/helper code")
    if (_literal(function.__defaults__), _literal(function.__kwdefaults__)) != defaults.get(
        (code.co_name, code.co_firstlineno)
    ):
        raise RuntimeError("noncanonical reference/helper defaults")


# These trusted bootstrap facts are created by ordinary module execution.
# Direct rebinding or in-place code/default drift refuses before helper calls.
_SOURCE_LOCAL_BINDINGS = tuple(
    (
        name,
        function,
        function.__code__,
        _source_default_state(function.__defaults__),
        _source_default_state(function.__kwdefaults__),
    )
    for name, function in (
        ("_codes", _codes),
        ("_literal", _literal),
        ("_build_source_artifacts", _build_source_artifacts),
        ("_source_default_state", _source_default_state),
        ("_source_artifact_guard", _source_artifact_guard),
        ("_source_artifacts", _source_artifacts),
        ("_source_function", _source_function),
    )
)
_SOURCE_LOCAL_BINDINGS_EXPECTED = _SOURCE_LOCAL_BINDINGS
_SOURCE_AST_BINDINGS = tuple(
    (
        name,
        function,
        function.__code__,
        _source_default_state(function.__defaults__),
        _source_default_state(function.__kwdefaults__),
    )
    for name, function in (
        (name, vars(ast)[name])
        for name in ("parse", "walk", "literal_eval", "iter_child_nodes", "iter_fields")
    )
)
_SOURCE_AST_BINDINGS_EXPECTED = _SOURCE_AST_BINDINGS
_SOURCE_AST_PRIMITIVES = tuple(
    (name, vars(ast)[name])
    for name in (
        "AST",
        "FunctionDef",
        "AsyncFunctionDef",
        "Expression",
        "Constant",
        "Tuple",
        "List",
        "Set",
        "Call",
        "Name",
        "Dict",
        "UnaryOp",
        "UAdd",
        "USub",
        "BinOp",
        "Add",
        "Sub",
        "PyCF_ONLY_AST",
        "PyCF_TYPE_COMMENTS",
    )
)
_SOURCE_AST_PRIMITIVES_EXPECTED = _SOURCE_AST_PRIMITIVES
_SOURCE_GUARD_BINDING = (_source_artifact_guard, _source_artifact_guard.__code__)
_SOURCE_GUARD_BINDING_EXPECTED = _SOURCE_GUARD_BINDING
_SOURCE_VALIDATOR = _source_function
_SOURCE_VALIDATOR_CODE = _source_function.__code__


def _function_state(function):
    return (
        id(function.__code__),
        function.__code__,
        id(function.__defaults__),
        _literal(function.__defaults__),
        id(function.__kwdefaults__),
        _literal(function.__kwdefaults__),
        tuple(id(cell.cell_contents) for cell in function.__closure__ or ()),
        function.__module__,
        function.__qualname__,
    )


def _role(function, module, qualified_name):
    if (
        type(function) is not types.FunctionType
        or function.__module__ != module
        or function.__qualname__ != qualified_name
        or function.__code__.co_qualname != qualified_name
    ):
        raise RuntimeError("noncanonical helper role: " + qualified_name)


def _public_original(value, name):
    """Require the exact Astropy7.2.4 C keyword-deprecation wrapper chain."""
    expected = (
        ((("z2",), "7.1"), (("z",), "7.0")) if name == "comoving_distance" else ((("z",), "7.0"),)
    )
    for names, since in expected:
        if (
            type(value) is not _DeprecatedKeywords
            or value.__module__ != _FLRW.__module__
            or value.__qualname__ != "FLRW." + name
            or value.names != names
            or value.since != since
            or value.wrapped is not value.__wrapped__
        ):
            raise RuntimeError("noncanonical public deprecation descriptor")
        value = value.wrapped
    _role(value, _FLRW.__module__, "FLRW." + name)
    return value


def _vector_original(function, name):
    if function.__module__ != _FLRW.__module__ or function.__qualname__ != "FLRW." + name:
        raise RuntimeError("noncanonical original integral binding")
    if name in ("_integral_comoving_distance_z1z2", "_lookback_time_integrand_scalar"):
        if hasattr(function, "__wrapped__"):
            raise RuntimeError("noncanonical distance descriptor")
        _role(function, _FLRW.__module__, "FLRW." + name)
        return [function]
    underlying = getattr(function, "__wrapped__", None)
    if type(underlying) is not types.FunctionType or underlying.__qualname__ != "FLRW." + name:
        raise RuntimeError("noncanonical vectorized integral")
    _role(underlying, _FLRW.__module__, "FLRW." + name)
    closure = dict(
        zip(
            function.__code__.co_freevars,
            (cell.cell_contents for cell in function.__closure__ or ()),
        )
    )
    if (
        set(closure) != {"func", "nin", "wrapper"}
        or closure["func"] is not underlying
        or type(closure["nin"]) is not int
        or closure["nin"] != (2 if name.endswith("_scalar") else 1)
        or closure["wrapper"] is not function
    ):
        raise RuntimeError("noncanonical vectorizer closure")
    vectorized = getattr(function, "__vectorized__", None)
    if (
        type(vectorized) is not np.vectorize
        or vectorized.pyfunc is not underlying
        or vectorized.otypes is not None
        or vectorized.cache is not False
        or type(vectorized.excluded) is not set
        or vectorized.excluded
        or vectorized.signature is not None
    ):
        raise RuntimeError("noncanonical vectorizer configuration")
    return [function, underlying]


def _runtime_supported():
    return (
        platform.python_implementation() == "CPython"
        and sys.version_info[:2] == (3, 12)
        and sys.platform.startswith("linux")
        and astropy.__version__ == "7.2.4"
        and np.__version__ == "2.5.5"
        and scipy.__version__ == "1.18.1"
    )


def _plain_array(value):
    return type(value) is np.ndarray and value.ndim == 1 and value.dtype.kind in "iuf"


def _column_bindings_intact():
    """Only exact original classes/descriptors; no instance property accesses."""
    return (
        _column_module.Column is _Column
        and _column_module.BaseColumn is _BaseColumn
        and _column_module.ColumnInfo is _ColumnInfo
        and np.ndarray is _NDARRAY
        and _NDARRAY.view is _NDARRAY_VIEW
        and all(cls.__mro__ == mro for cls, mro in _COLUMN_MROS)
        and all(
            len(vars(cls)) == len(bindings)
            and all(vars(cls).get(key, _MISSING) is value for key, value in bindings)
            for cls, bindings in _COLUMN_BINDINGS
        )
    )


def _column_array(value):
    """Certify ordinary unitless Column without reading lazy .info or .meta.

    These are sufficient entry conditions, not additional public input failures.
    Unknown keys/metadata/indices/info state use the original integral unchanged.
    """
    if type(value) is not _Column or not _column_bindings_intact():
        return False
    state = object.__getattribute__(value, "__dict__")
    if (
        type(state) is not dict
        or len(state) > 16
        or any(type(key) is not str for key in state)
        or not {"_name", "_unit", "_format", "description", "_meta", "indices", "_parent_table"}
        <= set(state)
        or not set(state)
        <= {
            "_name",
            "_unit",
            "_format",
            "description",
            "_meta",
            "indices",
            "_parent_table",
            "info",
        }
        or any(
            type(state.get(key)) not in (str, type(None))
            for key in ("_name", "_format", "description")
        )
        or state.get("_unit") is not None
        or type(state.get("_meta")) is not dict
        or state["_meta"]
        or type(state.get("indices")) is not list
        or state["indices"]
    ):
        return False
    parent = state.get("_parent_table")
    if parent is not None and (
        type(parent) is not weakref.ReferenceType or parent.__callback__ is not None
    ):
        return False
    if "info" in state:
        info = state["info"]
        if type(info) is not _ColumnInfo:
            return False
        try:
            attrs = object.__getattribute__(info, "_attrs")
            ref = object.__getattribute__(info, "_parent_ref")
            formats = object.__getattribute__(info, "_format_funcs")
        except AttributeError:
            return False
        if (
            type(attrs) is not dict
            or attrs
            or type(formats) is not dict
            or formats
            or type(ref) is not weakref.ReferenceType
            or ref.__callback__ is not None
            or ref() is not value
        ):
            return False
    dtype = value.dtype
    return (
        value.ndim == 1
        and dtype.kind in "iuf"
        and dtype.fields is None
        and dtype.subdtype is None
        and dtype.metadata is None
        and dtype.itemsize in (1, 2, 4, 8)
        and value.flags.c_contiguous
        and value.flags.aligned
    )


def _plain_endpoint(value):
    return (
        _plain_array(value)
        or type(value) in (float, np.float64)
        or (type(value) is int and value == 0)
    )


def _plain_call(kind, args, kwargs):
    if kwargs or len(args) != (3 if kind == "distance" else 2):
        return False
    if type(args[0]) is not _ReferenceClass:
        return False
    if kind != "distance":
        return _plain_array(args[1]) and args[1].size >= _engine._MIN_SIZE
    # The initial Column route is exactly scalar-zero -> one ordinary Column.
    # Other Column operations preserve their own original vectorizer semantics.
    if _column_array(args[2]):
        return (
            (type(args[1]) is int and args[1] == 0)
            or (
                type(args[1]) is float
                and _engine._pack("!d", args[1]) in (b"\x00" * 8, b"\x80" + b"\x00" * 7)
            )
        ) and args[2].size >= _engine._MIN_SIZE
    return all(_plain_endpoint(v) for v in args[1:]) and any(
        _plain_array(v) and v.size >= _engine._MIN_SIZE for v in args[1:]
    )


def _scalar_bits(value):
    if type(value) not in (float, np.float64):
        return None
    return int.from_bytes(_engine._pack("!d", float(value)), "big")


def _reference_association(model):
    """Decline altered scalar/integrand associations without reconstructing a model.

    A physics key alone does not authenticate mutable nu_y/list/argument caches.
    Coupled arbitrary changes of parameters/descriptors remain outside the stable
    validated-field domain; canonical fitted cases additionally require exact
    unchanged Main fixture bits for every normalized native physics argument.
    """
    state = vars(model)
    if any(
        name in state
        for name in (
            "_age",
            "_lookback_time",
            "_comoving_distance_z1z2",
            "_lookback_time_integrand_scalar",
            "_integral_comoving_distance_z1z2_scalar",
            *_METHODS.values(),
        )
    ):
        return False
    info = state.get("_nu_info")
    args = state.get("_inv_efunc_scalar_args")
    if type(info) is not _NeutrinoInfo or type(args) is not tuple:
        return False
    if type(info.has_massive_nu) is not bool:
        return False
    if info.has_massive_nu:
        if (
            state.get("_inv_efunc_scalar") is not _scalar.flcdm_inv_efunc
            or type(info.nu_y) is not np.ndarray
            or info.nu_y.dtype != np.dtype("float64")
            or info.nu_y.ndim != 1
            or type(info.nu_y_list) is not list
            or len(info.nu_y_list) != info.nu_y.size
            or not 0 < info.nu_y.size <= 6
            or type(info.n_massless_nu) is not int
            or not 0 <= info.n_massless_nu <= 6
            or len(args) != 6
            or args[5] is not info.nu_y_list
        ):
            return False
        ys = tuple(_scalar_bits(v) for v in info.nu_y)
        if None in ys or ys != tuple(_scalar_bits(v) for v in info.nu_y_list):
            return False
        if not np.all(np.isfinite(info.nu_y)) or not np.all((info.nu_y >= 0) & (info.nu_y <= 1e6)):
            return False
        values = (model.Om0, model.Ode0, model.Ogamma0, info.neff_per_nu)
        if tuple(_scalar_bits(v) for v in args[:4]) != tuple(_scalar_bits(v) for v in values):
            return False
        if type(args[4]) is not int or args[4] != info.n_massless_nu:
            return False
        massless = info.n_massless_nu
    else:
        if (
            state.get("_inv_efunc_scalar") is not _scalar.flcdm_inv_efunc_nomnu
            or len(args) != 3
            or info.nu_y is not None
            or info.nu_y_list is not None
        ):
            return False
        values = (model.Om0, model.Ode0, model.Ogamma0 + model.Onu0, 0.0)
        if tuple(_scalar_bits(v) for v in args) != tuple(_scalar_bits(v) for v in values[:3]):
            return False
        massless, ys = 0, ()
    bits = tuple(_scalar_bits(v) for v in values)
    if None in bits or not all(np.isfinite(v) for v in values):
        return False
    if not 0 <= values[2] <= 0.1 or not 0 <= values[3] <= 6:
        return False
    key = _engine.realization_key(model)
    if key and _engine._pack("!7d", *key) in _engine._INTEGRAL_KEYS:
        index = _engine._PHYSICS_ROWS.index(key)
        if (*bits, massless, ys) != _CANONICAL_ARGUMENT_BITS[index]:
            return False
    return True


class _Operations:
    """Per-call operations on the actual original model; no proxy model/cache."""

    def __init__(self, model, originals):
        self.model, self.originals = model, originals

    def eligible(self):
        return _engine.model_eligible(
            self.model, _ReferenceClass, acceleration_enabled
        ) and _reference_association(self.model)

    def prepare(self, z1, z2):
        if type(z2) is _Column:
            # Entry already certified metadata/source. The exact base view never
            # invokes Column finalization or creates/accesses lazy Column.info.
            z2 = _NDARRAY_VIEW(z2, type=_NDARRAY)
        key = _engine.realization_key(self.model)
        if not key or _engine._pack("!7d", *key) not in _engine._INTEGRAL_KEYS:
            return _engine.redshifts(z1, z2, _aszarr, _engine._MIN_SIZE), ()
        prepared = _engine.redshifts_tail(
            z1, z2, _aszarr, _engine._MIN_SIZE, _engine._REALIZATION_MIN_SIZE
        )
        if prepared is None:
            return None, ()
        endpoints, extended = prepared
        return endpoints, key if extended else ()

    def integrals(self, endpoints, lookback):
        return _engine.integrals(
            self.model,
            endpoints,
            lookback,
            self.eligible,
            _engine.realization_key,
            _engine._REALIZATION_MIN_SIZE,
            _engine._INTEGRAL_KEYS,
            _engine._NODES,
            _engine._WEIGHTS,
        )

    def tail(self, endpoints, lookback, key):
        return _engine.tail_integrals(
            self.model, endpoints, lookback, key, _engine._NODES, _engine._WEIGHTS
        )

    def original(self, kind, *args):
        return self.originals[kind](self.model, *args)


def _route(kind, args, operations, counts):
    """Mirror accepted local wrapper ordering, with explicit reference fallbacks."""
    model = args[0]
    accepted = operations.eligible()
    if kind == "age":
        accepted = accepted and _engine.physics_key(model) in _engine._AGE_KEYS
    endpoints, key = (
        operations.prepare(*(args[1:] if kind == "distance" else (0.0, args[1])))
        if accepted
        else (None, ())
    )
    if endpoints is None:
        counts["reference_domain_declines"] += 1
        record_dispatch(_OPERATIONS[kind], "astropy", "outside original-object scope domain")
        return operations.original(kind, *args[1:])
    if key:
        integral = operations.tail(endpoints, kind != "distance", key)
        if integral is None:
            counts["native_tail_declines"] += 1
            record_dispatch(_OPERATIONS[kind], "astropy", "native declined whole call")
            return operations.original(kind, *args[1:])
        counts["successful_native_results"] += 1
        if kind == "age":
            anchor = operations.original("age", 0.0)
            counts["reference_age_anchors"] += 1
            record_dispatch(_OPERATIONS[kind] + ".anchor", "astropy", "reference scalar age(0)")
            integral = anchor - integral
        record_dispatch(_OPERATIONS[kind], "rust", "zero-anchor extension through z=6")
        return model.hubble_distance * integral if kind == "distance" else integral
    if kind == "age":
        anchor = operations.original("age", 0.0)
        counts["reference_age_anchors"] += 1
        record_dispatch(_OPERATIONS[kind] + ".anchor", "astropy", "reference scalar age(0)")
        record_dispatch(_OPERATIONS[kind], "rust", "Astropy scalar age(0) anchor")
        result = anchor - operations.integrals(endpoints, True)
    else:
        record_dispatch(_OPERATIONS[kind], "rust")
        result = (
            model.hubble_distance * operations.integrals(endpoints, False)
            if kind == "distance"
            else operations.integrals(endpoints, True)
        )
    counts["successful_native_results"] += 1
    return result


class _CosmologyScope:
    """Single-use main-thread installation; captured-original off-context calls."""

    def __init__(self):
        self.entered = self.active = self.installed = self.restored = False
        self.owner = self.token = None
        self.counts, self.issues = Counter(), []

    def _capture(self):
        from . import _native

        if not _runtime_supported():
            raise RuntimeError(
                "accelerate_cosmology requires audited CPython3.12/Astropy7.2.4 runtime"
            )
        if _reference.FlatLambdaCDM is not _ReferenceClass:
            raise RuntimeError("original cosmology class binding drift")
        if tuple(_METHODS.items()) != (
            ("distance", "_integral_comoving_distance_z1z2"),
            ("lookback", "_integral_lookback_time"),
            ("age", "_integral_age"),
        ):
            raise RuntimeError("integral method-map drift")
        self.reference_class = _ReferenceClass
        self.methods = tuple(_METHODS.items())
        self.context = _CONTEXT
        self.originals = {}
        functions = []
        for kind, name in _METHODS.items():
            if name in vars(_ReferenceClass):
                raise RuntimeError("original integral own-slot binding already differs")
            original = vars(_FLRW)[name]
            if inspect.getattr_static(_ReferenceClass, name) is not original:
                raise RuntimeError("original integral inheritance differs")
            functions.extend(_vector_original(original, name))
            self.originals[kind] = original
        self.publics = {
            name: vars(_FLRW)[name] for name in ("age", "lookback_time", "comoving_distance")
        }
        self.integrands = {
            name: inspect.getattr_static(_ReferenceClass, name)
            for name in (
                "_lookback_time_integrand_scalar",
                "_integral_comoving_distance_z1z2_scalar",
            )
        }
        for name, function in self.integrands.items():
            functions.extend(_vector_original(function, name))
        self.public_underlying = {}
        for name, descriptor in self.publics.items():
            underlying = _public_original(descriptor, name)
            functions.append(underlying)
            self.public_underlying[name] = underlying
        for name in (
            "redshifts",
            "redshifts_tail",
            "integrals",
            "tail_integrals",
            "realization_key",
            "physics_key",
            "model_eligible",
        ):
            function = getattr(_engine, name)
            _role(function, _engine.__name__, name)
            functions.append(function)
        for name in ("acceleration_enabled", "record_dispatch"):
            _role(globals()[name], "rastropy._config", name)
        _role(_aszarr, "astropy.cosmology._src.utils", "aszarr")
        functions.extend(
            (
                acceleration_enabled,
                record_dispatch,
                _aszarr,
                _plain_array,
                _plain_endpoint,
                _plain_call,
                _route,
                _runtime_supported,
            )
        )
        functions.extend((_scalar_bits, _reference_association))
        functions.extend(_COLUMN_FUNCTIONS)
        for name in (
            "_plain_array",
            "_plain_endpoint",
            "_plain_call",
            "_route",
            "_runtime_supported",
            "_scalar_bits",
            "_reference_association",
            "_public_original",
            "_vector_original",
            "_column_array",
            "_column_bindings_intact",
        ):
            function = globals()[name]
            _role(function, __name__, name)
            functions.append(function)
        for name in ("__init__", "eligible", "prepare", "integrals", "tail", "original"):
            function = vars(_Operations)[name]
            _role(function, __name__, "_Operations." + name)
            functions.append(function)
        cache = {}
        self.states = []
        validate = _SOURCE_VALIDATOR
        if (
            validate is not _source_function
            or type(validate) is not types.FunctionType
            or validate.__code__ is not _SOURCE_VALIDATOR_CODE
            or validate.__defaults__ is not None
            or validate.__kwdefaults__ is not None
        ):
            raise RuntimeError("cosmology source-artifact validator drift")
        for function in dict.fromkeys(functions):
            validate(function, cache)
            self.states.append((function, _function_state(function)))
        self.native = _native
        self.engine = _engine
        self.package = sys.modules.get("rastropy")
        if (
            self.package is None
            or sys.modules.get("rastropy._native") is not self.native
            or vars(self.package).get("_native") is not self.native
            or sys.modules.get("rastropy._cosmology_integrals") is not self.engine
            or vars(self.package).get("_cosmology_integrals") is not self.engine
        ):
            raise RuntimeError("native/engine module namespace differs")
        self.scalar_bindings = {
            name: getattr(_scalar, name) for name in ("flcdm_inv_efunc", "flcdm_inv_efunc_nomnu")
        }
        for name, function in self.scalar_bindings.items():
            if function.__name__ != name or function.__module__ != _scalar.__name__:
                raise RuntimeError("noncanonical scalar integrand role")
        self.admission_bits = _CANONICAL_ARGUMENT_BITS
        self.native_bindings = {
            name: getattr(_native, name)
            for name in (
                "flcdm_integrals",
                "flcdm_realization_integrals",
                "flcdm_zero_tail_integrals",
            )
        }
        for name, function in self.native_bindings.items():
            if type(function) is not types.BuiltinFunctionType or function.__name__ != name:
                raise RuntimeError("noncanonical native integral binding")
        self.engine_bindings = {
            name: value
            for name, value in vars(_engine).items()
            if type(value) is types.FunctionType
            or name
            in (
                "np",
                "_NODES",
                "_WEIGHTS",
                "_pack",
                "_INTEGRAL_KEYS",
                "_AGE_KEYS",
                "_PHYSICS_ROWS",
                "_MIN_SIZE",
                "_REALIZATION_MIN_SIZE",
            )
        }
        if _engine._MIN_SIZE != 32 or _engine._REALIZATION_MIN_SIZE != 4096:
            raise RuntimeError("shared integral threshold drift")
        if (_engine._NODES.tobytes(), _engine._WEIGHTS.tobytes()) != _engine._NODE_BYTES:
            raise RuntimeError("quadrature configuration changed before entry")
        self.nodes_state = self._nodes_state()

    def _nodes_state(self):
        return tuple(
            (id(v), v.dtype.str, v.shape, v.strides, v.tobytes())
            for v in (_engine._NODES, _engine._WEIGHTS)
        )

    def _check(self, *, require_context=True):
        if (
            _ACTIVE is not self
            or not self.active
            or threading.get_ident() != self.owner
            or _CONTEXT is not self.context
            or _ReferenceClass is not self.reference_class
            or tuple(_METHODS.items()) != self.methods
            or (require_context and _CONTEXT.get() is not self)
            or type(self) is not _CosmologyScope
            or not _runtime_supported()
        ):
            raise RuntimeError("original-cosmology scope owner/context/runtime drift")
        if _reference.FlatLambdaCDM is not _ReferenceClass:
            raise RuntimeError("original class binding drift")
        if (
            _engine is not self.engine
            or sys.modules.get("rastropy._native") is not self.native
            or vars(self.package).get("_native") is not self.native
            or sys.modules.get("rastropy._cosmology_integrals") is not self.engine
            or vars(self.package).get("_cosmology_integrals") is not self.engine
        ):
            raise RuntimeError("native/engine module namespace drift")
        if (
            _CANONICAL_ARGUMENT_BITS is not self.admission_bits
            or any(
                getattr(_scalar, name) is not value for name, value in self.scalar_bindings.items()
            )
            or any(
                inspect.getattr_static(_ReferenceClass, name) is not value
                for name, value in self.integrands.items()
            )
        ):
            raise RuntimeError("original integrand association binding drift")
        for kind, name in _METHODS.items():
            if vars(_FLRW).get(name) is not self.originals[kind]:
                raise RuntimeError("original base integral drift")
            expected = self.wrappers[kind] if self.installed else _MISSING
            if vars(_ReferenceClass).get(name, _MISSING) is not expected:
                raise RuntimeError("owned integral descriptor drift")
            _vector_original(self.originals[kind], name)
        if any(vars(_FLRW).get(name) is not value for name, value in self.publics.items()):
            raise RuntimeError("original public method drift")
        if any(
            _public_original(value, name) is not self.public_underlying[name]
            for name, value in self.publics.items()
        ):
            raise RuntimeError("original public deprecation association drift")
        if any(_function_state(f) != state for f, state in self.states):
            raise RuntimeError("reference/helper code or defaults drift")
        if any(_function_state(f) != state for f, state in self.wrapper_states):
            raise RuntimeError("scope wrapper code or defaults drift")
        if any(getattr(_engine, name) is not value for name, value in self.engine_bindings.items()):
            raise RuntimeError("shared engine binding drift")
        if self._nodes_state() != self.nodes_state:
            raise RuntimeError("quadrature array drift")
        if any(
            getattr(self.native, name) is not value for name, value in self.native_bindings.items()
        ):
            raise RuntimeError("native integral binding drift")

    def _wrapper(self, kind):
        original, scope = self.originals[kind], self

        @functools.wraps(original)
        def wrapped(*args, **kwargs):
            if (
                not scope.active
                or threading.get_ident() != scope.owner
                or scope.context.get() is not scope
            ):
                return original(*args, **kwargs)
            scope._check()
            scope.counts["owner_integral_calls"] += 1
            if not acceleration_enabled() or not _plain_call(kind, args, kwargs):
                scope.counts["reference_call_or_policy_declines"] += 1
                record_dispatch(_OPERATIONS[kind], "astropy", "call shape or backend declined")
                return original(*args, **kwargs)
            if kind == "distance" and type(args[2]) is _Column:
                scope.counts["certified_column_distance_calls"] += 1
                scope.counts["certified_column_rows"] += args[2].size
            return _route(kind, args, _Operations(args[0], scope.originals), scope.counts)

        return wrapped

    def _restore_owned(self):
        for kind, name in self.methods:
            current = vars(self.reference_class).get(name, _MISSING)
            if current is self.wrappers[kind]:
                delattr(self.reference_class, name)
            elif current is not _MISSING:
                self.issues.append("foreign descriptor retained: " + name)
        self.installed = False
        self.restored = all(
            name not in vars(self.reference_class)
            and inspect.getattr_static(self.reference_class, name) is self.originals[kind]
            for kind, name in self.methods
        )

    def __enter__(self):
        global _ACTIVE
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("main-thread original-cosmology installation required")
        with _LOCK:
            if type(self) is not _CosmologyScope or self.entered or _ACTIVE is not None:
                raise RuntimeError("nested/reused/stale original-cosmology scope rejected")
            self._capture()
            self.wrappers = {kind: self._wrapper(kind) for kind in _METHODS}
            self.wrapper_states = tuple((f, _function_state(f)) for f in self.wrappers.values())
            self.owner = threading.get_ident()
            token = None
            try:
                token = self.context.set(self)
                self.token = token
                self.entered = self.active = True
                _ACTIVE = self
                if acceleration_enabled():
                    for kind, name in _METHODS.items():
                        setattr(_ReferenceClass, name, self.wrappers[kind])
                    self.installed = True
                self._check()
                return self
            except BaseException:
                # Roll back in-frame setup exceptions, including partial assignment.
                # External return callbacks/arbitrary asynchronous atomicity excluded.
                try:
                    self._restore_owned()
                except BaseException as cleanup:
                    self.issues.append("entry binding cleanup: " + repr(cleanup))
                if _ACTIVE is self:
                    _ACTIVE = None
                if token is not None:
                    try:
                        self.context.reset(token)
                    except BaseException as cleanup:
                        self.issues.append("entry Context cleanup: " + repr(cleanup))
                self.token = self.owner = None
                self.entered = self.active = self.installed = False
                raise

    def __exit__(self, kind, value, traceback):
        global _ACTIVE
        with _LOCK:
            if not self.active or _ACTIVE is not self or threading.get_ident() != self.owner:
                raise RuntimeError("inactive/foreign original-cosmology exit rejected")
            try:
                self.context.reset(self.token)
            except (ValueError, RuntimeError) as error:
                raise RuntimeError("exit must occur in the entering Context") from error
            problem = None
            try:
                self._check(require_context=False)
            except BaseException as error:
                problem = error
                self.issues.append(str(error))
            finally:
                self._restore_owned()
                self.active = False
                self.token = None
                if _ACTIVE is self:
                    _ACTIVE = None
            if not self.restored and problem is None:
                problem = RuntimeError("original integral inheritance restoration conflict")
            if problem is not None and kind is None:
                raise problem
        return False

    def snapshot(self):
        return {
            "entered": self.entered,
            "active": self.active,
            "installed": self.installed,
            "restored": self.restored,
            "counts": dict(self.counts),
            "issues": list(self.issues),
            "full_state_equivalence_proven": False,
            "numerical_equivalence": "bounded_empirical_tolerances_only",
        }
