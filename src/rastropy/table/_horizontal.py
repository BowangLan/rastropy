"""Gather equal-length catalog columns while Astropy handles the public call."""

import sys
import threading
import weakref
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy import units as u
from astropy.table import Column, QTable, Table, TableColumns, operations
from astropy.table import table as reference
from astropy.table.column import ColumnInfo
from astropy.table.mixins.registry import get_mixin_handler

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

from .grouped import _plain_metadata

_PUBLIC = operations.hstack
_CALLER = getattr(_PUBLIC, "__code__", None)
_ORIGINAL = operations._hstack
_NAMES = getattr(_native, "hstack_names", None)
_FIELDS = getattr(_native, "hstack_fields", None)
_ACTIVE = ContextVar("rastropy_horizontal", default=None)
_MAX_TABLES = 512
_MAX_FIELDS = 4096
_MAX_BYTES = 2 << 30
_MAX_STRIDE = 65536
_MAX_ROWS = 1 << 24
_MAX_WIDTH = 256
_UNITS = (u.Unit, u.IrreducibleUnit, u.PrefixUnit, u.CompositeUnit, u.UnrecognizedUnit, type(u.mag))
_BINDINGS = (
    (operations, "get_col_name_map", operations.get_col_name_map),
    (operations, "_get_out_class", operations._get_out_class),
    (Table, "__getitem__", Table.__getitem__),
    (Table, "__setitem__", Table.__setitem__),
    (Table, "__len__", Table.__len__),
    (Table, "colnames", Table.colnames),
    (Table, "add_column", Table.add_column),
    (Table, "_convert_data_to_col", Table._convert_data_to_col),
    (Table, "_convert_col_for_table", Table._convert_col_for_table),
    (Table, "_make_table_from_cols", Table._make_table_from_cols),
    (QTable, "_convert_data_to_col", QTable._convert_data_to_col),
    (QTable, "_convert_col_for_table", QTable._convert_col_for_table),
    (Column, "__new__", Column.__new__),
    (Column, "__getitem__", Column.__getitem__),
    (Column, "__array_finalize__", Column.__array_finalize__),
    (Column, "_copy_attrs", Column._copy_attrs),
    (Column, "__setattr__", Column.__setattr__),
    (reference, "get_mixin_handler", get_mixin_handler),
)
_ATTRIBUTES = frozenset(
    ("_parent_table", "indices", "_name", "_unit", "_format", "description", "_meta", "info")
)
_SLICED = _ATTRIBUTES - {"_meta"}


def _supported():
    return (
        _NAMES is not None
        and _FIELDS is not None
        and _CALLER is not None
        and sys.implementation.name == "cpython"
        and sys.version_info[:2] == (3, 12)
        and sys.byteorder == "little"
        and astropy.__version__ == "7.2.4"
        and np.__version__ == "2.5.5"
        and getattr(_ORIGINAL, "__module__", None) == operations.__name__
        and getattr(_PUBLIC, "__module__", None) == operations.__name__
    )


def _bindings():
    return (
        getattr(_native, "hstack_names", None) is _NAMES
        and getattr(_native, "hstack_fields", None) is _FIELDS
        and all(getattr(cls, key, None) is value for cls, key, value in _BINDINGS)
        and get_mixin_handler("astropy.table.column.Column") is None
    )


def _plain(col, key, parent, qtable):
    # Read raw state. Even querying a missing .meta or .info can initialize
    # it, which would be visible if duplicate names make Astropy raise.
    if type(col) is not Column or type(key) is not str:
        return False
    state = vars(col)
    if state.keys() != _ATTRIBUTES and state.keys() != _SLICED:
        return False
    unit = state["_unit"]
    info = state["info"]
    meta = state.get("_meta")
    return (
        type(state["_name"]) is str
        and state["_name"] == key
        and type(state["_parent_table"]) is weakref.ReferenceType
        and state["_parent_table"]() is parent
        and type(state["indices"]) is list
        and not state["indices"]
        and type(info) is ColumnInfo
        and type(info._attrs) is dict
        and not info._attrs
        and (
            "_meta" not in state
            or (type(meta) is dict and (not meta or _plain_metadata(meta, set(), [4096])))
        )
        and (state["description"] is None or type(state["description"]) is str)
        and (state["_format"] is None or type(state["_format"]) is str)
        # Unit(unit) returns the object via a cached-property lookup. Missing
        # caches must be populated by Astropy in its normal order.
        and (
            unit is None
            or (
                not qtable
                and any(type(unit) is cls for cls in _UNITS)
                and "_physical_type_id" in vars(unit)
            )
        )
        and col.ndim in (1, 2)
        and col.dtype.char in "?bBhHiIlLqQefdFDSU"
        and col.dtype.metadata is None
        and (col.ndim == 1 or col.strides[1] == col.itemsize)
    )


def _plan(tables, join_type, pattern, labels):
    from . import QTable as LocalQTable
    from . import Table as LocalTable

    if (
        type(tables) is not list
        or not 2 <= len(tables) <= _MAX_TABLES
        or type(join_type) is not str
        or join_type not in ("inner", "outer", "exact")
        or type(pattern) is not str
        or pattern != "{col_name}_{table_name}"
    ):
        return None
    cls = type(tables[0])
    if not any(cls is t for t in (Table, QTable, LocalTable, LocalQTable)):
        return None
    if labels is None:
        labels = [str(i + 1) for i in range(len(tables))]
    elif (
        (type(labels) is not tuple and type(labels) is not list)
        or len(labels) != len(tables)
        or not all(type(s) is str and len(s) <= 256 for s in labels)
    ):
        return None

    qtable = cls is QTable or cls is LocalQTable
    groups = []
    inputs = []
    rows = None
    total = 0
    for table in tables:
        if type(table) is not cls:
            return None
        state = vars(table)
        columns = state.get("columns")
        if (
            state.get("_masked") is not False
            or state.get("_column_class") is not Column
            or type(columns) is not TableColumns
            or not 1 <= len(columns) <= _MAX_FIELDS - len(inputs)
            or state.get("primary_key") is not None
            or (
                state.get("_first_colname") is not None and type(state["_first_colname"]) is not str
            )
            or not _plain_metadata(state.get("_meta"), set(), [4096])
        ):
            return None
        names = []
        for key, col in columns.items():
            if not _plain(col, key, table, qtable) or not 1 <= len(key) <= 256:
                return None
            if rows is None:
                rows = len(col)
                if not 2 <= rows <= _MAX_ROWS:
                    return None
            width = col.itemsize * (col.shape[1] if col.ndim == 2 else 1)
            total += rows * width
            if (
                len(col) != rows
                or not 1 <= width <= _MAX_WIDTH
                or not width <= col.strides[0] <= _MAX_STRIDE
                or total > _MAX_BYTES
            ):
                return None
            names.append(key)
            inputs.append(col)
        groups.append(names)

    try:
        replacements = _NAMES(groups, labels)
    except UnicodeEncodeError:
        # Python also accepts unpaired surrogates in a name.
        return None
    if replacements is None:
        return None
    keys = (k for group in groups for k in group)
    return inputs, [new or key for key, new in zip(keys, replacements, strict=True)]


def _assemble(tables, inputs, names):
    # Astropy first reads all input lengths after column-name resolution.
    for table in tables:
        len(table)
    out = type(tables[0])()
    arrays = [np.empty(col.shape, dtype=col.dtype) for col in inputs]
    views = [np.asarray(c)[:, None] if c.ndim == 1 else np.asarray(c) for c in inputs]
    _FIELDS([v.view(np.uint8) for v in views], [v.reshape(-1).view(np.uint8) for v in arrays])

    columns = []
    for old, array, name in zip(inputs, arrays, names, strict=True):
        # A view of the fresh, owning ndarray matches the storage chain from
        # Column(data=old[:], copy=True). Finalization sets indices and the
        # parent. Keep descriptor-based deepcopy for nonempty dictionaries.
        col = array.view(Column)
        col._name = name
        col._unit = old.unit
        col._format = old.format
        col.description = old.description
        if old.meta:
            col.meta = old.meta
        else:
            col._meta = {}
        col.info  # add_column reads .info.name even for an ordinary Column
        columns.append(col)
    out._make_table_from_cols(out, columns, verify=False, names=names)
    len(out)  # adding the second column initializes the result's length cache
    return out


@contextmanager
def scope():
    """Leave validation, input conversion and metadata merging to Astropy."""
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or not _supported()
        or operations._hstack is not _ORIGINAL
    ):
        yield
        return
    owner = object()

    @wraps(_ORIGINAL)
    def horizontal(*args, **kwargs):
        if (
            len(args) == 4
            and not kwargs
            and _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and operations._hstack is horizontal
            and sys._getframe(1).f_code is _CALLER
            and _bindings()
        ):
            plan = _plan(*args)
            if plan is not None:
                result = _assemble(args[0], *plan)
                record_dispatch("table.hstack", "rust", "equal rows")
                return result
        record_dispatch("table.hstack", "astropy", "delegated")
        return _ORIGINAL(*args, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        operations._hstack = horizontal
        yield
    finally:
        _ACTIVE.reset(token)
        if operations._hstack is horizontal:
            operations._hstack = _ORIGINAL


@wraps(_PUBLIC)
def hstack(*args, **kwargs):
    with scope():
        return _PUBLIC(*args, **kwargs)
