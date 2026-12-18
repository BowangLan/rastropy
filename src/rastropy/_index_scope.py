# ruff: noqa: E402
"""Prepared explicit scope for original indexed gathers; no import-time hook."""

if "_INDEX_SCOPE_INITIALIZED" in globals():
    raise RuntimeError("index relabel ownership module cannot be reloaded")
_INDEX_SCOPE_INITIALIZED = True

import functools
import hashlib
import sys
import threading
import types
from collections import Counter
from contextvars import ContextVar
from pathlib import Path

import astropy.table.column as _column
import astropy.table.index as _index
import astropy.table.sorted_array as _sorted
import astropy.table.table as _table
import astropy.time.core as _time
import astropy.time.formats as _formats
import astropy.utils.data_info as _info
import astropy.utils.shapes as _shapes
import numpy as np
from astropy.table import Column, QTable, Table
from astropy.time import Time

from . import _ephemeris as _epv
from . import _mission_epochs as _epochs
from ._config import record_dispatch

_ORIGINAL = vars(_index.SlicedIndex)["replace_rows"]
_EXPECTED_ORIGINAL = _ORIGINAL
_SLICED, _INDEX, _SORTED = _index.SlicedIndex, _index.Index, _sorted.SortedArray
_NATIVE = _epv.native
_FUNCTION = vars(_NATIVE).get("index_dense_relabel")
_EXPECTED_FUNCTION = _FUNCTION
_POSITIONS = vars(_NATIVE).get("table_list_positions")
_RECORDS = vars(_NATIVE).get("table_gather_records")
_ZEROS = np.zeros
_SLICE = Table._new_from_slice
_ARRAY, _INTP, _BOOL = np.ndarray, np.dtype(np.intp), np.dtype(bool)
_VIEW, _COPY = np.ndarray.view, np.array
_COLUMN_GETITEM = Column.__getitem__
_COLUMN_MIXINS = sys.modules["astropy.table._column_mixins"]
_CONTEXT, _LOCK, _ACTIVE = (
    ContextVar("rastropy_index_relabel_owner", default=None),
    threading.Lock(),
    None,
)
_MODULE = sys.modules[__name__]
_FORMAT_TYPES = tuple(
    value
    for value in vars(_formats).values()
    if isinstance(value, type)
    and value.__module__ == _formats.__name__
    and issubclass(value, _formats.TimeFormat)
)
_SOURCE_HASHES = {
    _shapes: "7be920bd526446c0bc41ed914a9d271f65ec65a824469997320af3bf89dbc5b5",
    _column: "f6a4eb48842c1373ba0254a37edd5de299b7be3325f6d6b65ba838b38702b14b",
    _index: "11aad70c683fd1ae29997f5605375346a40fb063d3540a24a71b4fe9aa89fb60",
    _sorted: "712e55dc7a33bee3c68cff043b452be9e759107c75c2d1d7b3b9687dcd130972",
    _table: "d2d7b0b644c84ad095802ba394cba0988527e53d30ce191e75c12fcebf6bb611",
    _info: "5172b1ef7a80915ae813cd7da90768477c84db2f7ca2540f7fffcdad51e84c95",
    _time: "f0f88e79917cddc56c541508856e5e6f1d8c4e072e26df2c1791a0bcfb76c4e2",
    _formats: "6d5af54b03ba0990d75cd498715f0dfc4f2c3b7b021c8579310c2792c4cc0163",
}
_METHODS = (
    (_SLICED, "orig_coords"),
    (_SLICED, "get_slice"),
    (_INDEX, "__deepcopy__"),
    (_INDEX, "replace_rows"),
    (_SORTED, "replace_rows"),
    (_SORTED, "__init__"),
    (_info.BaseColumnInfo, "slice_indices"),
    (Table, "__getitem__"),
    (Table, "__len__"),
    (_column.BaseColumn, "__array_finalize__"),
    (_column.BaseColumn, "_copy_attrs"),
)
_BINDINGS = tuple((owner, name, vars(owner)[name]) for owner, name in _METHODS)
_LOOKUPS = tuple(
    (owner, name, getattr(owner, name))
    for owner, name in (
        (Table, "_make_table_from_cols"),
        (Column, "__array_finalize__"),
        (Column, "_copy_attrs"),
        (Time, "__getitem__"),
        (Time, "_apply"),
        (Time, "replicate"),
        (Time, "copy"),
    )
)
_FUNCTIONS = (_ORIGINAL, _SLICE, *(item[2] for item in _BINDINGS), *(item[2] for item in _LOOKUPS))
_STATES = tuple((fn, fn.__code__, fn.__defaults__, fn.__kwdefaults__) for fn in _FUNCTIONS)
_EPV_GUARD, _EPV_CODE = _epv._guards, _epv._guards.__code__
_EPOCH_ISSUE = _epochs._lightkurve_epoch_formats
_EPOCH_VALIDATE = _epochs._validated_lightkurve_formats
_EPOCH_INSTANCE = _epochs._epoch_instance
_EPOCH_MODULE = _epochs


def _sources():
    try:
        compiled = {}
        for module, digest in _SOURCE_HASHES.items():
            path = Path(module.__file__)
            source = path.read_bytes()
            if hashlib.sha256(source).hexdigest() != digest:
                return False
            codes = {}

            def visit(code):
                codes[(code.co_qualname, code.co_firstlineno)] = code
                for value in code.co_consts:
                    if type(value) is types.CodeType:
                        visit(value)

            visit(compile(source, str(path), "exec", dont_inherit=True))
            compiled[module] = codes
        for function in _FUNCTIONS:
            module = next(module for module in compiled if function.__globals__ is vars(module))
            if (
                function.__code__
                != compiled[module][(function.__qualname__, function.__code__.co_firstlineno)]
            ):
                return False
        return (
            hashlib.sha256(Path(_COLUMN_MIXINS.__file__).read_bytes()).hexdigest()
            == "dddb967875942c5a72b7c3086112679945a2f0e4dc86334c9c4c417cc254ee28"
            and type(_COLUMN_GETITEM) in (types.MethodDescriptorType, types.WrapperDescriptorType)
            and _COLUMN_GETITEM.__objclass__ is _column._ColumnGetitemShim
        )
    except Exception:
        return False


_SOURCE_OK = _sources()


def _runtime():
    return (
        _SOURCE_OK
        and sys.modules.get(__name__) is _MODULE
        and _ORIGINAL is _EXPECTED_ORIGINAL
        and _FUNCTION is _EXPECTED_FUNCTION
        and type(_EXPECTED_FUNCTION) is types.BuiltinFunctionType
        and _EXPECTED_FUNCTION.__self__ is _NATIVE
        and _EXPECTED_FUNCTION.__module__ == "rastropy._native"
        and _EXPECTED_FUNCTION.__name__ == "index_dense_relabel"
        and vars(_NATIVE).get("index_dense_relabel") is _EXPECTED_FUNCTION
        and np.ndarray.view is _VIEW
        and np.array is _COPY
        and Column.__getitem__ is _COLUMN_GETITEM
        and Column.__iter__ is np.ndarray.__iter__
        and sys.modules.get("astropy.table._column_mixins") is _COLUMN_MIXINS
        and _epv._guards is _EPV_GUARD
        and _EPV_GUARD.__code__ is _EPV_CODE
        and _EPV_GUARD()
    )


def _guard(scope, entering=False):
    if any(
        namespace.get(name) is not fn or fn.__code__ is not code
        for namespace, name, fn, code in _LOCAL_BINDINGS
    ):
        return False
    if not _runtime():
        return False
    if (
        sys.modules.get(_epochs.__name__) is not _EPOCH_MODULE
        or vars(_epochs).get("_validated_lightkurve_formats") is not _EPOCH_VALIDATE
        or vars(_epochs).get("_epoch_instance") is not _EPOCH_INSTANCE
    ):
        return False
    if scope._epoch_proof is not None and _EPOCH_VALIDATE(scope._epoch_proof) is None:
        return False
    if vars(_SLICED).get("replace_rows") is not (_EXPECTED_ORIGINAL if entering else scope.wrapped):
        return False
    if vars(Table).get("_new_from_slice") is not (_SLICE if entering else scope.slice_rows):
        return False
    if any(vars(owner).get(name) is not fn for owner, name, fn in _BINDINGS):
        return False
    if any(getattr(owner, name) is not fn for owner, name, fn in _LOOKUPS):
        return False
    if any(
        fn.__code__ is not code or fn.__defaults__ is not defaults or fn.__kwdefaults__ is not kw
        for fn, code, defaults, kw in _STATES
    ):
        return False
    for module in _SOURCE_HASHES:
        if sys.modules.get(module.__name__) is not module:
            return False
    for cls in (_SLICED, _INDEX, _SORTED):
        if any(name in vars(cls) for name in ("__getattribute__", "__setattr__")):
            return False
    for tool in range(6):
        if any(_epv._MONITOR_GETLOCAL(tool, code) for code in _LOCAL_CODES):
            return False
    return True


def _plain(value, depth=0):
    if type(value) in (type(None), bool, int, float, complex, str, bytes):
        return True
    if depth > 8 or type(value) not in (dict, list, tuple) or len(value) > 2048:
        return False
    if type(value) is dict:
        return all(_plain(k, depth + 1) and _plain(v, depth + 1) for k, v in value.items())
    return all(_plain(item, depth + 1) for item in value)


def _domain(index, gather, *, _epoch_proof=None):
    if _epoch_proof is not None and _EPOCH_VALIDATE(_epoch_proof) is None:
        return None
    if type(index) is not _SLICED or type(gather) not in (_ARRAY, Column):
        return None
    if type(gather) is Column:
        gather_raw = vars(gather)
        if (
            gather_raw.get("_unit") is not None
            or gather_raw.get("indices")
            or not _plain(gather_raw.get("_meta"))
        ):
            return None
    raw = vars(index)
    if any(name in raw for name in ("orig_coords", "replace_rows")):
        return None
    if raw.get("original") is not True or raw.get("_frozen") is not False:
        return None
    original = raw.get("index")
    if type(original) is not _INDEX or vars(original).get("engine") is not _SORTED:
        return None
    if "replace_rows" in vars(original):
        return None
    engine = vars(original).get("data")
    if type(engine) is not _SORTED:
        return None
    engine_raw = vars(engine)
    if "replace_rows" in engine_raw:
        return None
    data, labels = engine_raw.get("data"), engine_raw.get("row_index")
    if type(data) not in (Table, QTable) or type(labels) not in (_ARRAY, Column):
        return None
    data_raw = vars(data)
    if any(
        name in data_raw for name in ("_new_from_slice", "_make_table_from_cols", "__getitem__")
    ):
        return None
    if not _plain(data_raw.get("_meta")):
        return None
    for column in data.columns.values():
        column_raw = vars(column)
        if any(
            name in column_raw
            for name in (
                "__getitem__",
                "__array_finalize__",
                "_copy_attrs",
                "_apply",
                "replicate",
                "copy",
            )
        ):
            return None
        if type(column) not in (Column, Time) or not _plain(vars(column).get("_meta")):
            return None
        if type(column) is Column:
            if (
                column.dtype.kind not in "biufSU"
                or column.dtype.metadata is not None
                or vars(column).get("indices")
            ):
                return None
        else:
            format_value = vars(column).get("_time")
            if type(format_value) not in _FORMAT_TYPES:
                if not _EPOCH_INSTANCE(_epoch_proof, format_value):
                    return None
                format_name = vars(column).get("_format")
                if type(format_name) is not str or format_name not in ("bkjd", "btjd"):
                    return None
            if (
                type(Time.FORMATS) is not dict
                or Time.FORMATS.get(column.format) is not type(format_value)
                or column.masked
                or any(type(value) is not _ARRAY for value in (column.jd1, column.jd2))
            ):
                return None
    if not (
        gather.ndim == labels.ndim == 1
        and gather.dtype is labels.dtype is _INTP
        and gather.flags.c_contiguous
        and labels.flags.c_contiguous
        and gather.flags.aligned
        and labels.flags.aligned
        and gather.dtype.metadata is None
        and labels.dtype.metadata is None
        and 256 <= labels.size <= 10_000_000
        and 0 < gather.size <= labels.size
        and len(data) == labels.size
    ):
        return None
    return engine, _VIEW(labels, type=_ARRAY), _VIEW(gather, type=_ARRAY)


def _checked_positions(table, item):
    """Normalize once only when no custom column or index can observe the key."""
    if type(table) is not Table and type(table) is not QTable:
        local = sys.modules.get("rastropy.table")
        if type(local) is not types.ModuleType or not any(
            type(table) is vars(local).get(name) for name in ("Table", "QTable")
        ):
            return None
    if (
        type(_POSITIONS) is not types.BuiltinFunctionType
        or _POSITIONS.__self__ is not _NATIVE
        or _POSITIONS.__name__ != "table_list_positions"
        or vars(_NATIVE).get("table_list_positions") is not _POSITIONS
        or type(table)._new_from_slice is not Table._new_from_slice
        or type(table)._make_table_from_cols is not Table._make_table_from_cols
        or _column.ColumnInfo.slice_indices is not _info.BaseColumnInfo.slice_indices
    ):
        return None
    state = vars(table)
    columns = state.get("columns")
    if (
        type(columns) is not _table.TableColumns
        or not columns
        or state.get("_copy_indices") is not True
        or "_make_table_from_cols" in state
        or not _plain(state.get("_meta"))
    ):
        return None
    indices = []
    n = None
    for name, col in columns.items():
        if type(name) is not str or type(col) is not Column:
            return None
        raw = vars(col)
        if (
            col.ndim == 0
            or col.dtype.kind not in "biufcSU"
            or col.dtype.metadata is not None
            or type(raw.get("indices")) is not list
            or type(raw.get("info")) is not _column.ColumnInfo
            or not _plain(raw.get("_meta"))
            or raw.get("_unit") is not None
            or not _plain(raw.get("_format"))
            or not _plain(raw.get("description"))
            or any(key in raw for key in ("_copy_attrs", "__array_finalize__", "__getitem__"))
            or (n is not None and len(col) != n)
        ):
            return None
        n = len(col)
        indices.extend(raw["indices"])
    positions = _POSITIONS(item, n) if type(item) is list else item
    if positions is None:
        return None
    for entry in indices:
        if (
            type(entry) is not _SLICED
            or not vars(entry).keys() <= {"index", "original", "_frozen", "start", "_stop", "step"}
            or type(entry.index) is not _INDEX
            or not vars(entry.index).keys() <= {"engine", "columns", "data"}
            or type(entry.index.columns) is not list
            or any(type(c) is not Column for c in entry.index.columns)
            or _domain(entry, positions) is None
        ):
            return None
    return positions


def _list_positions(table, item):
    return _checked_positions(table, item) if type(item) is list else None


def _direct_positions(table, positions):
    """May a private Rust result replace list creation and normalization?"""
    owner = _CONTEXT.get()
    if (
        type(owner) is not IndexRelabelScope
        or not owner.active
        or owner is not _ACTIVE
        or threading.get_ident() != owner.owner
        or owner.slice_rows is _SLICE
        or type(table) is not Table
        or "_new_from_slice" in vars(table)
        or type(positions) is not _ARRAY
        or positions.ndim != 1
        or positions.dtype is not _INTP
        or not positions.flags.aligned
        or not positions.flags.c_contiguous
        or not 128 <= len(positions) <= 4_000_000
        or not _GUARD(owner)
        or _checked_positions(table, positions) is None
    ):
        return False
    # Table.__len__ would populate its lazy _first_colname cache. The
    # eligibility check has already verified equal ordinary Column lengths.
    n = len(next(iter(table.columns.values())))
    if n > 10_000_000 or positions.min() < 0 or positions.max() >= n:
        return False
    owner.counts["direct_gathers"] += 1
    return True


def _record_root(col):
    # Never infer a buffer from a pointer. Follow standard NumPy views to
    # their actual owner and inspect its entire packed record description.
    value = col.base
    for _ in range(12):
        if type(value) is not _ARRAY and type(value) is not np.recarray:
            return None
        if value.base is None:
            return value if type(value) is _ARRAY and value.flags.owndata else None
        value = value.base
    return None


def _record_slice(table, positions, *, from_list=False):
    if (
        len(positions) < 4096
        or type(table) is not Table
        or not 2 <= len(table.columns) <= 256
        or vars(table).get("_masked") is not False
        or type(_RECORDS) is not types.BuiltinFunctionType
        or _RECORDS.__self__ is not _NATIVE
        or _RECORDS.__name__ != "table_gather_records"
        or vars(_NATIVE).get("table_gather_records") is not _RECORDS
        or np.zeros is not _ZEROS
        or Column.__array_interface__ is not _ARRAY.__array_interface__
    ):
        return None
    cols = list(table.columns.values())
    root = _record_root(cols[0])
    if (
        root is None
        or root.ndim != 1
        or not root.flags.c_contiguous
        or root.dtype.names != tuple(table.columns)
        or root.dtype.hasobject
        or root.dtype.metadata is not None
        or len(root.dtype.fields) != len(cols)
        or not 1 <= len(root) <= 10_000_000
        or not 1 <= root.itemsize <= 4096
        or len(positions) * root.itemsize > 512 << 20
    ):
        return None
    base = root.__array_interface__["data"][0]
    offset = 0
    for name, col in table.columns.items():
        field = root.dtype.fields[name]
        if len(field) != 2:
            return None
        dtype, pos = field
        if (
            _record_root(col) is not root
            # FITS may expose a big-endian view of a native record descriptor.
            # The live Column specifies interpretation. The owner supplies bytes.
            or col.dtype.newbyteorder("=") != dtype.newbyteorder("=")
            or dtype.metadata is not None
            or not col.itemsize
            or col.ndim != 1
            or col.shape != root.shape
            or col.strides != root.strides
            or pos != offset
            or col.__array_interface__["data"][0] != base + pos
            or type(vars(col).get("_name")) is not str
            or vars(col)["_name"] != name
            or any(len(ix.index.columns) != 1 for ix in col.indices)
        ):
            return None
        offset += col.itemsize
    if offset != root.itemsize:
        return None
    if not from_list and (positions.min() < 0 or positions.max() >= len(root)):
        return None
    # The same shape, dtype, independent ndarray base and writeable flags as
    # one-dimensional Column advanced indexing, including non-native fields.
    outputs = [_ZEROS(len(positions), dtype=c.dtype) for c in cols]
    try:
        _RECORDS(root.view(np.uint8), positions, [a.view(np.uint8) for a in outputs])
    except (TypeError, ValueError):
        return None
    selected = Table(masked=table.masked)
    if table.meta:
        selected.meta = table.meta.copy()
    selected.primary_key = table.primary_key
    newcols = []
    for original, array in zip(cols, outputs, strict=True):
        new = _VIEW(array, type=Column)
        new.__array_finalize__(original)
        if original.indices:
            # Astropy still decides whether to rebuild or copy the index.
            # Single-column indices need no cross-column reconciliation.
            original.info._copy_indices = table._copy_indices
            new = original.info.slice_indices(new, positions, len(original))
            original.info._copy_indices = True
        newcols.append(new)
    table._make_table_from_cols(selected, newcols, verify=False, names=table.columns.keys())
    record_dispatch("table.gather.records", "rust", "packed")
    return selected


class ScopeError(RuntimeError):
    pass


class IndexRelabelScope:
    def __init__(self, *, _epoch_proof=None, lists=False, records=False):
        self._epoch_proof = _epoch_proof
        self.counts, self.fallbacks, self.issues = Counter(), Counter(), []
        self.active = self.entered = self.installed = self.restored = False
        self.owner = self.token = None
        scope, original, guard, native, copy = (
            self,
            _EXPECTED_ORIGINAL,
            _GUARD,
            _EXPECTED_FUNCTION,
            _COPY,
        )

        @functools.wraps(original)
        def wrapped(index, *args, **kwargs):
            def fallback(reason):
                scope.fallbacks[reason] += 1
                return original(index, *args, **kwargs)

            if (
                not scope.active
                or threading.get_ident() != scope.owner
                or _CONTEXT.get() is not scope
            ):
                return original(index, *args, **kwargs)
            if not guard(scope):
                return fallback("runtime_or_binding")
            if len(args) == 1 and not kwargs:
                gather = args[0]
            elif not args and set(kwargs) == {"col_slice"}:
                gather = kwargs["col_slice"]
            else:
                return fallback("signature")
            admitted = _domain(index, gather, _epoch_proof=scope._epoch_proof)
            if admitted is None:
                return fallback("owner_or_array_domain")
            engine, labels, native_gather = admitted
            scope.counts["native_attempts"] += 1
            try:
                result = native(labels, native_gather)
            except (TypeError, ValueError):
                return fallback("native_buffer_domain")
            if result is None:
                return fallback("partition_or_resource_domain")
            keep, rows = result
            if not (
                type(keep) is type(rows) is _ARRAY
                and keep.dtype is _BOOL
                and rows.dtype is _INTP
                and keep.shape == labels.shape
                and rows.shape == gather.shape
                and keep.flags.c_contiguous
                and rows.flags.c_contiguous
            ):
                return fallback("native_output_domain")
            # Preserve genuine key-data slicing, assignment order and objects.
            # Original replaces key data before allocating its public row array.
            engine.data = engine.data[keep]
            engine.row_index = copy(rows, copy=True, order="C", subok=False)
            scope.counts["accepted"] += 1
            scope.counts["rows"] += labels.size
            scope.counts["gather_rows"] += gather.size
            scope.counts["column_gathers"] += type(gather) is Column
            return None

        self.wrapped = wrapped

        @functools.wraps(_SLICE)
        def slice_rows(self, slice_):
            is_list = type(slice_) is list
            is_array = (
                records
                and type(slice_) is _ARRAY
                and slice_.ndim == 1
                and slice_.dtype is _INTP
                and slice_.flags.c_contiguous
                and slice_.flags.aligned
                and 4096 <= len(slice_) <= 4_000_000
            )
            if (
                ((is_list and 128 <= len(slice_) <= 4_000_000) or is_array)
                and scope.active
                and threading.get_ident() == scope.owner
                and _CONTEXT.get() is scope
                and guard(scope)
            ):
                positions = (
                    _list_positions(self, slice_) if is_list else _checked_positions(self, slice_)
                )
                if positions is not None:
                    result = _record_slice(self, positions, from_list=is_list) if records else None
                    if result is None:
                        result = _SLICE(self, positions)
                    else:
                        scope.counts["record_gathers"] += 1
                    if is_list:
                        scope.counts["list_gathers"] += 1
                        record_dispatch("table.gather", "rust", "positions")
                    return result
            return _SLICE(self, slice_)

        self.slice_rows = slice_rows if lists else _SLICE

    def __enter__(self):
        global _ACTIVE
        with _LOCK:
            if (
                threading.current_thread() is not threading.main_thread()
                or _ACTIVE is not None
                or self.entered
            ):
                raise ScopeError("one main-thread single-use index relabel owner required")
            if vars(_SLICED).get("replace_rows") is not _EXPECTED_ORIGINAL:
                raise ScopeError("original index binding changed")
            if sys.modules.get(__name__) is not _MODULE:
                raise ScopeError("stale scope module")
            install = _GUARD(self, entering=True)
            token = None
            try:
                token = _CONTEXT.set(self)
                self.token = token
                self.owner, self.active, self.entered = threading.get_ident(), True, True
                _ACTIVE = self
                if install:
                    _SLICED.replace_rows = self.wrapped
                    if self.slice_rows is not _SLICE:
                        Table._new_from_slice = self.slice_rows
                    self.installed = True
                return self
            except BaseException:
                if vars(_SLICED).get("replace_rows") is self.wrapped:
                    _SLICED.replace_rows = _EXPECTED_ORIGINAL
                if self.slice_rows is not _SLICE and Table._new_from_slice is self.slice_rows:
                    Table._new_from_slice = _SLICE
                if token is not None:
                    _CONTEXT.reset(token)
                if _ACTIVE is self:
                    _ACTIVE = None
                self.active = self.entered = self.installed = False
                self.owner = self.token = None
                raise

    def __exit__(self, kind, value, traceback):
        global _ACTIVE
        with _LOCK:
            if not self.active or _ACTIVE is not self or threading.get_ident() != self.owner:
                raise ScopeError("foreign/inactive exit")
            try:
                _CONTEXT.reset(self.token)
            except (ValueError, RuntimeError) as error:
                raise ScopeError("owning Context required") from error
            drift = self.installed and vars(_SLICED).get("replace_rows") is not self.wrapped
            if self.installed and self.slice_rows is not _SLICE:
                if vars(Table).get("_new_from_slice") is self.slice_rows:
                    Table._new_from_slice = _SLICE
                else:
                    self.issues.append("Table._new_from_slice replaced by another owner")
            if self.installed:
                _SLICED.replace_rows = _EXPECTED_ORIGINAL
            self.active, self.restored, _ACTIVE = False, not self.issues, None
        if drift:
            self.issues.append("SlicedIndex.replace_rows drift; original restored")
            if kind is None:
                raise ScopeError(self.issues[-1])
        return False

    def snapshot(self):
        return {
            "counts": dict(self.counts),
            "fallbacks": dict(self.fallbacks),
            "issues": list(self.issues),
            "installed": self.installed,
            "active": self.active,
            "restored": self.restored,
            "only_original_SlicedIndex_and_permutation_labels": True,
            "key_data_sliced_by_original_Astropy": True,
            "full_state_equivalence_proven": False,
        }


def accelerate_index_relabeling(*, lists=False, records=False):
    # Share the binning pipeline's source and live-class checks. Never import
    # an optional dependency to install a slicing hook.
    proof = None
    if (
        "lightkurve.time" in sys.modules
        and sys.modules.get(_epochs.__name__) is _EPOCH_MODULE
        and vars(_epochs).get("_lightkurve_epoch_formats") is _EPOCH_ISSUE
    ):
        proof = _EPOCH_ISSUE()
    return IndexRelabelScope(_epoch_proof=proof, lists=lists, records=records)


_GUARD = _guard
_LOCAL_BINDINGS = tuple(
    (globals(), name, globals()[name], globals()[name].__code__)
    for name in (
        "_runtime",
        "_guard",
        "_plain",
        "_domain",
        "_list_positions",
        "_checked_positions",
        "_direct_positions",
        "_record_root",
        "_record_slice",
        "_EPOCH_VALIDATE",
        "_EPOCH_INSTANCE",
    )
)


def _fixed_codes():
    result, seen = [], set()

    def visit(code):
        if id(code) in seen:
            return
        seen.add(id(code))
        result.append(code)
        for value in code.co_consts:
            if type(value) is types.CodeType:
                visit(value)

    for fn in (
        *_FUNCTIONS,
        _sources,
        _runtime,
        _guard,
        _plain,
        _domain,
        _list_positions,
        _checked_positions,
        _direct_positions,
        _record_root,
        _record_slice,
        IndexRelabelScope.__init__,
        IndexRelabelScope.__enter__,
        IndexRelabelScope.__exit__,
        accelerate_index_relabeling,
    ):
        visit(fn.__code__)
    return tuple(result) + _epochs._CODE_FAMILY


_LOCAL_CODES = _fixed_codes()
