"""Integer, ASCII and Time lookup against Astropy's current SortedArray, without a cache."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType, ModuleType

import astropy
import numpy as np
from astropy.table import Column, Table, TableColumns
from astropy.table import index as ix
from astropy.table import sorted_array as sa
from astropy.table.column import ColumnInfo
from astropy.time import Time

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

from . import _time_lookup

_GET = ix.TableLoc._get_row_idxs_as_list
_SELECT = ix.TableLoc.__getitem__
_SELECT_CODE = _SELECT.__code__
_SELECT_HELPERS = tuple(
    (name, fn, fn.__code__)
    for name in ("_get_index_id_and_item", "_get_row_idxs_as_list_or_int")
    for fn in (getattr(ix.TableLoc, name),)
)
_LOC = Table.loc
_INDICES = Table.loc_indices
_KERNEL = getattr(_native, "index_lookup", None)
_TEXT_KERNEL = getattr(_native, "index_lookup_ascii", None)
_CONTEXT = ContextVar("rastropy_table_lookup", default=None)
_MIN = 32
_MAX_CELLS = 32_000_000
_MAX_QUERIES = 2_000_000
_INT = np.dtype(np.int64)
_UINT = np.dtype(np.uint64)
_FLIP = np.uint64(1 << 63)
_BINDINGS = tuple(
    (cls, name, getattr(cls, name))
    for cls, names in (
        (ix, "TableIndices SlicedIndex Index TableLoc TableLocIndices"),
        (sa, "SortedArray _searchsorted"),
        (ix.TableIndices, "__getitem__"),
        (ix.SlicedIndex, "find sliced_coords columns col_position"),
        (ix.Index, "find col_position"),
        (sa.SortedArray, "find cols _get_key_slice"),
        (Column, "searchsorted __getitem__ __iter__ __array_finalize__ _copy_attrs view"),
        (TableColumns, "values"),
        (np, "asarray ascontiguousarray stack bitwise_xor"),
    )
    for name in names.split()
)


def _ready():
    return (
        threading.current_thread() is threading.main_thread()
        and acceleration_enabled()
        and astropy.__version__ == "7.2.4"
        and sys.byteorder == "little"
        and np.dtype(np.intp) == _INT
        and type(_KERNEL) is BuiltinFunctionType
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "index_lookup"
        and getattr(_native, "index_lookup", None) is _KERNEL
        and all(getattr(obj, name, None) is old for obj, name, old in _BINDINGS)
    )


def _plain(column, kinds="iu", *, strided=False):
    if type(column) is not Column:
        return False
    state = vars(column)
    # Avoid eliding callbacks from slicing/finalizing a Column or copying
    # its metadata. A missing _meta is handled after a successful lookup.
    return (
        column.ndim == 1
        and column.dtype.kind in kinds
        and column.dtype.metadata is None
        and column.flags.aligned
        and (strided or column.flags.c_contiguous)
        and type(state.get("indices")) is list
        and not state["indices"]
        and ("_meta" not in state or (type(state["_meta"]) is dict and not state["_meta"]))
        and state.get("_unit") is None
        and state.get("_format") is None
        and state.get("description") is None
        and (state.get("_name") is None or type(state["_name"]) is str)
        and (state.get("info") is None or type(state["info"]) is ColumnInfo)
        and "searchsorted" not in state
        and "view" not in state
    )


def _known_name(c, column_type, info_type):
    # TableIndices can inspect unrelated columns while locating the chosen
    # index. Only permit ordinary Column names or the admitted Time mixin.
    if type(c) is Column:
        return type(vars(c).get("_name")) is str and type(vars(c).get("info")) is ColumnInfo
    return (
        type(c) is column_type
        and type(vars(c).get("info")) is info_type
        and type(c.info._attrs.get("name")) is str
    )


def _engine(indices, index_id, column_type=Column, info_type=ColumnInfo):
    if type(index_id) is str:  # legacy syntax, already warned by TableLoc
        index_id = (index_id,)
    if (
        type(indices) is not ix.TableIndices
        or not indices
        or type(index_id) is not tuple
        or not 1 <= len(index_id) <= 4
        or any(type(name) is not str for name in index_id)
    ):
        return None
    for entry in indices:
        if (
            type(entry) is not ix.SlicedIndex
            or type(entry.index) is not ix.Index
            or type(entry.index.columns) is not list
            or any(not _known_name(c, column_type, info_type) for c in entry.index.columns)
            or not vars(entry).keys() <= {"index", "original", "_frozen", "start", "_stop", "step"}
            or not vars(entry.index).keys() <= {"engine", "columns", "data"}
        ):
            return None
    try:
        selected = indices[index_id]
    except IndexError:
        return None
    # SlicedIndex translates row coordinates for views. Keep its implementation
    # in charge of that, and of any in-progress frozen index rebuild.
    if (
        selected.original is not True
        or selected._frozen is not False
        or any(type(c) is not column_type for c in selected.index.columns)
    ):
        return None
    engine = selected.index.data
    if (
        type(engine) is not sa.SortedArray
        or selected.index.engine is not sa.SortedArray
        or not vars(engine).keys() <= {"data", "row_index", "num_cols", "unique"}
        or type(engine.data) is not Table
        or type(engine.data.columns) is not TableColumns
        or type(engine.num_cols) is not int
        or engine.num_cols != len(index_id)
        or len(engine.data.columns) != engine.num_cols
        or not (
            _plain(engine.row_index)
            or (
                type(engine.row_index) is np.ndarray
                and engine.row_index.ndim == 1
                and engine.row_index.flags.aligned
                and engine.row_index.flags.c_contiguous
                and engine.row_index.dtype.metadata is None
            )
        )
        or engine.row_index.dtype != _INT
    ):
        return None
    return engine


def _words(array):
    if array.dtype.kind == "u" and array.dtype.itemsize == 8:
        # Shift unsigned order to signed order, without any float conversions.
        return np.bitwise_xor(array, _FLIP).view(_INT)
    return np.ascontiguousarray(array, dtype=_INT)


def _list_words(values, dtype):
    if all(type(v) is dtype.type for v in values):
        return _words(np.asarray(values, dtype=dtype))
    if not all(type(v) is int for v in values) or dtype.type is np.uint64:
        # int64 and uint64 can have a float64 comparison type. Do not guess
        # NumPy's promotion for a Python int against a uint64 index.
        return None
    info = np.iinfo(dtype)
    if min(values) < info.min or max(values) > info.max:
        return None
    return np.asarray(values, dtype=_INT)


def _pack(item, columns):
    if type(item) is list:
        if len(columns) == 1:
            values = _list_words(item, columns[0].dtype)
            return None if values is None else values.reshape(1, -1)
        if any(type(k) is not tuple or len(k) != len(columns) for k in item):
            return None
        vectors = []
        for j, c in enumerate(columns):
            values = _list_words([row[j] for row in item], c.dtype)
            if values is None:
                return None
            vectors.append(values)
        return np.stack(vectors)
    if (
        len(columns) != 1
        or item.ndim != 1
        or item.dtype.type is not columns[0].dtype.type
        or item.dtype.metadata is not None
        or not item.flags.aligned
        or (type(item) is Column and not _plain(item))
    ):
        return None
    return _words(item.view(np.ndarray)).reshape(1, -1)


def _text_matches(item, column, rows, dense_names=True):
    # Astropy decodes S Column scalars to str. An S ndarray iterates as
    # bytes, for which the equality check in SortedArray.find can fail.
    if (
        type(_TEXT_KERNEL) is not BuiltinFunctionType
        or _TEXT_KERNEL.__self__ is not _native
        or _TEXT_KERNEL.__name__ != "index_lookup_ascii"
        or getattr(_native, "index_lookup_ascii", None) is not _TEXT_KERNEL
        or not _plain(column, "SU")
        or len(column) != len(rows)
        or not column.dtype.isnative
    ):
        return None
    unicode = column.dtype.kind == "U"
    width = column.itemsize // (4 if unicode else 1)
    if not 1 <= width <= 32 or len(rows) * ((width + 7) // 8) > _MAX_CELLS:
        return None
    if type(item) is list:
        # Never coerce a foreign scalar, silently truncate a name, or
        # remove a Python string's trailing NUL before Astropy sees it.
        if not all(
            (type(v) is str or type(v) is np.str_)
            and len(v) <= width
            and v.isascii()
            and "\0" not in v
            for v in item
        ):
            return None
        values = np.asarray(item, dtype=f"S{width}")
    else:
        if (
            (item.dtype.kind != "U" and not (type(item) is Column and item.dtype.kind == "S"))
            or (type(item) is Column and not _plain(item, "SU"))
            or not item.dtype.isnative
            or item.dtype.metadata is not None
            or not item.flags.aligned
            or not 0 < item.itemsize <= (128 if item.dtype.kind == "U" else 32)
        ):
            return None
        values = np.ascontiguousarray(item.view(np.ndarray))
    args = (
        column.view(np.ndarray).view("u1").reshape(len(rows), -1),
        rows.view(np.ndarray),
        values.view("u1").reshape(len(values), -1),
        unicode,
        values.dtype.kind == "U",
    )
    if dense_names and width >= 8 and len(item) >= 64 and len(item) * 8 >= len(rows):
        matches = _TEXT_KERNEL(*args, runs_only=True)
        if matches is not None:
            record_dispatch("table.index_lookup.runs", "rust", "ascii")
            return matches
    return _TEXT_KERNEL(*args)


def _lookup(proxy, index_id, item, item_is_sequence, dense_names=True, *, raw=False):
    if type(item) is slice:
        first = item.start if item.start is not None else item.stop
    elif type(item) is list and item:
        first = item[0]
    else:
        first = item
    if issubclass(type(first), Time) and _ready():
        return _time_lookup.lookup(proxy, index_id, item, item_is_sequence, type(first))
    if (
        item_is_sequence is not True
        or (type(item) is not np.ndarray and type(item) is not list and type(item) is not Column)
        or (type(item) is not list and item.ndim != 1)
        or not _MIN <= len(item) <= _MAX_QUERIES
        or not _ready()
    ):
        return None
    engine = _engine(proxy.indices, index_id)
    if engine is None:
        return None
    n = len(engine.row_index)
    width = engine.num_cols
    # The native lexicographic validation visits the full index once. Keep
    # small sparse queries on Astropy and cap the temporary normalization.
    if not 0 < n * width <= _MAX_CELLS or n > max(65536, 512 * len(item)):
        return None
    cols = engine.cols
    kind = str(width)
    if width == 1 and type(cols[0]) is Column and cols[0].dtype.kind in "SU":
        matches = _text_matches(item, cols[0], engine.row_index, dense_names)
        kind = "ascii"
    else:
        if not all(_plain(c) and len(c) == n for c in cols):
            return None
        queries = _pack(item, cols)
        if queries is None:
            return None
        vectors = [_words(c.view(np.ndarray)) for c in cols]
        keys = vectors[0].reshape(1, -1) if width == 1 else np.stack(vectors)
        matches = _KERNEL(keys, engine.row_index.view(np.ndarray), queries)
    if matches is None:
        return None
    # A successful reference query slices every key and the row labels.
    # Let Column itself materialize lazy metadata once, in that order.
    for column in (*cols, engine.row_index):
        if type(column) is Column and "_meta" not in vars(column):
            column[:1]
    # list(array) preserves the original np.int64 row scalars. tolist()
    # would silently turn them into ordinary Python ints.
    result = matches if raw else list(matches)
    record_dispatch("table.index_lookup", "rust", kind)
    return result


class _Local:
    def _get_row_idxs_as_list(self, index_id, item, item_is_sequence):
        current = ix.TableLoc._get_row_idxs_as_list
        if current is _GET:
            out = _lookup(self, index_id, item, item_is_sequence)
            if out is not None:
                return out
        return super()._get_row_idxs_as_list(index_id, item, item_is_sequence)


class TableLoc(_Local, ix.TableLoc):
    """Local Table.loc view with the original Astropy return path."""


class TableLocIndices(_Local, ix.TableLocIndices):
    """Local Table.loc_indices view with the original Astropy return path."""


@contextmanager
def scope(*, dense_names=True, direct=True):
    """Use the native batch lookup on Astropy's existing loc and loc_indices."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("index lookup requires the main thread")
    if _CONTEXT.get() is not None or ix.TableLoc._get_row_idxs_as_list is not _GET or not _ready():
        yield
        return
    active = True

    @wraps(_GET)
    def lookup(self, index_id, item, item_is_sequence):
        if (
            active
            and _CONTEXT.get() is lookup
            and ix.TableLoc._get_row_idxs_as_list is lookup
            and any(
                type(self) is cls
                for cls in (ix.TableLoc, ix.TableLocIndices, TableLoc, TableLocIndices)
            )
        ):
            out = _lookup(self, index_id, item, item_is_sequence, dense_names)
            if out is not None:
                return out
        return _GET(self, index_id, item, item_is_sequence)

    @wraps(_SELECT)
    def select(self, item):
        # A public loc_indices call, assignment or a direct call to the list
        # helper must still receive a real list of NumPy integer scalars.
        if (
            not active
            or _CONTEXT.get() is not lookup
            or type(self) is not ix.TableLoc
            or not (type(item) is list or type(item) is np.ndarray or type(item) is Column)
            or (type(item) is not list and item.ndim != 1)
            or not _MIN <= len(item) <= _MAX_QUERIES
            or ix.TableLoc.__getitem__ is not select
            or ix.TableLoc._get_row_idxs_as_list is not lookup
            or _SELECT.__code__ is not _SELECT_CODE
            or not _ready()
            or vars(self).keys() != {"table", "index_id", "indices"}
            or type(self.table) is not Table
            or any(
                getattr(ix.TableLoc, name, None) is not fn or fn.__code__ is not code
                for name, fn, code in _SELECT_HELPERS
            )
        ):
            return _SELECT(self, item)
        # Avoid loading the slicing machinery on lookup-only calls.
        slicing = sys.modules.get("rastropy._index_scope")
        if type(slicing) is not ModuleType or slicing._CONTEXT.get() is None:
            return _SELECT(self, item)
        index_id, query = self._get_index_id_and_item(item)
        rows = _lookup(self, index_id, query, True, dense_names, raw=True)
        if rows is None:
            # Preserve the first missing key and any earlier index side effects.
            rows = _GET(self, index_id, query, True)
        elif type(rows) is np.ndarray:
            if slicing._direct_positions(self.table, rows):
                record_dispatch("table.index_lookup.rows", "rust", "array")
            else:
                rows = list(rows)
        return self.table[rows]

    own_select = direct and ix.TableLoc.__getitem__ is _SELECT
    token = _CONTEXT.set(lookup)
    try:
        ix.TableLoc._get_row_idxs_as_list = lookup
        if own_select:
            ix.TableLoc.__getitem__ = select
        yield
    finally:
        active = False
        if own_select and ix.TableLoc.__getitem__ is select:
            ix.TableLoc.__getitem__ = _SELECT
        if ix.TableLoc._get_row_idxs_as_list is lookup:
            ix.TableLoc._get_row_idxs_as_list = _GET
        _CONTEXT.reset(token)
