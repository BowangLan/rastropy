"""Guarded AST replacement of the pinned original downsampling gap block.

Construction imports science; import alone is stdlib-only. No namespace patch.
The public function and all original classes remain the reference objects.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import importlib
import inspect
import sys
import threading
import types
import weakref
from collections import Counter

REFERENCE_SHA = "8264807e647dc498bd4c953a196b92a524a4ed64bc91c10aa14cf4c25797211c"
FROMNUMERIC_SHA = "09b04d56271fa78c43f6aca66ec06c802b0b22b026ae2fa6153575459b6dab53"
FORMATS_SHA = "6d5af54b03ba0990d75cd498715f0dfc4f2c3b7b021c8579310c2792c4cc0163"
PRIVATE_NAME = "__rastropy201_gap_block__"
MAX_ROWS, MAX_GAPS, MAX_ADDITIONAL_BYTES = 10_000_000, 1_000_000, 128 * 2**20


def _digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _code(source, filename, name):
    compiled = compile(source, filename, "exec", dont_inherit=True)
    return next(c for c in compiled.co_consts if type(c) is types.CodeType and c.co_name == name)


def _compiled_blocks(source, filename):
    module = ast.parse(source, filename=filename)
    fn = next(
        n
        for n in module.body
        if isinstance(n, ast.FunctionDef) and n.name == "aggregate_downsample"
    )
    loops = [
        (i, n)
        for i, n in enumerate(fn.body)
        if isinstance(n, ast.For)
        and isinstance(n.iter, ast.Name)
        and n.iter.id == "noncontiguous_bins_indices"
    ]
    assert len(loops) == 1
    position, loop = loops[0]
    assert ast.unparse(loop.target) == "ind"
    assert ast.unparse(loop.body[-1]) == "keep[delete_indices] = False"
    # These loop locals must never feed a later original statement.
    assert not any(
        isinstance(n, ast.Name)
        and isinstance(n.ctx, ast.Load)
        and n.id in {"ind", "delete_indices"}
        for later in fn.body[position + 1 :]
        for n in ast.walk(later)
    )
    original_dump = [ast.dump(n, include_attributes=True) for n in fn.body]
    args = (
        "keep",
        "rel_ts_sorted_time",
        "rel_bin_start",
        "rel_bin_end",
        "noncontiguous_bins_indices",
    )
    replacement = ast.Expr(
        ast.Call(ast.Name(PRIVATE_NAME, ast.Load()), [ast.Name(n, ast.Load()) for n in args], [])
    )
    ast.copy_location(replacement, loop)
    fn.body[position] = replacement
    ast.fix_missing_locations(fn)
    assert all(
        ast.dump(n, include_attributes=True) == original_dump[i]
        for i, n in enumerate(fn.body)
        if i != position
    )
    clone = _code(ast.Module(body=[fn], type_ignores=[]), filename, fn.name)
    fallback = ast.FunctionDef(
        name="_literal_original_gap_loop",
        args=ast.arguments(
            posonlyargs=[],
            args=[ast.arg(arg=n) for n in args],
            kwonlyargs=[],
            kw_defaults=[],
            defaults=[],
        ),
        body=[copy.deepcopy(loop)],
        decorator_list=[],
    )
    ast.copy_location(fallback, loop)
    ast.fix_missing_locations(fallback)
    fallback_code = _code(ast.Module(body=[fallback], type_ignores=[]), filename, fallback.name)
    return (
        clone,
        fallback_code,
        {
            "replaced_statement": position,
            "line": loop.lineno,
            "unaffected_statement_count": len(fn.body) - 1,
            "unaffected_AST_and_locations_exact": True,
        },
    )


def _code_family(*roots):
    found = {}

    def visit(code):
        if id(code) in found:
            return
        found[id(code)] = code
        for value in code.co_consts:
            if type(value) is types.CodeType:
                visit(value)

    for code in roots:
        visit(code)
    for value in globals().values():
        if type(value) is types.FunctionType and value.__module__ == __name__:
            visit(value.__code__)
        elif type(value) is type and value.__module__ == __name__:
            for method in vars(value).values():
                if type(method) is types.FunctionType:
                    visit(method.__code__)
    return tuple(found.values())


class GapEntry:
    """Original pipeline with a bounded exact gap-union helper.

    Only code objects are reused. A fresh FunctionType and globals dict are
    created after admission for every call,after any outer reducer scope entry.
    """

    def __init__(self, native, *, reduction_scope=None):
        import numpy as np
        from astropy import units as u
        from astropy.io.fits.card import Undefined
        from astropy.table import Column
        from astropy.table.column import ColumnInfo
        from astropy.time import Time, formats
        from astropy.time.core import TimeInfo
        from astropy.timeseries import TimeSeries, downsample
        from astropy.units.quantity import QuantityInfo
        from numpy._core import fromnumeric

        self.np, self.u, self.Undefined = np, u, Undefined
        self.Column, self.Time, self.TimeSeries = Column, Time, TimeSeries
        self.info_types = {Column: ColumnInfo, Time: TimeInfo, u.Quantity: QuantityInfo}
        assert _digest(formats.__file__) == FORMATS_SHA
        self.formats_module = formats
        with open(formats.__file__, "rb") as stream:
            format_names = {
                n.name for n in ast.parse(stream.read()).body if isinstance(n, ast.ClassDef)
            }
        self.format_types = tuple(
            vars(formats)[name]
            for name in format_names
            if name in vars(formats)
            and type(vars(formats)[name]) is type
            and issubclass(vars(formats)[name], formats.TimeFormat)
            and not issubclass(vars(formats)[name], formats.TimeDeltaFormat)
            and vars(formats)[name].__module__ == formats.__name__
        )
        self.format_registry = {
            cls.name: cls
            for cls in self.format_types
            if getattr(cls, "name", None) not in (None, "astropy_time")
        }
        assert all(Time.FORMATS.get(name) is cls for name, cls in self.format_registry.items())
        if reduction_scope is None:
            reduction_scope = importlib.import_module("rastropy._timeseries_scope")
        self.module, self.native, self.reduction_scope = downsample, native, reduction_scope
        self.original = downsample.aggregate_downsample
        assert _digest(downsample.__file__) == REFERENCE_SHA
        with open(downsample.__file__, "rb") as stream:
            source = stream.read()
        assert self.original.__code__ == _code(source, downsample.__file__, "aggregate_downsample")
        assert self.original.__globals__ is vars(downsample) and self.original.__defaults__ is None
        assert self.original.__kwdefaults__ == dict.fromkeys(
            ("time_bin_size", "time_bin_start", "time_bin_end", "n_bins", "aggregate_func")
        )
        assert PRIVATE_NAME not in vars(downsample)
        self.clone_code, self.loop_code, self.proof = _compiled_blocks(source, downsample.__file__)
        self.signature = inspect.signature(self.original)
        names = (
            "np",
            "u",
            "warnings",
            "Time",
            "TimeDelta",
            "TimeSeries",
            "BinnedTimeSeries",
            "AstropyUserWarning",
            "Masked",
            "get_data_and_mask",
            "pairwise",
            "nanmean_reduceat",
            "_to_relative_longdouble",
            "aggregate_downsample",
            "reduceat",
        )
        self.bindings = {n: vars(downsample)[n] for n in names}
        # Construction may happen inside the existing reducer owner. Authenticate
        # its original anchor rather than freezing its temporary wrapper as base.
        if reduction_scope is not None and reduction_scope._downsample is downsample:
            self.bindings["reduceat"] = reduction_scope._EXPECTED_ORIGINAL
        for name in ("reduceat", "nanmean_reduceat", "_to_relative_longdouble"):
            fn = self.bindings[name]
            assert type(fn) is types.FunctionType
            assert fn.__code__ == _code(source, downsample.__file__, name)
            assert fn.__globals__ is vars(downsample)
        self.function_states = [
            (f, f.__code__, f.__defaults__, f.__kwdefaults__)
            for f in self.bindings.values()
            if type(f) is types.FunctionType
        ]
        self.np_bindings = {
            n: getattr(np, n)
            for n in (
                "searchsorted",
                "copyto",
                "isfinite",
                "all",
                "where",
                "logical_and",
                "ndarray",
                "longdouble",
                "intp",
                "bool_",
                "nanmean",
                "nanmedian",
                "ceil",
                "maximum",
                "any",
                "hstack",
                "nonzero",
                "diff",
                "unique",
                "full_like",
                "arange",
                "ones",
                "array",
                "ma",
                "dtype",
            )
        }
        self.native_fn = vars(native).get("downsample_gap_keep")
        epv = reduction_scope._epv
        self.epv = epv
        self.monitor_getlocal = epv._MONITOR_GETLOCAL
        self.monitor_codes = _code_family(self.clone_code, self.loop_code)
        assert _digest(fromnumeric.__file__) == FROMNUMERIC_SHA
        assert type(np.searchsorted) is epv._ArrayFunctionDispatcher
        assert np.searchsorted is fromnumeric.searchsorted
        search = np.searchsorted.__wrapped__
        assert type(search) is types.FunctionType and search.__globals__ is vars(fromnumeric)
        with open(fromnumeric.__file__, "rb") as stream:
            numeric_source = stream.read()
        assert search.__code__ == _code(numeric_source, fromnumeric.__file__, "searchsorted")
        self.search_state = (fromnumeric, np.searchsorted, search, search.__code__)
        self.policy_functions = [
            (module, name, vars(module)[name], vars(module)[name].__code__)
            for module, names in (
                (reduction_scope, ("_runtime_supported", "_numeric_policy", "_warnings_ordinary")),
                (epv, ("_guards", "_disabled")),
            )
            for name in names
        ]
        self.last = {"route": "not_called", "full_state_equivalence_proven": False}

    def _plain(self, value, seen=None, depth=0, budget=None):
        budget = [4096] if budget is None else budget
        budget[0] -= 1
        if budget[0] < 0:
            return False
        if type(value) in (type(None), bool, int, float, str, bytes):
            return True
        if type(value) is self.Undefined:
            return not vars(value)
        if depth > 12 or type(value) not in (dict, tuple, list):
            return False
        seen = set() if seen is None else seen
        if id(value) in seen or len(value) > 4096:
            return False
        seen = seen | {id(value)}
        items = (x for pair in value.items() for x in pair) if type(value) is dict else value
        return all(self._plain(x, seen, depth + 1, budget) for x in items)

    def _reduceat_admitted(self):
        current = vars(self.module).get("reduceat")
        if current is self.bindings["reduceat"]:
            return True
        owner_module = self.reduction_scope
        if owner_module is None or owner_module._downsample is not self.module:
            return False
        owner = owner_module._ACTIVE
        return (
            owner is not None
            and owner.active
            and owner.installed
            and owner.owner == threading.get_ident()
            and owner_module._CONTEXT.get() is owner
            and owner_module._EXPECTED_ORIGINAL is self.bindings["reduceat"]
            and current is owner.wrapped
        )

    def _info_plain(self, attrs, parent):
        # Parent weakrefs and genuine index objects are structural info state,
        # separate from user metadata. Keep them intact; never deepcopy/coerce.
        from astropy.table.index import Index, SlicedIndex
        from astropy.table.sorted_array import SortedArray

        if type(attrs) is not dict or any(type(key) is not str for key in attrs):
            return False
        for name, value in attrs.items():
            if name == "parent_table":
                if value is not None and not (
                    type(value) is weakref.ReferenceType and value() is parent
                ):
                    return False
            elif name == "indices":
                if type(value) is not list or len(value) > 16:
                    return False
                for sliced in value:
                    if type(sliced) is not SlicedIndex:
                        return False
                    raw = vars(sliced)
                    index = raw.get("index")
                    if any(key in raw for key in ("orig_coords", "replace_rows")):
                        return False
                    if type(index) is not Index or "replace_rows" in vars(index):
                        return False
                    engine = vars(index).get("data")
                    if type(engine) is not SortedArray or "replace_rows" in vars(engine):
                        return False
            elif name not in (
                "name",
                "format",
                "description",
                "meta",
                "serialize_method",
            ) or not self._plain(value):
                return False
        return True

    def _entry_guard(self, args, kwargs):
        np = self.np
        if threading.current_thread() is not threading.main_thread():
            return "foreign_thread"
        if sys.gettrace() is not None or sys.getprofile() is not None:
            return "trace_or_profile"
        if any(
            vars(m).get(n) is not f or f.__code__ is not c for m, n, f, c in self.policy_functions
        ):
            return "runtime_policy_binding"
        try:
            supported, numeric, warnings_ok, guards, disabled = (
                f for _, _, f, _ in self.policy_functions
            )
            if not supported() or not numeric() or not warnings_ok() or not guards() or disabled():
                return "runtime_numeric_or_acceleration_policy"
        except Exception:
            return "runtime_policy_observation_failed"
        if self.epv._MONITOR_GETLOCAL is not self.monitor_getlocal:
            return "monitoring_binding"
        if any(
            self.monitor_getlocal(tool, code) for tool in range(6) for code in self.monitor_codes
        ):
            return "local_monitoring"
        if sys.modules.get(self.module.__name__) is not self.module:
            return "module_binding"
        if _digest(self.module.__file__) != REFERENCE_SHA or not self._reduceat_admitted():
            return "source_or_reduceat_binding"
        if any(
            vars(self.module).get(n) is not v for n, v in self.bindings.items() if n != "reduceat"
        ):
            return "global_binding"
        if any(
            f.__code__ is not c or f.__defaults__ is not d or f.__kwdefaults__ is not k
            for f, c, d, k in self.function_states
        ):
            return "function_code_or_defaults"
        if self.original.__kwdefaults__ != dict.fromkeys(
            ("time_bin_size", "time_bin_start", "time_bin_end", "n_bins", "aggregate_func")
        ):
            return "keyword_defaults_content"
        if any(getattr(np, n) is not v for n, v in self.np_bindings.items()):
            return "numpy_binding"
        numeric_module, dispatcher, search, search_code = self.search_state
        if (
            numeric_module.searchsorted is not dispatcher
            or dispatcher.__wrapped__ is not search
            or search.__code__ is not search_code
        ):
            return "numpy_search_code_binding"
        fn = self.native_fn
        if not (
            self.native is self.epv.native
            and sys.modules.get(self.native.__name__) is self.native
            and type(fn) is types.BuiltinFunctionType
            and fn.__self__ is self.native
            and fn.__name__ == "downsample_gap_keep"
            and fn.__module__ == "rastropy._native"
            and vars(self.native).get("downsample_gap_keep") is fn
        ):
            return "native_unavailable_or_binding"
        try:
            bound = self.signature.bind(*args, **kwargs)
        except TypeError:
            return "signature"
        bound.apply_defaults()
        values = bound.arguments
        table, size = values["time_series"], values["time_bin_size"]
        if (
            values["aggregate_func"] is not None
            and values["aggregate_func"] is not self.np_bindings["nanmean"]
            and values["aggregate_func"] is not self.np_bindings["nanmedian"]
        ):
            return "custom_callback"
        if values["time_bin_start"] is not None or values["time_bin_end"] is not None:
            return "explicit_edges_warning_registry_domain"
        if type(table) is not self.TimeSeries:
            return "table_type_or_rows"
        # Reject registered custom formats before len(Time),JD/meta access or
        # any Original construction can invoke their Python properties.
        if any(
            self.Time.FORMATS.get(name) is not cls for name, cls in self.format_registry.items()
        ):
            return "time_format_registry_binding"
        try:
            time = table["time"]
        except (KeyError, IndexError):
            return "missing_time_column"
        if type(time) is not self.Time:
            return "time_type"
        if type(object.__getattribute__(time, "__dict__").get("_time")) not in self.format_types:
            return "custom_time_format"
        if len(table) == 0 or len(table) > MAX_ROWS:
            return "table_type_or_rows"
        bins = values["n_bins"]
        if bins is not None and (type(bins) is not int or not 1 <= bins <= MAX_GAPS):
            return "bin_count"
        if (
            type(size) is not self.u.Quantity
            or not size.isscalar
            or size.dtype.kind != "f"
            or size.dtype.itemsize not in (4, 8)
            or not any(
                size.unit is unit for unit in (self.u.s, self.u.min, self.u.hour, self.u.day)
            )
            or not 1e-9 <= float(size.value) <= 1e9
        ):
            return "ordinary_positive_scalar_bin_size"
        if not self._plain(table.meta):
            return "custom_table_metadata"
        if time.ndim != 1:
            return "time_type"
        for value in (time.jd1, time.jd2):
            if (
                type(value) is not np.ndarray
                or not np.all(np.isfinite(value))
                or not np.all((value >= -1e9) & (value <= 1e9))
            ):
                return "masked_nonfinite_or_extreme_time"
        for name in table.colnames:
            value = table[name]
            if name != "time" and (
                type(value) not in (self.Column, self.u.Quantity)
                or value.dtype.kind not in "biuf"
                or value.ndim != 1
                or value.dtype.metadata is not None
            ):
                return "mixin_or_nonnumeric_column"
            raw = object.__getattribute__(value, "__dict__")
            if not self._plain(raw.get("_meta")):
                return "custom_column_metadata"
            info = raw.get("info")
            if info is not None:
                if type(info) is not self.info_types[type(value)]:
                    return "custom_info_class"
                try:
                    attrs = object.__getattribute__(info, "_attrs")
                except AttributeError:
                    return "missing_info_attributes"
                if not self._info_plain(attrs, table):
                    return "custom_info_metadata"
        return None

    def _gap(self, state, keep, times, starts, ends, gaps):
        np = self.np

        def fallback(reason):
            state["fallbacks"][reason] += 1
            loop = types.FunctionType(self.loop_code, vars(self.module))
            return loop(keep, times, starts, ends, gaps)

        if len(gaps) == 0:
            state["counts"]["no_gap_blocks"] += 1
            return None
        arrays = (keep, times, starts, ends, gaps)
        if any(
            type(a) is not np.ndarray
            or a.ndim != 1
            or not a.flags.c_contiguous
            or not a.flags.aligned
            or not a.dtype.isnative
            for a in arrays
        ):
            return fallback("array_layout_or_class")
        if (
            keep.dtype != np.dtype(np.bool_)
            or not keep.flags.writeable
            or times.dtype != np.dtype(np.longdouble)
            or gaps.dtype != np.dtype(np.intp)
            or starts.dtype != times.dtype
            or ends.dtype != times.dtype
            or len(keep) != len(times)
            or len(starts) != len(ends)
        ):
            return fallback("array_domain")
        n, g = len(times), len(gaps)
        if (
            n > MAX_ROWS
            or g > MAX_GAPS
            or 2 * n + 64 * g > MAX_ADDITIONAL_BYTES
            or not np.all(np.isfinite(times))
            or not np.all(np.isfinite(starts))
            or not np.all(np.isfinite(ends))
            or not np.all(times[1:] >= times[:-1])
        ):
            return fallback("numeric_order_or_resource_domain")
        try:
            left = np.searchsorted(times, ends[gaps], side="right")
            right = np.searchsorted(times, starts[gaps + 1], side="left")
            state["counts"]["native_attempts"] += 1
            result = self.native_fn(keep, left, right)
        except (TypeError, ValueError, MemoryError):
            return fallback("native_or_search_rejected")
        if (
            type(result) is not np.ndarray
            or result.dtype != keep.dtype
            or result.shape != keep.shape
            or not result.flags.c_contiguous
            or not result.flags.aligned
        ):
            return fallback("native_declined_or_output_domain")
        np.copyto(keep, result, casting="no")
        state["counts"]["accepted_gap_blocks"] += 1
        state["counts"]["rows"] += n
        state["counts"]["gaps"] += g
        return None

    def _new_state(self):
        return {
            "route": "original",
            "counts": Counter(),
            "fallbacks": Counter(),
            "full_state_equivalence_proven": False,
        }

    def forward_original(self, reason, args, kwargs):
        state = self._new_state()
        self.last = state
        state["fallbacks"][reason] += 1
        return self.original(*args, **kwargs)

    def _call_admitted(self, args, kwargs):
        state = self._new_state()
        self.last = state
        namespace = dict(vars(self.module))
        namespace[PRIVATE_NAME] = lambda *a: self._gap(state, *a)
        clone = types.FunctionType(self.clone_code, namespace, self.original.__name__)
        clone.__kwdefaults__ = dict(self.original.__kwdefaults__)
        clone.__module__, clone.__qualname__ = self.original.__module__, self.original.__qualname__
        state["route"] = "guarded_original_AST_with_gap_block_replacement"
        return clone(*args, **kwargs)

    def __call__(self, *args, **kwargs):
        reason = self._entry_guard(args, kwargs)
        if reason is not None:
            return self.forward_original(reason, args, kwargs)
        return self._call_admitted(args, kwargs)

    def snapshot(self):
        return {
            **self.last,
            "counts": dict(self.last.get("counts", {})),
            "fallbacks": dict(self.last.get("fallbacks", {})),
            "AST": self.proof,
            "numpy_or_astropy_namespace_patched": False,
        }
