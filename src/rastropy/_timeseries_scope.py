# ruff: noqa: E402
"""Explicit original-Astropy downsample helper acceleration, no import-time patch.

Public scopes admit explicit NumPy nanmean, nanmedian, nanstd and nanvar callbacks.
A private default_mean flag additionally replaces default-mean preparation;
its NumPy division/NaN/masked reconstruction and all time/bin work stay original.
Finite fixtures validate selected behavior; full FENV/private-state,
allocation/refcount/GC and reflection equivalence are not claimed.
"""

if "_DOWNSAMPLE_SCOPE_INITIALIZED" in globals():
    raise RuntimeError("downsampling ownership module cannot be reloaded")
_DOWNSAMPLE_SCOPE_INITIALIZED = True

import _warnings
import functools
import hashlib
import os
import re
import struct
import sys
import threading
import types
import warnings
import weakref
from collections import Counter
from contextvars import ContextVar
from pathlib import Path

import astropy as _astropy
import astropy.timeseries as _timeseries
import numpy as np
from astropy import logger as _logger_module
from astropy.table import column as _column
from astropy.timeseries import downsample as _downsample
from astropy.utils import data_info as _data_info
from astropy.utils.masked import core as _masked_core
from astropy.utils.metadata import core as _metadata
from numpy._core import _ufunc_config as _ufunc_config
from numpy._core import shape_base as _shape_base
from numpy.lib import _function_base_impl as _function_base
from numpy.lib import _nanfunctions_impl as _nanfunctions

from . import _ephemeris as _epv

_MODULE, _NATIVE = sys.modules[__name__], _epv.native
_ORIGINAL = vars(_downsample)["reduceat"]
_AGGREGATE = vars(_downsample)["aggregate_downsample"]
_DEFAULT_MEAN = vars(_downsample)["nanmean_reduceat"]
_RELATIVE = vars(_downsample)["_to_relative_longdouble"]
_MEAN, _MEDIAN, _NOVALUE = np.nanmean, np.nanmedian, np._NoValue
_STD, _VAR = np.nanstd, np.nanvar
_STD_IMPLEMENTATION, _VAR_IMPLEMENTATION = _STD.__wrapped__, _VAR.__wrapped__
_MEAN_IMPLEMENTATION, _MEDIAN_IMPLEMENTATION = _MEAN.__wrapped__, _MEDIAN.__wrapped__
_DIFF, _DIFF_IMPLEMENTATION = np.diff, np.diff.__wrapped__
_NATIVE_FUNCTIONS = tuple(
    (name, vars(_NATIVE).get(name))
    for name in ("segmented_nan_reduce_f32", "segmented_nan_reduce_f64")
)
_STATE_FUNCTIONS = tuple(
    (name, vars(_NATIVE).get(name))
    for name in ("_pnm_state_supported", "_pnm_capture_state", "_pnm_state_key")
)
_EXPECTED_NATIVE, _EXPECTED_STATE = _NATIVE_FUNCTIONS, _STATE_FUNCTIONS
_STATE_RESTORE_BINDING = ("_pnm_restore_state", vars(_NATIVE).get("_pnm_restore_state"))
_EXPECTED_STATE_RESTORE = _STATE_RESTORE_BINDING
_GUARD_CAPTURE, _GUARD_RESTORE = _EXPECTED_STATE[1][1], _EXPECTED_STATE_RESTORE[1]
_GUARD_BUILTIN_TYPE, _GUARD_MODULE_TYPE = types.BuiltinFunctionType, types.ModuleType
_GUARD_MODULES = sys.modules
_GUARD_OS, _GUARD_ENV = os, vars(os).get("environ")
_GUARD_ENV_CLASS = vars(os).get("_Environ")
_GUARD_ENV_FIELDS = frozenset(("encodekey", "decodekey", "encodevalue", "decodevalue", "_data"))
_GUARD_ENV_METHODS = tuple(
    (owner, name, fn, fn.__code__ if type(fn) is types.FunctionType else None)
    for owner in (_GUARD_ENV_CLASS.__mro__ if isinstance(_GUARD_ENV_CLASS, type) else ())
    for name in ("get", "__getitem__", "__getattribute__")
    if (fn := vars(owner).get(name)) is not None
)
_GUARD_ENV_RESOLVED = tuple(
    (name, getattr(_GUARD_ENV_CLASS, name))
    for name in ("get", "__getitem__", "__getattribute__")
    if isinstance(_GUARD_ENV_CLASS, type)
)
_GUARD_ENV_ENCODERS = tuple(
    (
        name,
        fn,
        fn.__code__,
        fn.__defaults__,
        fn.__kwdefaults__,
        fn.__closure__,
        tuple(cell.cell_contents for cell in (fn.__closure__ or ())),
    )
    for name, fn in (
        tuple(vars(_GUARD_ENV).items()) if type(_GUARD_ENV) is _GUARD_ENV_CLASS else ()
    )
    if type(name) is str and name != "_data" and type(fn) is types.FunctionType
)
_DEFAULT_NATIVE_BINDING = ("default_nanmean_prepare", vars(_NATIVE).get("default_nanmean_prepare"))
_EXPECTED_DEFAULT_NATIVE = _DEFAULT_NATIVE_BINDING
_GET_DATA_MASK = vars(_downsample)["get_data_and_mask"]
_MASKED, _MASKED_ARRAY = _masked_core.Masked, _masked_core.MaskedNDArray
_BOOL = np.dtype(bool)
_BOOL_TRANSLATION = bytes([0, 0] + [1] * 254)
_MASK_CLASS_SEALS = tuple(
    (cls, tuple(vars(cls).items()))
    for cls in _MASKED_ARRAY.__mro__
    if cls not in (np.ndarray, object)
)
_MASK_MRO = _MASKED_ARRAY.__mro__
_EXPECTED_ORIGINAL = _ORIGINAL
_ARRAY, _INTP, _F32, _F64 = np.ndarray, np.dtype(np.intp), np.dtype("f4"), np.dtype("f8")
_COLUMN, _BASE_COLUMN = _column.Column, _column.BaseColumn
_COLUMN_INFO, _DATA_INFO = _column.ColumnInfo, _data_info.DataInfo
_META_TYPE = _metadata.MetaData
_COLUMN_SHIM = _column._ColumnGetitemShim
_COLUMN_GETITEM = vars(_COLUMN_SHIM)["__getitem__"]
_COLUMN_MIXINS = sys.modules["astropy.table._column_mixins"]
_COLUMN_META = vars(_BASE_COLUMN)["meta"]
_COLUMN_INFO_DESCRIPTOR = vars(_BASE_COLUMN)["info"]
_INFO_ATTRS = vars(_DATA_INFO)["_attrs"]
_INFO_PARENT = vars(_DATA_INFO)["_parent_ref"]
_VIEW, _ASTYPE = np.ndarray.view, np.ndarray.astype
_EXPECTED_VIEW, _EXPECTED_ASTYPE = _VIEW, _ASTYPE
_DISPATCHER = _epv._ArrayFunctionDispatcher
_COPY_ARRAY, _GETBUF = np.array, np.getbufsize
_EXPECTED_COPY_ARRAY, _EXPECTED_GETBUF = _COPY_ARRAY, _GETBUF
_GETLOCAL = _epv._MONITOR_GETLOCAL
_REGEX = re.Pattern
_WARN = warnings.warn
_WARN_SHOW, _WARN_SHOW_ORIG = warnings.showwarning, warnings._showwarning_orig
_LOGGER, _LOGGER_TYPE = _astropy.log, _logger_module.AstropyLogger
_LOGGER_SHOW = vars(_LOGGER_TYPE)["_showwarning"]
_WARN_MESSAGE, _WARN_MESSAGE_CODE = warnings._showwarnmsg, warnings._showwarnmsg.__code__
_WARNING_CLASS = warnings.WarningMessage
_WARNING_IMPL_CODE = None
_CONTEXT = ContextVar("rastropy_downsample_owner", default=None)
_INSTALL, _ACTIVE = threading.Lock(), None
_EPV_FUNCTIONS = tuple(
    (name, vars(_epv)[name], vars(_epv)[name].__code__)
    for name in ("_guards", "_runtime_supported", "_disabled", "_code")
)
_NP_BINDINGS = tuple(
    (name, vars(np)[name])
    for name in (
        "nanmean",
        "nanmedian",
        "nanstd",
        "nanvar",
        "sqrt",
        "multiply",
        "array",
        "asarray",
        "asanyarray",
        "block",
        "getbufsize",
        "isnan",
        "sum",
        "mean",
        "median",
        "divide",
        "copyto",
        "_NoValue",
        "maximum",
        "add",
        "nan",
        "empty",
        "dtype",
        "diff",
        "subtract",
        "concatenate",
        "broadcast_to",
        "bool",
        "bool_",
        "intp",
        "float32",
        "float64",
    )
)
_SOURCE_DIGESTS = {
    _function_base: "6b892b2733cdd036443c360cbf5ff702f62e2b37affe7a541c424236d8f18a27",
    _masked_core: "ec27d5618922b4ced1c770d68fbe0d6728bb66adaf8a30e35b2068bb8da816ce",
    _logger_module: "151c4c402944e60cb11fa40216535c7c1d87a40a9a775bcacfb1e8a156f2d423",
    warnings: "6405e281882932205eae641b2d31fba7776f94517a206d289465a1caffbf310e",
    _column: "f6a4eb48842c1373ba0254a37edd5de299b7be3325f6d6b65ba838b38702b14b",
    _data_info: "5172b1ef7a80915ae813cd7da90768477c84db2f7ca2540f7fffcdad51e84c95",
    _metadata: "55f20f458f756967a6aa7eecab81cbea5c79a7202ab3d12598d4d0ae6a474cbf",
    _downsample: "8264807e647dc498bd4c953a196b92a524a4ed64bc91c10aa14cf4c25797211c",
    _nanfunctions: "22a32f1aa86e0ae4ca20e2f8890394448bd1dcbabb4f25052b8a31e1466b9a13",
    _ufunc_config: "0e938bb63600619bfe9028e8f285f9ddcd925b62d0220690ec4a650a48ac45a5",
    _shape_base: "1d6e897dfdb7edf2d71e8ed75254a6e7106b1a947592f88d91af96d1ad2c469e",
}
_SOURCE_FUNCTIONS = (
    _DIFF_IMPLEMENTATION,
    _GET_DATA_MASK,
    _MASKED.__new__,
    _MASKED._get_masked_instance.__func__,
    _MASKED._get_masked_cls.__func__,
    _MASKED.mask.fget,
    _MASKED.mask.fset,
    _MASKED_ARRAY.from_unmasked.__func__,
    _MASKED_ARRAY._get_masked_cls.__func__,
    _MASKED_ARRAY.unmasked.fget,
    _MASKED_ARRAY.shape.fget,
    _MASKED_ARRAY.__array_finalize__,
    _WARN_SHOW_ORIG,
    _LOGGER_SHOW,
    _WARN_MESSAGE,
    _BASE_COLUMN.__array_finalize__,
    _BASE_COLUMN.__array_wrap__,
    _BASE_COLUMN.copy,
    _BASE_COLUMN._copy_groups,
    _BASE_COLUMN._copy_attrs,
    _BASE_COLUMN.name.fget,
    _BASE_COLUMN.name.fset,
    _BASE_COLUMN.unit.fget,
    _BASE_COLUMN.unit.fset,
    _BASE_COLUMN.parent_table.fget,
    _BASE_COLUMN.parent_table.fset,
    _BASE_COLUMN.data.fget,
    _META_TYPE.__get__,
    _META_TYPE.__set__,
    _META_TYPE.default_factory.fget,
    _DATA_INFO.__get__,
    _DATA_INFO.__set__,
    _DATA_INFO.__init__,
    _ORIGINAL,
    _AGGREGATE,
    _DEFAULT_MEAN,
    _RELATIVE,
    _MEAN.__wrapped__,
    _MEDIAN.__wrapped__,
    _STD.__wrapped__,
    _VAR.__wrapped__,
    _nanfunctions._copyto,
    np.block.__wrapped__,
    _GETBUF,
    _nanfunctions._replace_nan,
    _nanfunctions._divide_by_count,
    _nanfunctions._remove_nan_1d,
    _nanfunctions._nanmedian1d,
    _nanfunctions._nanmedian,
)
_METHOD_BINDINGS = tuple(
    (module, name, vars(module)[name])
    for module, names in (
        (
            _BASE_COLUMN,
            (
                "__array_finalize__",
                "__array_wrap__",
                "_copy_attrs",
                "copy",
                "_copy_groups",
                "name",
                "unit",
                "parent_table",
                "data",
                "meta",
                "info",
            ),
        ),
        (_masked_core, ("Masked", "MaskedNDArray", "get_data_and_mask", "np")),
        (
            _function_base,
            ("diff", "np", "asanyarray", "normalize_axis_index", "subtract", "not_equal"),
        ),
        (_metadata, ("deepcopy", "is_dataclass")),
        (_data_info, ("deepcopy",)),
        (_META_TYPE, ("__get__", "__set__", "default_factory")),
        (_DATA_INFO, ("__get__", "__set__", "__init__", "_attrs", "_parent_ref")),
        (
            _column,
            (
                "Column",
                "BaseColumn",
                "BaseColumnInfo",
                "ColumnInfo",
                "_ColumnGetitemShim",
                "np",
                "MetaData",
                "deepcopy",
            ),
        ),
        (
            _downsample,
            (
                "aggregate_downsample",
                "nanmean_reduceat",
                "get_data_and_mask",
                "Masked",
                "AstropyUserWarning",
                "_to_relative_longdouble",
                "np",
                "pairwise",
                "TimeSeries",
                "BinnedTimeSeries",
                "Time",
                "TimeDelta",
            ),
        ),
        (
            _nanfunctions,
            (
                "nanmean",
                "nanmedian",
                "nanstd",
                "nanvar",
                "_copyto",
                "np",
                "warnings",
                "_replace_nan",
                "_divide_by_count",
                "_remove_nan_1d",
                "_nanmedian1d",
                "_nanmedian",
            ),
        ),
    )
    for name in names
)
_FUNCTION_STATES = tuple(
    (fn, fn.__code__, fn.__defaults__, fn.__kwdefaults__, tuple((fn.__kwdefaults__ or {}).items()))
    for fn in _SOURCE_FUNCTIONS
)


class ScopeError(RuntimeError):
    pass


def _constant(value):
    if type(value) is types.CodeType:
        return ("code", _code(value))
    if value is Ellipsis:
        return ("ellipsis",)
    if type(value) in (str, bytes, int, bool, type(None)):
        return (type(value).__name__, value)
    if type(value) is float:
        return ("float", struct.pack(">d", value))
    if type(value) is tuple:
        return ("tuple", tuple(_constant(item) for item in value))
    if type(value) is frozenset:
        return ("frozenset", frozenset(_constant(item) for item in value))
    raise ValueError("unknown downsampling code constant")


def _code(code):
    fields = (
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
    return tuple(getattr(code, key) for key in fields) + (
        tuple(_constant(item) for item in code.co_consts),
    )


def _source_matches():
    global _WARNING_IMPL_CODE
    try:
        maps = {}
        for module, expected in _SOURCE_DIGESTS.items():
            path = Path(module.__file__)
            body = path.read_bytes()
            if hashlib.sha256(body).hexdigest() != expected:
                return False
            codes = {}

            def visit(code):
                codes[(code.co_qualname, code.co_firstlineno)] = code
                for item in code.co_consts:
                    if type(item) is types.CodeType:
                        visit(item)

            visit(compile(body, str(path), "exec", dont_inherit=True))
            maps[module.__name__] = codes
        _WARNING_IMPL_CODE = next(
            code
            for (qualname, _), code in maps[warnings.__name__].items()
            if qualname == "_showwarnmsg_impl"
        )
        for fn in _SOURCE_FUNCTIONS:
            if type(fn) is not types.FunctionType:
                return False
            owner = next(
                (module for module in _SOURCE_DIGESTS if fn.__globals__ is vars(module)), None
            )
            if owner is None or _code(fn.__code__) != _code(
                maps[owner.__name__][(fn.__code__.co_qualname, fn.__code__.co_firstlineno)]
            ):
                return False
        return (
            hashlib.sha256(Path(_COLUMN_MIXINS.__file__).read_bytes()).hexdigest()
            == "dddb967875942c5a72b7c3086112679945a2f0e4dc86334c9c4c417cc254ee28"
            and type(_COLUMN_GETITEM) in (types.MethodDescriptorType, types.WrapperDescriptorType)
            and _COLUMN_GETITEM.__objclass__ is _COLUMN_SHIM
            and type(_COLUMN_META) is _META_TYPE
            and type(_COLUMN_INFO_DESCRIPTOR) is _COLUMN_INFO
            and type(_MEAN) is _DISPATCHER
            and type(_MEDIAN) is _DISPATCHER
            and all(
                type(f) is _DISPATCHER
                and f.__wrapped__.__defaults__ == (None, None, None, 0, _NOVALUE)
                and f.__wrapped__.__kwdefaults__
                == {"where": _NOVALUE, "mean": _NOVALUE, "correction": _NOVALUE}
                for f in (_STD, _VAR)
            )
            and _ORIGINAL.__defaults__ is None
            and _ORIGINAL.__kwdefaults__ is None
            and tuple(_AGGREGATE.__kwdefaults__)
            == ("time_bin_size", "time_bin_start", "time_bin_end", "n_bins", "aggregate_func")
            and all(value is None for value in _AGGREGATE.__kwdefaults__.values())
            and all(
                x is y for x, y in zip(_MEAN.__wrapped__.__defaults__, (None, None, None, _NOVALUE))
            )
            and _MEAN.__wrapped__.__kwdefaults__ == {"where": _NOVALUE}
            and all(
                x is y
                for x, y in zip(_MEDIAN.__wrapped__.__defaults__, (None, None, False, _NOVALUE))
            )
        )
    except Exception:
        return False


_SOURCE_OK = _source_matches()


def _keywords_same(mapping, items):
    if mapping is None:
        return not items
    return (
        type(mapping) is dict
        and len(mapping) == len(items)
        and all(type(name) is str for name in mapping)
        and all(name in mapping and mapping[name] is value for name, value in items)
    )


def _native_binding(name, fn):
    return (
        type(fn) is types.BuiltinFunctionType
        and fn.__self__ is _NATIVE
        and fn.__module__ == "rastropy._native"
        and fn.__name__ == name
        and fn.__qualname__ == name
        and vars(_NATIVE).get(name) is fn
    )


def _runtime_supported():
    return (
        _SOURCE_OK
        and sys.modules.get(__name__) is _MODULE
        and sys.modules.get("astropy.timeseries.downsample") is _downsample
        and vars(_timeseries).get("downsample") is _downsample
        and _ORIGINAL is _EXPECTED_ORIGINAL
        and _COPY_ARRAY is _EXPECTED_COPY_ARRAY
        and _GETBUF is _EXPECTED_GETBUF
        and _GETLOCAL is _epv._MONITOR_GETLOCAL
        and _VIEW is _EXPECTED_VIEW
        and _ASTYPE is _EXPECTED_ASTYPE
        and np.ndarray.view is _EXPECTED_VIEW
        and np.ndarray.astype is _EXPECTED_ASTYPE
        and sys.modules.get("astropy.table._column_mixins") is _COLUMN_MIXINS
        and vars(_COLUMN_SHIM).get("__getitem__") is _COLUMN_GETITEM
        and _NATIVE_FUNCTIONS is _EXPECTED_NATIVE
        and _STATE_FUNCTIONS is _EXPECTED_STATE
        and all(
            vars(_epv).get(name) is fn and fn.__code__ is code for name, fn, code in _EPV_FUNCTIONS
        )
        and all(_native_binding(name, fn) for name, fn in (*_EXPECTED_NATIVE, *_EXPECTED_STATE))
        and _EPV_FUNCTIONS[1][1]()
    )


def _numeric_policy():
    supported, capture, key = (fn for _, fn in _EXPECTED_STATE)
    if supported() is not True:
        return False
    state = capture()
    if state is None:
        return False
    image = key(state)
    return (
        type(image) is bytes
        and len(image) == 46
        and image[:10] == b"PNM-FENV1\0"
        and int.from_bytes(image[10:12], "little") == 0x037F
        and int.from_bytes(image[38:42], "little") & 0xFFC0 == 0x1F80
    )


def _warnings_ordinary(*, _default_mean=False):
    # A custom warning callback/filter can mutate later groups. Such calls must
    # run the whole original loop rather than use already-computed native rows.
    if (
        type(_WARN) is not types.BuiltinFunctionType
        or vars(_warnings).get("warn") is not _WARN
        or warnings.warn is not _WARN
        or _WARN.__name__ != "warn"
        or _WARN.__module__ != "_warnings"
        or warnings._showwarning_orig is not _WARN_SHOW_ORIG
        or warnings._showwarnmsg is not _WARN_MESSAGE
        or _WARN_MESSAGE.__code__ is not _WARN_MESSAGE_CODE
        or warnings.WarningMessage is not _WARNING_CLASS
        or type(warnings.filters) is not list
    ):
        return False
    show = warnings.showwarning
    if show is not _WARN_SHOW_ORIG and not (
        type(show) is types.MethodType
        and type(_LOGGER) is _LOGGER_TYPE
        and _astropy.log is _LOGGER
        and sys.modules.get("astropy.logger") is _logger_module
        and vars(_logger_module).get("AstropyLogger") is _LOGGER_TYPE
        and vars(_LOGGER_TYPE).get("_showwarning") is _LOGGER_SHOW
        and show.__self__ is _LOGGER
        and show.__func__ is _LOGGER_SHOW
        and vars(_LOGGER).get("_showwarning_orig") is _WARN_SHOW_ORIG
    ):
        return False
    impl = warnings._showwarnmsg_impl
    if not (
        (
            type(impl) is types.FunctionType
            and impl.__module__ == "warnings"
            and impl.__qualname__ == "_showwarnmsg_impl"
            and impl.__globals__ is vars(warnings)
            and _code(impl.__code__) == _code(_WARNING_IMPL_CODE)
        )
        or (
            type(impl) is types.BuiltinMethodType
            and type(impl.__self__) is list
            and impl.__name__ == "append"
        )
    ):
        return False
    for item in warnings.filters:
        if type(item) is not tuple or len(item) != 5:
            return False
        action, message, category, module, line = item
        if (
            type(action) is not str
            or action not in ("error", "ignore", "always", "default", "module", "once")
            # The builtin warning engine also uses exact strings for -W and
            # the default __main__ module filter. Both exact str and Pattern
            # avoid user-defined match callbacks; subclasses remain outside.
            or (message is not None and type(message) not in (str, _REGEX))
            or not (
                (type(category) is type and issubclass(category, Warning))
                or (
                    _default_mean
                    and type(category) is tuple
                    and len(category) == 2
                    and category[0] is RuntimeWarning
                    and category[1] is _downsample.AstropyUserWarning
                )
            )
            or (module is not None and type(module) not in (str, _REGEX))
            or type(line) is not int
        ):
            return False
    return True


def _registry_safe():
    registry = vars(_downsample).get("__warningregistry__")
    if registry is None:
        return True
    if type(registry) is not dict:
        return False
    for name, value in registry.items():
        if type(name) is str and name == "version":
            if type(value) is not int:
                return False
        elif not (
            type(name) is tuple
            and len(name) == 3
            and type(name[0]) is str
            and type(name[1]) is type
            and name[1] is RuntimeWarning
            and type(name[2]) is int
            and value is True
        ):
            return False
    return True


def _official_ignore():
    # Exact leading filter authored by Astropy's selected Kepler analysis page.
    # Broader ignore rules, custom callbacks and the explicit nanmean path do
    # not gain all-NaN admission from this special case.
    filters = warnings.filters
    if type(filters) is not list or not filters or not _registry_safe():
        return None
    entry = filters[0]
    if type(entry) is not tuple or len(entry) != 5:
        return None
    action, message, category, module, line = entry
    if not (
        type(action) is str
        and action == "ignore"
        and type(message) is _REGEX
        and message.pattern == "All-NaN slice encountered"
        and message.flags == 34
        and category is Warning
        and module is None
        and type(line) is int
        and line == 0
    ):
        return None
    return filters, tuple(filters)


def _filters_unchanged(snapshot):
    filters, items = snapshot
    return (
        warnings.filters is filters
        and len(filters) == len(items)
        and all(value is expected for value, expected in zip(filters, items))
    )


def _guard_ambient_ready(scope):
    # Inside the compensated span, reject exotic objects without invoking
    # their methods, codecs or user comparisons. Only read-only admission runs.
    if (
        _SOURCE_OK is not True
        or type(sys) is not types.ModuleType
        or vars(sys).get("modules") is not _GUARD_MODULES
        or type(_GUARD_MODULES) is not dict
        or _GUARD_MODULES.get(__name__) is not _MODULE
        or _GUARD_MODULES.get("rastropy._native") is not _NATIVE
        or type(_NATIVE) is not types.ModuleType
        or type(_epv) is not types.ModuleType
        or type(_MODULE) is not types.ModuleType
        or vars(_MODULE) is not globals()
        or vars(_epv).get("native") is not _NATIVE
        or _STATE_FUNCTIONS is not _EXPECTED_STATE
        or _STATE_RESTORE_BINDING is not _EXPECTED_STATE_RESTORE
        or any(not _native_binding(name, fn) for name, fn in _EXPECTED_STATE)
        or not _native_binding(*_EXPECTED_STATE_RESTORE)
        or type(scope) is not _EXPECTED_SCOPE_CLASS
        or len(vars(_EXPECTED_SCOPE_CLASS)) != len(_GUARD_SCOPE_BINDINGS)
        or any(
            vars(_EXPECTED_SCOPE_CLASS).get(name) is not value
            for name, value in _GUARD_SCOPE_BINDINGS
        )
        or any(
            vars(_EXPECTED_SCOPE_CLASS).get(name) is not fn
            or fn.__code__ is not code
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not kw
            for name, fn, code, defaults, kw in _SCOPE_METHOD_STATES
        )
    ):
        return False
    raw = object.__getattribute__(scope, "__dict__")
    if (
        type(raw) is not dict
        or len(raw) > 4096
        or any(type(name) is not str for name in raw)
        or any(type(raw.get(name)) is not bool for name in ("default_mean", "active", "installed"))
        or type(os) is not types.ModuleType
        or os is not _GUARD_OS
        or _GUARD_MODULES.get("os") is not _GUARD_OS
        or vars(_epv).get("os") is not _GUARD_OS
        or vars(os).get("environ") is not _GUARD_ENV
        or vars(os).get("_Environ") is not _GUARD_ENV_CLASS
        or type(_GUARD_ENV) is not _GUARD_ENV_CLASS
        or len(_GUARD_ENV_ENCODERS) != 4
        or any(getattr(_GUARD_ENV_CLASS, name) is not fn for name, fn in _GUARD_ENV_RESOLVED)
        or any(
            vars(owner).get(name) is not fn or (code is not None and fn.__code__ is not code)
            for owner, name, fn, code in _GUARD_ENV_METHODS
        )
    ):
        return False
    environment = object.__getattribute__(_GUARD_ENV, "__dict__")
    if (
        type(environment) is not dict
        or len(environment) > 4096
        or any(type(name) is not str for name in environment)
        or environment.keys() != _GUARD_ENV_FIELDS
    ):
        return False
    for name, fn, code, defaults, kw, closure, cells in _GUARD_ENV_ENCODERS:
        if (
            environment.get(name) is not fn
            or fn.__code__ is not code
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not kw
            or fn.__closure__ is not closure
            or any(cell.cell_contents is not value for cell, value in zip(closure or (), cells))
        ):
            return False
    data = environment.get("_data")
    if (
        type(data) is not dict
        or len(data) > 4096
        or any(type(key) is not bytes or type(value) is not bytes for key, value in data.items())
    ):
        return False
    # Validate all raw keys/values before a target lookup. ASCII decoding cannot
    # invoke a replaced codec error handler, even on malformed exotic input.
    flag = data.get(b"RASTROPY_DISABLE_ACCELERATION")
    return flag is None or (len(flag) <= 1024 and flag.isascii())


def _guards(scope, *, entering=False):
    # Minimal inline bootstrap: no mutable Python helper, environment method,
    # custom metadata equality, or ordinary admission scan precedes capture.
    capture, restore = _GUARD_CAPTURE, _GUARD_RESTORE
    if (
        type(_NATIVE) is not _GUARD_MODULE_TYPE
        or type(_GUARD_MODULES) is not dict
        or _GUARD_MODULES.get("rastropy._native") is not _NATIVE
        or type(capture) is not _GUARD_BUILTIN_TYPE
        or type(restore) is not _GUARD_BUILTIN_TYPE
        or capture.__self__ is not _NATIVE
        or restore.__self__ is not _NATIVE
        or vars(_NATIVE).get("_pnm_capture_state") is not capture
        or vars(_NATIVE).get("_pnm_restore_state") is not restore
        or type(capture.__module__) is not str
        or type(restore.__module__) is not str
        or capture.__module__ != "rastropy._native"
        or restore.__module__ != "rastropy._native"
        or type(capture.__name__) is not str
        or type(restore.__name__) is not str
        or capture.__name__ != "_pnm_capture_state"
        or restore.__name__ != "_pnm_restore_state"
        or type(capture.__qualname__) is not str
        or type(restore.__qualname__) is not str
        or capture.__qualname__ != "_pnm_capture_state"
        or restore.__qualname__ != "_pnm_restore_state"
    ):
        return False
    state = capture()
    if state is None:
        return False
    failed = False
    try:
        if any(
            namespace.get(name) is not fn or fn.__code__ is not code
            for namespace, name, fn, code in _LOCAL_BINDINGS
        ) or not _guard_ambient_ready(scope):
            return False
        return _guards_impl(scope, entering=entering)
    except BaseException:
        failed = True
        raise
    finally:
        try:
            restore(state)
        except BaseException:
            # A restoration failure cannot turn success into admission, and a
            # pre-existing guard failure remains the primary exception.
            if not failed:
                raise


def _guards_impl(scope, *, entering=False):
    if any(
        namespace.get(name) is not fn or fn.__code__ is not code
        for namespace, name, fn, code in _LOCAL_BINDINGS
    ):
        return False
    if not _runtime_supported() or not _EPV_FUNCTIONS[0][1]():
        return False
    for tool in range(6):
        if any(_GETLOCAL(tool, code) for code in _LOCAL_CODES):
            return False
    return (
        vars(_downsample).get("reduceat") is (_EXPECTED_ORIGINAL if entering else scope.wrapped)
        and vars(_timeseries).get("aggregate_downsample") is _AGGREGATE
        and all(vars(owner).get(name) is value for owner, name, value in _METHOD_BINDINGS)
        and all(vars(np).get(name) is value for name, value in _NP_BINDINGS)
        and all(
            (
                fn.__code__ is code
                or (fn is _AGGREGATE and _aggregate_code_matches(scope, code, entering))
            )
            and fn.__defaults__ is defaults
            and fn.__kwdefaults__ is kw
            and _keywords_same(kw, items)
            for fn, code, defaults, kw, items in _FUNCTION_STATES
        )
        and np.diff is _DIFF
        and _DIFF.__wrapped__ is _DIFF_IMPLEMENTATION
        and _MEAN.__wrapped__ is _MEAN_IMPLEMENTATION
        and _MEDIAN.__wrapped__ is _MEDIAN_IMPLEMENTATION
        and _STD.__wrapped__ is _STD_IMPLEMENTATION
        and _VAR.__wrapped__ is _VAR_IMPLEMENTATION
        and "reduceat" not in vars(_STD)
        and "reduceat" not in vars(_VAR)
        and "reduceat" not in vars(_MEAN)
        and "reduceat" not in vars(_MEDIAN)
        and _GETBUF() == 8192
        and _numeric_policy()
        and _warnings_ordinary(_default_mean=scope.default_mean)
    )


def _aggregate_code_matches(scope, base_code, entering):
    # A changed Original code is admitted only through the actual, source-sealed
    # active pipeline owner that attached this exact reduction owner.
    if entering:
        return False
    pipeline = sys.modules.get(__package__ + "._binning_pipeline")
    if type(pipeline) is not types.ModuleType or vars(pipeline).get("_MODULE") is not pipeline:
        return False
    package = sys.modules.get(__package__)
    if (
        type(package) is not types.ModuleType
        or vars(package).get("_binning_pipeline") is not pipeline
    ):
        return False
    admit = vars(pipeline).get("_REDUCTION_CODE_ADMITTED")
    if not (
        type(admit) is types.FunctionType
        and admit.__globals__ is vars(pipeline)
        and vars(pipeline).get("_reduction_code_admitted") is admit
    ):
        return False
    states = vars(pipeline).get("_OWN_STATES")
    if type(states) is not tuple or not any(
        fn is admit
        and fn.__code__ is code
        and fn.__defaults__ is defaults
        and fn.__kwdefaults__ is kw
        for fn, code, defaults, kw in states
    ):
        return False
    return admit(scope, base_code) is True


def _default_mask_class_safe(array):
    if type(array) is _ARRAY:
        return True
    if type(array) is not _MASKED_ARRAY or _MASKED_ARRAY.__mro__ != _MASK_MRO:
        return False
    for cls, items in _MASK_CLASS_SEALS:
        raw = vars(cls)
        if len(raw) != len(items) or any(raw.get(key) is not value for key, value in items):
            return False
    if (
        _MASKED_ARRAY._data_cls is not _ARRAY
        or type(_MASKED._masked_classes) is not dict
        or _MASKED._masked_classes.get(_ARRAY) is not _MASKED_ARRAY
    ):
        return False
    raw = object.__getattribute__(array, "__dict__")
    if type(raw) is not dict or any(
        name in raw
        for name in (
            "mask",
            "masked",
            "unmasked",
            "_data_cls",
            "__getattribute__",
            "__getattr__",
            "__array_finalize__",
            "__array_ufunc__",
            "view",
            "dtype",
            "shape",
            "size",
            "ndim",
            "flags",
        )
    ):
        return False
    mask = raw.get("_mask")
    if not (
        type(mask) is _ARRAY
        and mask.dtype is _BOOL
        and mask.dtype.metadata is None
        and mask.shape == array.shape
        and mask.flags.c_contiguous
        and mask.flags.aligned
    ):
        return False
    return True


def _default_mask_bytes_safe(array):
    if type(array) is _ARRAY:
        return True
    mask = object.__getattribute__(array, "__dict__")["_mask"]
    # Run only after shape/resource bounds. Exact byte operations reject
    # noncanonical bool before extraction, without user bool conversion.
    return bytes(memoryview(mask).cast("B")).translate(_BOOL_TRANSLATION).count(1) == 0


def _default_arrays(array, indices):
    if not _default_mask_class_safe(array):
        return False
    return (
        array.ndim == 1
        and array.dtype.kind == "f"
        and array.dtype.itemsize in (4, 8)
        and array.dtype.metadata is None
        and array.dtype.fields is None
        and 1 <= array.size <= 10_000_000
        and array.flags.c_contiguous
        and array.flags.aligned
        and type(indices) is _ARRAY
        and indices.ndim == 1
        and indices.dtype is _INTP
        and indices.dtype.metadata is None
        and indices.flags.c_contiguous
        and indices.flags.aligned
        and 1 <= indices.size <= min(array.size, 1_000_000)
        and array.nbytes + indices.nbytes + (array.size if type(array) is _MASKED_ARRAY else 0)
        <= 128 * 2**20
        and _default_mask_bytes_safe(array)
    )


def _default_outputs(result, unmasked, indices):
    if type(result) is not tuple or len(result) != 3:
        return False
    sums, counts, missing = result
    return (
        type(sums) is _ARRAY
        and sums.dtype is (_F32 if unmasked.dtype.itemsize == 4 else _F64)
        and sums.shape == indices.shape
        and sums.flags.c_contiguous
        and sums.flags.aligned
        and type(counts) is _ARRAY
        and counts.dtype is _INTP
        and counts.shape == indices.shape
        and counts.flags.c_contiguous
        and counts.flags.aligned
        and type(missing) is bool
    )


def _default_nanmean(scope, array, indices, native):
    if not _default_arrays(array, indices):
        return None, "default_mean_array_or_class_domain"
    if (
        _DEFAULT_NATIVE_BINDING is not _EXPECTED_DEFAULT_NATIVE
        or native is not _EXPECTED_DEFAULT_NATIVE[1]
        or not _native_binding(_EXPECTED_DEFAULT_NATIVE[0], native)
    ):
        return None, "default_mean_native_unavailable"
    # The exact-class/properties/MRO/ordinary-mask preguard prevents user getter
    # callbacks here. Numeric decline may allocate this genuine view again in
    # Original; private allocation equivalence is explicitly unproved.
    unmasked, data_mask = _GET_DATA_MASK(array)
    if not (
        type(unmasked) is _ARRAY
        and unmasked.dtype == array.dtype
        and unmasked.shape == array.shape
        and (
            data_mask is None
            or (
                type(data_mask) is _ARRAY
                and data_mask.dtype is _BOOL
                and data_mask.shape == unmasked.shape
            )
        )
    ):
        return None, "default_mean_extracted_domain"
    scope.default_mean_counts["native_attempts"] += 1
    try:
        prepared = native(unmasked, indices, mask=data_mask)
    except (TypeError, ValueError):
        return None, "default_mean_native_buffer_domain"
    if prepared is None or not _default_outputs(prepared, unmasked, indices):
        return None, "default_mean_numeric_or_partition_domain"
    sums, counts, any_missing = prepared
    out_mask = counts <= 0 if any_missing else None
    # Literal Original arithmetic/reconstruction tail. No empty-slice warnings
    # are synthesized: genuine default mean does not emit nanmean's warning.
    result = sums / np.maximum(counts, 1)
    if out_mask is not None:
        result[out_mask] = np.nan
    if data_mask is not None:
        cls = _MASKED if isinstance(array, _MASKED) else array.__class__
        result = cls(result, mask=out_mask, copy=False)
    scope.default_mean_counts["accepted"] += 1
    scope.default_mean_counts["rows"] += array.size
    scope.default_mean_counts["groups"] += indices.size
    scope.default_mean_counts["masked"] += int(data_mask is not None)
    scope.default_mean_counts["missing"] += int(any_missing)
    scope.default_mean_counts["big_endian"] += int(not array.dtype.isnative)
    return result, None


def _arguments(args, kwargs):
    names = ("array", "indices", "function")
    if len(args) > 3 or any(type(name) is not str or name not in names for name in kwargs):
        return None
    bound = dict(zip(names, args))
    for name, value in kwargs.items():
        if name in bound:
            return None
        bound[name] = value
    return tuple(bound[name] for name in names) if len(bound) == 3 else None


def _plain_metadata(value, path, budget, depth=0):
    budget[0] -= 1
    if budget[0] < 0 or depth > 12:
        return False
    if type(value) in (type(None), bool, int, float, complex, str, bytes):
        return True
    if type(value) not in (dict, list, tuple) or id(value) in path:
        return False
    path = path | {id(value)}
    values = (item for pair in value.items() for item in pair) if type(value) is dict else value
    return all(_plain_metadata(item, path, budget, depth + 1) for item in values)


def _column_safe(array):
    if (
        type(array) is not _COLUMN
        or vars(_COLUMN).get("__getattribute__") is not None
        or vars(_BASE_COLUMN).get("__getattribute__") is not None
    ):
        return False
    raw = object.__getattribute__(array, "__dict__")
    if any(
        name in raw
        for name in ("__array_finalize__", "__array_wrap__", "_copy_attrs", "__getitem__")
    ):
        return False
    if raw.get("_unit") is not None or type(raw.get("indices")) is not list or raw["indices"]:
        return False
    if any(
        type(raw.get(name)) not in (type(None), str) for name in ("_name", "_format", "description")
    ):
        return False
    if not _plain_metadata(raw.get("_meta"), set(), [4096]):
        return False
    info = raw.get("info")
    if info is not None:
        if type(info) is not _COLUMN_INFO:
            return False
        if any(
            name in vars(owner)
            for owner in (_COLUMN_INFO, _column.BaseColumnInfo)
            for name in ("_attrs", "_parent_ref")
        ):
            return False
        try:
            attrs = _INFO_ATTRS.__get__(info, _COLUMN_INFO)
        except AttributeError:
            return False
        if not _plain_metadata(attrs, set(), [4096]):
            return False
        try:
            parent_ref = _INFO_PARENT.__get__(info, _COLUMN_INFO)
        except AttributeError:
            parent_ref = None
        if parent_ref is not None and type(parent_ref) is not weakref.ReferenceType:
            return False
    descriptor = object.__getattribute__(_COLUMN_META, "__dict__")
    return descriptor.get("_default_factory") is dict and descriptor.get("copy") is True


def _arrays(array, indices, scatter=False):
    column = type(array) is _COLUMN
    return (
        (type(array) is _ARRAY or column)
        and array.ndim == 1
        and array.dtype.metadata is None
        and 1 <= array.size <= 10_000_000
        and (
            (
                column
                and not scatter
                and array.dtype.kind in "iu"
                and array.dtype.itemsize in (1, 2, 4, 8)
                and _column_safe(array)
            )
            or (
                array.dtype.kind == "f"
                and array.dtype.itemsize in (4, 8)
                and (not column or (scatter and _column_safe(array)))
            )
        )
        and type(indices) is _ARRAY
        and indices.ndim == 1
        and indices.dtype is _INTP
        and indices.dtype.isnative
        and indices.dtype.metadata is None
        and indices.flags.c_contiguous
        and indices.flags.aligned
        and 64 <= indices.size <= 1_000_000
        and array.size * (8 if column else array.dtype.itemsize) + indices.nbytes <= 128 * 2**20
    )


def _pack(array):
    column = type(array) is _COLUMN
    plain = _VIEW(array, type=_ARRAY) if column else array
    if column and plain.dtype.kind in "iu":
        if np.any(plain > 2**53) or (plain.dtype.kind == "i" and np.any(plain < -(2**53))):
            return None
        return _ASTYPE(plain, _F64, order="C", copy=True, subok=False), True
    dtype = _F32 if plain.dtype.itemsize == 4 else _F64
    if plain.dtype is dtype and plain.flags.c_contiguous and plain.flags.aligned:
        return plain, column
    return _ASTYPE(plain, dtype, order="C", copy=True, subok=False), column


def _outputs(result, values_in, indices):
    if type(result) is not tuple or len(result) != 2:
        return False
    values, empty = result
    return (
        type(values) is _ARRAY
        and values.dtype is values_in.dtype
        and values.shape == indices.shape
        and values.flags.c_contiguous
        and values.flags.aligned
        and type(empty) is _ARRAY
        and empty.dtype is _INTP
        and empty.ndim == 1
        and empty.flags.c_contiguous
        and empty.flags.aligned
        and empty.size <= indices.size
        and all(0 <= int(index) < indices.size for index in empty)
    )


class DownsamplingScope:
    """One main-thread/context owner of the original downsample reduceat helper."""

    def __init__(self, *, default_mean=False):
        if type(default_mean) is not bool:
            raise TypeError("default_mean must be an actual bool")
        if default_mean and type(self) is not DownsamplingScope:
            raise ScopeError("private default mean requires exact scope class")
        self.default_mean = default_mean
        self.default_mean_counts = Counter()
        self.counts, self.fallbacks, self.issues = Counter(), Counter(), []
        self.active = self.entered = self.installed = self.restored = False
        self.owner = self.token = None
        scope, original, guard = self, _EXPECTED_ORIGINAL, _EXPECTED_GUARDS
        native32, native64 = (fn for _, fn in _EXPECTED_NATIVE)
        copy_array = _EXPECTED_COPY_ARRAY
        default_native = _EXPECTED_DEFAULT_NATIVE[1]

        @functools.wraps(original)
        def wrapped(*args, **kwargs):
            def fallback(reason):
                scope.fallbacks[reason] += 1
                return original(*args, **kwargs)

            if (
                not scope.active
                or threading.get_ident() != scope.owner
                or _CONTEXT.get() is not scope
            ):
                return original(*args, **kwargs)
            if scope.default_mean is not default_mean:
                return fallback("default_mean_configuration_drift")
            if not guard(scope):
                return fallback("runtime_policy_or_binding")
            bound = _arguments(args, kwargs)
            if bound is None:
                return fallback("signature")
            array, indices, function = bound
            if function is _DEFAULT_MEAN and default_mean:
                if scope.default_mean is not default_mean:
                    return fallback("default_mean_configuration_drift")
                answer, reason = _default_nanmean(scope, array, indices, default_native)
                return fallback(reason) if reason is not None else answer
            if function is _MEAN:
                operation = "nanmean"
            elif function is _MEDIAN:
                operation = "nanmedian"
            elif function is _STD:
                operation = "nanstd"
            elif function is _VAR:
                operation = "nanvar"
            else:
                return fallback("function_or_array_domain")
            scatter = operation in ("nanstd", "nanvar")
            if not _arrays(array, indices, scatter):
                return fallback("function_or_array_domain")
            if operation == "nanmean" and (type(array) is _COLUMN or not array.dtype.isnative):
                # NumPy's integer-to-float and byte-swap reduction buffers
                # change the summation tree. Converting first is not bitwise
                # equivalent for long cancellation-heavy groups. Keep the
                # complete original loop, without guessing a safe group cap.
                return fallback("buffered_mean_requires_original")
            packed = _pack(array)
            if packed is None:
                return fallback("integer_precision_domain")
            values_in, column = packed
            ignored = _official_ignore() if function is _MEDIAN else None
            scope.counts["native_attempts"] += 1
            native = native32 if values_in.dtype is _F32 else native64
            try:
                result = native(
                    values_in, indices, operation, allow_all_nan=scatter or ignored is not None
                )
            except (TypeError, ValueError):
                return fallback("native_buffer_domain")
            if result is None or not _outputs(result, values_in, indices):
                return fallback("native_value_or_partition_domain")
            values, empty = result
            if scatter and empty.size:
                # A warning sink can modify samples before the next group.
                # _warnings_ordinary has excluded custom hooks and filters.
                # Also decline redirected output unless recording to a list.
                if not (
                    type(warnings._showwarnmsg_impl) is types.BuiltinMethodType
                    or (
                        sys.stderr is sys.__stderr__
                        and warnings.formatwarning is warnings._formatwarning_orig
                    )
                ):
                    return fallback("scatter_warning_sink")
                if empty.size == indices.size:
                    return fallback("no_finite_groups")
            answer = copy_array(values, copy=True, order="C", subok=False)
            if column:
                stop = int(indices[1]) if indices.size > 1 else array.size
                first_group = _COLUMN_GETITEM(array, slice(0, stop))
                first = original(first_group, copy_array([0], dtype=_INTP), function)
                answer[0] = first[0]
                scope.counts["column_original_groups"] += 1
                if not _column_safe(array):
                    return fallback("column_metadata_drift")
            if values_in is not array:
                scope.counts["packed_arrays"] += 1
            if scatter and empty.size:
                # Use exactly the original reduceat callback site, in input
                # order. NumPy supplies the NaN words, warnings and failures.
                one_group = copy_array([0], dtype=_INTP)
                for missing in empty:
                    group = int(missing)
                    if not (column and group == 0):  # first Column group already ran above
                        start = int(indices[group])
                        stop = int(indices[group + 1]) if group + 1 < indices.size else array.size
                        one = original(array[start:stop], one_group, function)
                        answer[group] = one[0]
                    scope.counts["all_nan_original_groups"] += 1
            elif empty.size:
                # allow_all_nan=False returns None before native FP work.
                # Only verified suppressed nanmedian warnings can reach here.
                if ignored is None or not _filters_unchanged(ignored):
                    return fallback("ignored_warning_policy_drift")
                group = int(empty[0])
                start = int(indices[group])
                stop = int(indices[group + 1]) if group + 1 < indices.size else array.size
                one = original(array[start:stop], copy_array([0], dtype=_INTP), function)
                answer[group] = one[0]
                scope.counts["all_nan_original_groups"] += 1
                registry = vars(_downsample).get("__warningregistry__")
                if not (
                    _filters_unchanged(ignored)
                    and type(registry) is dict
                    and len(registry) == 1
                    and all(type(name) is str and name == "version" for name in registry)
                    and type(registry["version"]) is int
                ):
                    return fallback("ignored_warning_registry_drift")
                version = registry["version"]
                # Remaining quiet-NaN slots contain exact last source words;
                # the native API contract preserves NumPy's scalar payload rule.
                scope.counts["ignored_all_nan_native_groups"] += empty.size - 1
                if not (
                    vars(_downsample).get("__warningregistry__") is registry
                    and len(registry) == 1
                    and registry.get("version") == version
                    and _filters_unchanged(ignored)
                ):
                    return fallback("ignored_warning_registry_drift")
            scope.counts["accepted"] += 1
            scope.counts[operation] += 1
            scope.counts["rows"] += array.size
            scope.counts["groups"] += indices.size
            return answer

        self.wrapped = wrapped

    def __enter__(self):
        global _ACTIVE
        with _INSTALL:
            if sys.modules.get(__name__) is not _MODULE:
                raise ScopeError("stale downsampling module rejected")
            if threading.current_thread() is not threading.main_thread():
                raise ScopeError("main-thread installation required")
            if _ACTIVE is not None or self.entered:
                raise ScopeError("nested/concurrent/reused installation rejected")
            if vars(_downsample).get("reduceat") is not _EXPECTED_ORIGINAL:
                raise ScopeError("canonical original reduceat binding changed")
            install = _EXPECTED_GUARDS(self, entering=True)
            token = None
            try:
                token = _CONTEXT.set(self)
                self.token, self.owner = token, threading.get_ident()
                self.active = self.entered = True
                _ACTIVE = self
                if install:
                    _downsample.reduceat = self.wrapped
                    self.installed = True
                return self
            except BaseException:
                if vars(_downsample).get("reduceat") is self.wrapped:
                    _downsample.reduceat = _EXPECTED_ORIGINAL
                if token is not None:
                    _CONTEXT.reset(token)
                if _ACTIVE is self:
                    _ACTIVE = None
                self.active = self.entered = self.installed = False
                self.owner = self.token = None
                raise

    def __exit__(self, kind, value, traceback):
        global _ACTIVE
        with _INSTALL:
            if not self.active or _ACTIVE is not self or threading.get_ident() != self.owner:
                raise ScopeError("inactive/foreign exit rejected before mutation")
            try:
                _CONTEXT.reset(self.token)
            except (ValueError, RuntimeError) as error:
                raise ScopeError("exit must occur in owning Context") from error
            drift = self.installed and vars(_downsample).get("reduceat") is not self.wrapped
            if self.installed:
                _downsample.reduceat = _EXPECTED_ORIGINAL
            self.active, self.restored, _ACTIVE = False, True, None
            if drift:
                self.issues.append("reduceat binding drift; original restored")
        if drift and kind is None:
            raise ScopeError(self.issues[-1])
        return False

    def snapshot(self):
        return {
            "counts": {
                name: self.counts[name]
                for name in (
                    "native_attempts",
                    "accepted",
                    "nanmean",
                    "nanmedian",
                    "nanstd",
                    "nanvar",
                    "rows",
                    "groups",
                    "all_nan_original_groups",
                    "ignored_all_nan_native_groups",
                    "column_original_groups",
                    "packed_arrays",
                )
            },
            "fallbacks": dict(self.fallbacks),
            "issues": list(self.issues),
            "active": self.active,
            "installed": self.installed,
            "restored": self.restored,
            "threshold_groups": 64,
            "max_rows": 10_000_000,
            "max_groups": 1_000_000,
            "max_segment_rows": None,
            "max_owned_snapshot_bytes": 128 * 2**20,
            "original_default_mean_retained": not self.default_mean,
            "default_mean_enabled": self.default_mean,
            "default_mean_counts": {
                key: self.default_mean_counts[key]
                for key in (
                    "native_attempts",
                    "accepted",
                    "rows",
                    "groups",
                    "masked",
                    "missing",
                    "big_endian",
                )
            },
            "default_mean_postprocessing_original": True,
            "all_nan_fast_path": "nanmedian_exact_leading_official_ignore_only",
            "scatter_all_nan_groups": "replay_in_original_order_with_ordinary_warning_sink",
            "nanmean_domain": "native_endian_plain_float_arrays_only",
            "full_state_equivalence_proven": False,
        }


def accelerate_downsampling():
    return DownsamplingScope()


_EXPECTED_GUARDS = _guards
_LOCAL_BINDINGS = tuple(
    (globals(), name, globals()[name], globals()[name].__code__)
    for name in (
        "_constant",
        "_code",
        "_keywords_same",
        "_native_binding",
        "_runtime_supported",
        "_numeric_policy",
        "_warnings_ordinary",
        "_registry_safe",
        "_official_ignore",
        "_filters_unchanged",
        "_guards",
        "_guards_impl",
        "_guard_ambient_ready",
        "_aggregate_code_matches",
        "_default_mask_class_safe",
        "_default_mask_bytes_safe",
        "_default_arrays",
        "_default_outputs",
        "_default_nanmean",
        "_arguments",
        "_plain_metadata",
        "_column_safe",
        "_pack",
        "_arrays",
        "_outputs",
    )
)


def _fixed_codes():
    codes, seen = [], set()

    def visit(code):
        if id(code) in seen:
            return
        seen.add(id(code))
        codes.append(code)
        for item in code.co_consts:
            if type(item) is types.CodeType:
                visit(item)

    for function in (
        *_SOURCE_FUNCTIONS,
        _source_matches,
        *(item[2] for item in _LOCAL_BINDINGS),
        DownsamplingScope.__init__,
        DownsamplingScope.__enter__,
        DownsamplingScope.__exit__,
        DownsamplingScope.snapshot,
        accelerate_downsampling,
    ):
        visit(function.__code__)
    return tuple(codes)


_LOCAL_CODES = _fixed_codes()

_EXPECTED_SCOPE_CLASS = DownsamplingScope
_SCOPE_METHOD_STATES = tuple(
    (name, fn, fn.__code__, fn.__defaults__, fn.__kwdefaults__)
    for name, fn in vars(DownsamplingScope).items()
    if type(fn) is types.FunctionType
)

_GUARD_SCOPE_BINDINGS = tuple(vars(DownsamplingScope).items())
