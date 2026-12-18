"""Column preparation for ordinary scalar records and selected Table rows."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.table import Column, QTable, Row, Table, TableColumns
from astropy.table import table as reference
from astropy.table.mixins.registry import get_mixin_handler

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_OWNER = ContextVar("rastropy_table_rows", default=None)
_INIT = Table.__init__
_INDICES = getattr(_native, "table_row_indices", None)
_COLUMNS = getattr(_native, "table_row_columns", None)
_NAMES = reference._get_names_from_list_of_dict
_BINDINGS = (
    (Row, "__getattribute__", Row.__getattribute__),
    (Row, "__getitem__", Row.__getitem__),
    (Row, "keys", Row.keys),
    (Column, "__getitem__", Column.__getitem__),
    (Table, "_init_from_list_of_dicts", Table._init_from_list_of_dicts),
    (Table, "_init_from_dict", Table._init_from_dict),
    (Table, "_init_from_list", Table._init_from_list),
    (Table, "_convert_data_to_col", Table._convert_data_to_col),
)
_OPTIONS = {"rows", "data", "copy", "masked", "names", "meta", "copy_indices", "dtype"}
_MIN = 128


def _supported():
    return (
        _INDICES is not None
        and _COLUMNS is not None
        and sys.implementation.name == "cpython"
        and sys.version_info[:2] == (3, 12)
        and sys.byteorder == "little"
        and astropy.__version__ == "7.2.4"
        and np.__version__ == "2.5.5"
        and _INIT.__module__ == reference.__name__
        and reference._get_names_from_list_of_dict is _NAMES
        and reference.get_mixin_handler is get_mixin_handler
        and all(
            get_mixin_handler(k) is None
            for k in ("builtins.list", "builtins.tuple", "numpy.ndarray")
        )
        and all(getattr(t, k, None) is value for t, k, value in _BINDINGS)
        and not any(k in vars(Row) for k in ("_table", "_index", "__getattr__"))
        and getattr(_native, "table_row_indices", None) is _INDICES
        and getattr(_native, "table_row_columns", None) is _COLUMNS
    )


def _gather(rows, local):
    # Row.__getitem__ reads the underlying scalar. Rebuilding a Table of
    # these scalars discards units, formats, grouping and column metadata.
    # A normal Table slice would retain those and is not interchangeable.
    source = vars(rows[0]).get("_table")
    if not any(type(source) is cls for cls in (Table, QTable, *local)):
        return None
    columns = vars(source).get("columns")
    if type(columns) is not TableColumns or not 1 <= len(columns) <= 128:
        return None
    if len(rows) * len(columns) > 32_000_000:
        return None
    arrays = {}
    size = None
    for name, col in columns.items():
        if (
            type(name) is not str
            or type(col) is not Column
            or col.ndim != 1
            or col.dtype.kind not in "biufc"
            or col.dtype.itemsize > (16 if col.dtype.kind == "c" else 8)
            or col.dtype.metadata is not None
            or (size is not None and len(col) != size)
        ):
            return None
        size = len(col)
        arrays[name] = np.ndarray.view(col, np.ndarray)
    indices = _INDICES(rows, Row, source, size)
    if indices is None:
        return None
    for key, a in arrays.items():
        # Scalar reads canonicalize nonzero bool bytes and return native
        # byte order even for big-endian FITS columns.
        values = a[indices]
        arrays[key] = (
            values.view(np.uint8) != 0
            if a.dtype.kind == "b"
            else values.astype(a.dtype.newbyteorder("="), copy=False)
        )
    return arrays


def _prepare(rows, by_position, local):
    if type(rows[0]) is Row:
        data = _gather(rows, local)
        return (data, "indexed rows") if data is not None else None
    columns = _COLUMNS(rows, by_position)
    if columns is None:
        return None
    keys, values = columns
    if keys:
        return dict(zip(keys, values, strict=True)), "dictionaries"
    return values, "sequences"


def initialize(self, args, kw, local=()):
    """Call the original initializer exactly once, including on fallback."""
    if (
        len(args) > 1
        or (args and "data" in kw)
        or not kw.keys() <= _OPTIONS
        or kw.get("dtype") is not None
    ):
        return _INIT(self, *args, **kw)
    data = args[0] if args else kw.get("data")
    rows = kw.get("rows")
    positional = rows is not None
    if positional and data is not None:
        return _INIT(self, *args, **kw)
    if not positional:
        rows = data
    if (
        (type(rows) is not list and type(rows) is not tuple)
        or not _MIN <= len(rows) <= 4_000_000
        or (not positional and type(rows[0]) is not dict and type(rows[0]) is not Row)
    ):
        return _INIT(self, *args, **kw)
    names = kw.get("names")
    ready = None
    if (
        (names is None or (type(names) in (list, tuple) and all(type(x) is str for x in names)))
        and all(type(kw.get(k, False)) is bool for k in ("copy", "masked", "copy_indices"))
        and acceleration_enabled()
        and _supported()
    ):
        try:
            ready = _prepare(rows, positional, local)
        except (AttributeError, IndexError, OverflowError):
            # Stale or partially initialized Row. Let Astropy raise in its own order.
            pass
    if ready is None:
        record_dispatch("table.rows", "astropy", "delegated")
        return _INIT(self, *args, **kw)
    data, kind = ready
    options = kw.copy()
    options.pop("rows", None)
    options.pop("data", None)
    # Each prepared numeric array owns independent storage. Keep the original
    # copy setting for metadata because it controls nested object identity.
    if options.get("meta") is None:
        options["copy"] = False
    record_dispatch("table.rows", "rust", kind)
    return _INIT(self, data, **options)


@contextmanager
def scope():
    """Temporarily batch the row input of previously imported Astropy classes."""
    if (
        _OWNER.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or Table.__init__ is not _INIT
        or not acceleration_enabled()
        or not _supported()
    ):
        yield
        return
    owner = object()

    @wraps(_INIT)
    def init(self, *args, **kwargs):
        if (
            (type(self) is Table or type(self) is QTable)
            and _OWNER.get() is owner
            and threading.current_thread() is threading.main_thread()
            and Table.__init__ is init
        ):
            return initialize(self, args, kwargs)
        return _INIT(self, *args, **kwargs)

    token = _OWNER.set(owner)
    try:
        Table.__init__ = init
        yield
    finally:
        _OWNER.reset(token)
        if Table.__init__ is init:
            Table.__init__ = _INIT
