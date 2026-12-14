"""Numeric structured sorting while keeping Astropy's mutable Table.sort."""

import functools
import inspect
import threading
from contextvars import ContextVar
from types import BuiltinFunctionType

import astropy
import numpy as np
from astropy.table import Column, QTable, Table
from astropy.table import table as reference
from astropy.table.column import ColumnInfo
from astropy.units import Quantity
from astropy.units.quantity import QuantityInfo

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch
from rastropy._table_scope import _canonical

_ORIGINAL = Table.argsort
_SIGNATURE = inspect.signature(_ORIGINAL)
_KERNEL = getattr(_native, "table_argsort", None)
_ACTIVE = None
_CONTEXT = ContextVar("rastropy_catalog_order", default=None)
_METHODS = {
    name: getattr(Table, name)
    for name in ("as_array", "__len__", "masked", "has_masked_columns", "has_masked_values")
}
_HELPERS = (reference.get_index, reference.descr, np.argsort)
_DEFAULT_ERRORS = {"divide": "warn", "over": "warn", "invalid": "warn", "under": "ignore"}


def _runtime():
    return (
        astropy.__version__ == "7.2.4"
        and np.__version__ == "2.5.5"
        and np.dtype(np.intp).itemsize == 8
        and np.geterr() == _DEFAULT_ERRORS
        and type(_KERNEL) is BuiltinFunctionType
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "table_argsort"
        and getattr(_native, "table_argsort", None) is _KERNEL
        and reference.get_index is _HELPERS[0]
        and reference.descr is _HELPERS[1]
        and reference.np is np
        and np.argsort is _HELPERS[2]
    )


def _prepare(table, keys):
    fields = vars(table)
    columns = fields.get("columns")
    if (
        type(columns) is not reference.TableColumns
        or fields.get("_masked") is not False
        or not columns
        or table.primary_key is not None
        or "as_array" in fields
        or any(getattr(type(table), name) is not fn for name, fn in _METHODS.items())
    ):
        return None
    if keys is not None and type(keys) not in (list, tuple):
        return None
    if keys and len(keys) == 1:
        # Astropy calls the column's own argsort (different type and tie order).
        return None
    names = keys or list(columns)
    if (
        not 1 <= len(names) <= 8
        or any(type(name) is not str or not name or name not in columns for name in names)
        or len(set(names)) != len(names)
    ):
        return None
    # as_array creates a structured MaskedArray if *any* column is masked.
    # Even unselected columns must have ordinary descriptors and no indices.
    n = None
    for name, col in columns.items():
        if type(name) is not str or type(col) not in (Column, Quantity):
            return None
        attrs = vars(col)
        expected = ColumnInfo if type(col) is Column else QuantityInfo
        if (
            type(attrs.get("info")) is not expected
            or "mask" in attrs
            or col.info.name != name
            or type(col.info.indices) is not list
            or col.info.indices
        ):
            return None
        if n is None:
            n = len(col)
            if not 4096 <= n <= 32_000_000:
                return None
        elif len(col) != n:
            return None
    selected = [columns[k] for k in names]
    for a in selected:
        dt = a.dtype
        if (
            a.ndim != 1
            or dt.metadata is not None
            or not (
                dt.kind in "iu"
                and dt.itemsize in (1, 2, 4, 8)
                or dt.kind == "b"
                and dt.itemsize == 1
                or dt.kind == "f"
                and dt.itemsize in (4, 8)
            )
        ):
            return None
    # Astropy materialization calls len(self), populating its lazy name cache.
    if len(table) != n:
        return None
    # Parsing the string dtype "u1" can reset the caller's C errno.
    return [(np.ascontiguousarray(np.asarray(a)).view(np.uint8), a.dtype.str) for a in selected]


def _attempt(table, keys, kind, reverse):
    if (
        type(reverse) is not bool
        or (
            kind is not None
            and (
                type(kind) is not str
                or kind not in ("stable", "mergesort", "quicksort", "heapsort")
            )
        )
        or not _runtime()
    ):
        return None
    columns = _prepare(table, keys)
    if columns is None:
        return None
    result = _KERNEL(columns, kind or "quicksort")
    if result is None:
        return None
    order, route = result
    record_dispatch("table.argsort", "rust", route)
    return order[::-1] if reverse else order


def local(table, keys, kind, reverse):
    from . import QTable as LocalQTable
    from . import Table as LocalTable

    if (
        type(table) in (LocalTable, LocalQTable)
        and acceleration_enabled()
        and (
            Table.argsort is _ORIGINAL or (_ACTIVE is not None and Table.argsort is _ACTIVE.wrapper)
        )
    ):
        order = _attempt(table, keys, kind, reverse)
        if order is not None:
            return order
    return Table.argsort(table, keys, kind, reverse)


class SortScope:
    """Temporarily replace the reference argsort on the main thread."""

    def __init__(self):
        self.used = self.restored = False
        self.accepted = self.declined = 0

    def __enter__(self):
        global _ACTIVE
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Table sorting requires main-thread entry")
        if self.used or _ACTIVE is not None:
            raise RuntimeError("nested or reused Table sorting scope")
        if Table.argsort is not _ORIGINAL or QTable.argsort is not _ORIGINAL:
            raise RuntimeError("Table.argsort was replaced")
        _canonical(_ORIGINAL, {})

        @functools.wraps(_ORIGINAL)
        def wrapper(*args, **kwargs):
            if (
                _ACTIVE is self
                and _CONTEXT.get() is self
                and threading.current_thread() is threading.main_thread()
                and Table.argsort is wrapper
                and acceleration_enabled()
            ):
                try:
                    bound = _SIGNATURE.bind(*args, **kwargs)
                except TypeError:
                    pass
                else:
                    bound.apply_defaults()
                    t = bound.arguments["self"]
                    if type(t) in (Table, QTable):
                        order = _attempt(
                            t,
                            bound.arguments["keys"],
                            bound.arguments["kind"],
                            bound.arguments["reverse"],
                        )
                        if order is not None:
                            self.accepted += 1
                            return order
                self.declined += 1
            return _ORIGINAL(*args, **kwargs)

        self.wrapper = wrapper
        self.used = True
        self._token = _CONTEXT.set(self)
        _ACTIVE = self
        Table.argsort = wrapper
        return self

    def __exit__(self, exc_type, exc_value, tb):
        global _ACTIVE
        if _ACTIVE is not self or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Table sorting scope owner mismatch")
        _CONTEXT.reset(self._token)
        _ACTIVE = None
        if Table.argsort is not self.wrapper:
            raise RuntimeError("refusing to overwrite a replacement Table.argsort")
        Table.argsort = _ORIGINAL
        self.restored = True
