"""Stable numeric and byte string Column permutations and single-key index construction."""

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType

import numpy as np
from astropy.table import Column, Table, TableColumns
from astropy.table import index as ix
from astropy.table import sorted_array as sa
from astropy.table import table as tables

from rastropy import _native
from rastropy._config import record_dispatch

from . import _lookup

_COLUMN = np.ndarray.argsort
_TABLE = Table.argsort
_ADD = Table.add_index
_KERNEL = getattr(_native, "index_order", None)
_BYTE_KERNEL = getattr(_native, "index_byte_order", None)
_CONTEXT = ContextVar("rastropy_column_sort", default=None)
_MIN = 4096
_MAX = 32_000_000
_BINDINGS = tuple(
    (cls, name, getattr(cls, name))
    for cls, names in (
        (np, "zeros_like argsort"),
        (Column, "__array_function__ __array_wrap__ __len__"),
        (Table, "__getitem__ indices masked"),
        (TableColumns, "__getitem__ items"),
        (ix.Index, "__init__ table_cls"),
        (sa.SortedArray, "__init__"),
        (tables, "Column Index get_index"),
    )
    for name in names.split()
)


def _ready():
    return (
        np.__version__ in ("2.4.6", "2.5.5")
        and _lookup._ready()
        and type(_KERNEL) is BuiltinFunctionType
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "index_order"
        and getattr(_native, "index_order", None) is _KERNEL
        and all(getattr(cls, name, None) is value for cls, name, value in _BINDINGS)
    )


def _stable(options):
    # Only native Python keyword names and unambiguous requests. Let the
    # original descriptor parse bad, contradictory or positional arguments.
    if any(type(k) is not str or k not in ("axis", "kind", "order", "stable") for k in options):
        return False
    kind = options.get("kind")
    flag = options.get("stable")
    axis = options.get("axis", -1)
    return (
        type(axis) is int
        and axis in (-1, 0)
        and options.get("order") is None
        and (
            (kind is None and flag is True)
            or (type(kind) is str and kind in ("stable", "mergesort") and flag is None)
        )
    )


def _byte_order(col):
    if not (
        type(_BYTE_KERNEL) is BuiltinFunctionType
        and _BYTE_KERNEL.__self__ is _native
        and _BYTE_KERNEL.__name__ == "index_byte_order"
        and getattr(_native, "index_byte_order", None) is _BYTE_KERNEL
        and 1 <= col.itemsize <= 64
        and col.itemsize <= col.strides[0] <= 4096
        and _lookup._plain(col, "S", strided=True)
    ):
        return None
    # Expand just the last axis for packed names. For S1 the new axis
    # would retain a zero stride, so normalize that case separately.
    array = col.view(np.ndarray)
    if col.itemsize == 1:
        keys = np.ascontiguousarray(array.view(np.uint8)).reshape(-1, 1)
    else:
        keys = array[:, None].view(np.uint8)
    result = np.zeros_like(col, dtype=np.intp, order="C", subok=True)
    if not _BYTE_KERNEL(keys, result.view(np.ndarray)):
        return None  # discard a partial permutation, original input untouched
    record_dispatch("column.argsort", "rust", "bytes")
    return result


def _attempt(col):
    if (
        type(col) is not Column
        or col.ndim != 1
        or not _MIN <= len(col) <= _MAX
        or not _ready()
        or "argsort" in vars(col)
    ):
        return None
    if col.dtype.kind == "S":
        return _byte_order(col)
    if not _lookup._plain(col, "iuf"):
        return None
    array = col.view(np.ndarray)
    width = 0
    if array.dtype.kind == "f":
        if array.itemsize not in (4, 8):
            return None
        width = 8 * array.itemsize
        # Interpret bit patterns as signed integers in the input byte order.
        # Widen binary32 bits without converting any floating-point values.
        view = np.dtype(np.int32 if width == 32 else np.int64).newbyteorder(array.dtype.byteorder)
        words = np.ascontiguousarray(array.view(view), dtype=np.int64)
    else:
        words = _lookup._words(array)
    # The ndarray argsort descriptor returns a fresh, owning Column with
    # __array_finalize__ run against the original. A view would change base,
    # flags, metadata and subsequent behavior under resize or mutation.
    result = np.zeros_like(col, dtype=np.intp, order="C", subok=True)
    route = _KERNEL(words, result.view(np.ndarray), width)
    if route is None:
        return None
    record_dispatch("column.argsort", "rust", route)
    return result


def _local_key(table, keys):
    if (type(keys) is list or type(keys) is tuple) and len(keys) == 1:
        keys = keys[0]
    if (
        type(keys) is not str
        or not keys
        or Column.argsort is not _COLUMN
        or not _ready()
        or type(table.columns) is not TableColumns
        or table.primary_key is not None
        or type(vars(table).get("_masked")) is not bool
        or table.masked
    ):
        return None
    # Avoid triggering lazy descriptors or consulting an overridden index.
    for name, col in table.columns.items():
        if (
            type(name) is not str
            or type(col) is not Column
            or type(vars(col).get("indices")) is not list
            or col.indices
            or type(vars(col).get("info")) is not _lookup.ColumnInfo
        ):
            return None
    if keys not in table.columns:
        return None
    return table.columns[keys]


def single(table, keys, kind, reverse):
    if (
        type(kind) is not str
        or kind not in ("stable", "mergesort")
        or type(reverse) is not bool
        or Table.argsort is not _TABLE
    ):
        return None
    col = _local_key(table, keys)
    if col is None:
        return None
    order = _attempt(col)
    if order is None:
        return None
    return order[::-1] if reverse else order


def local_engine(table, names, unique):
    """Give Table.add_index an existing engine, without patching global classes."""
    if type(unique) is not bool or Table.add_index is not _ADD:
        return None
    col = _local_key(table, names)
    if col is None:
        return None
    order = _attempt(col)
    if order is None:
        return None
    # Mirror Index.__init__'s single ordinary Column branch. Astropy still
    # attaches the engine, owns the primary key and handles all later edits.
    rows = Column(order)
    data = Table([col[rows]])
    return sa.SortedArray(data, rows, unique=unique)


class _ColumnSort:
    """Leave subclass method resolution intact, including MaskedArray.argsort."""

    def __init__(self, function):
        self.function = function

    def __get__(self, instance, owner):
        if owner is Column:
            return self.function.__get__(instance, owner)
        # MaskedColumn inherits Column *before* MaskedArray. Binding a plain
        # function on Column would silently skip mask handling on fallback.
        return super(Column, owner if instance is None else instance).argsort


@contextmanager
def scope():
    """Temporarily intercept stable Column.argsort calls in the current context."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("column sorting requires the main thread")
    if (
        _CONTEXT.get() is not None
        or "argsort" in vars(Column)
        or Column.argsort is not _COLUMN
        or not _ready()
    ):
        yield
        return
    active = True

    @wraps(_COLUMN)
    def argsort(*args, **kwargs):
        if (
            active
            and _CONTEXT.get() is argsort
            and Column.argsort is argsort
            and len(args) == 1
            and type(args[0]) is Column
            and _stable(kwargs)
        ):
            result = _attempt(args[0])
            if result is not None:
                return result
        return _COLUMN(*args, **kwargs)

    descriptor = _ColumnSort(argsort)
    token = _CONTEXT.set(argsort)
    try:
        Column.argsort = descriptor
        yield
    finally:
        active = False
        if vars(Column).get("argsort") is descriptor:
            del Column.argsort
        _CONTEXT.reset(token)
