"""Copy same-schema tables, including unmasked two-part event times."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.table import Column, QTable, Table, TableColumns, operations
from astropy.table.column import ColumnInfo
from astropy.time import Time
from astropy.time.core import TimeInfo
from astropy.utils import metadata

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_ORIGINAL = operations._vstack
_PUBLIC = operations.vstack
_PACK = getattr(_native, "stack_bytes", None)
_ARRAY = getattr(_native, "stack_array", None)
_ACTIVE = ContextVar("rastropy_stack", default=None)
_MAX_BYTES = 512 << 20
_MAX_COLUMNS = 1024
_MAX_PARTS = 65536
_MIN_ROWS = 4096
_SET_COL = Column.__setitem__
_SET_TIME = Time.__setitem__


def _time_buffers(c):
    return c._time.jd1, c._time.jd2


def _plain(c, first, n):
    if type(c) is not type(first):
        return False
    info = vars(c).get("info")
    if type(c) is Column:
        return (
            (info is None or type(info) is ColumnInfo)
            and not c.indices
            and c.shape == (n, *first.shape[1:])
            and c.flags.c_contiguous
            and c.dtype.metadata is None
            # Same type character allows native and FITS byte orders, but
            # preserves NumPy's observable long vs long long distinction.
            and c.dtype.char == first.dtype.char
            and c.dtype.char in "?bBhHiIlLqQefdFD"
            and c.format is None
        )
    if type(c) is not Time or (info is not None and type(info) is not TimeInfo):
        return False
    # No implicit scale or site conversion. Validate private storage without
    # touching cache or calling __getattr__ on a prospective fallback.
    if (
        c.location is not None
        or c.scale != first.scale
        or c.scale in vars(c)
        or type(c._time).__module__ != "astropy.time.formats"
    ):
        return False
    cache = vars(c).get("cache", {}).get("scale", {})
    return cache.get(c.scale, c) is c and all(
        type(part) is np.ndarray
        and part.dtype == np.float64
        and part.dtype.metadata is None
        and part.shape == (n,)
        and part.flags.c_contiguous
        for part in _time_buffers(c)
    )


def _plan(tables, join_type, conflicts):
    from . import QTable as LocalQTable
    from . import Table as LocalTable

    if (
        type(tables) is not list
        or not 2 <= len(tables) <= _MAX_PARTS
        or type(join_type) is not str
        or join_type not in ("inner", "outer", "exact")
        or type(conflicts) is not str
        or conflicts not in ("warn", "silent", "error")
        or type(tables[0]) not in (Table, QTable, LocalTable, LocalQTable)
        or type(tables[0].columns) is not TableColumns
    ):
        return None

    names = tables[0].colnames
    if not 1 <= len(names) <= _MAX_COLUMNS or not all(type(k) is str for k in names):
        return None
    first = tables[0].columns
    required = set(names)
    lengths = []
    total = 0
    for table in tables:
        if type(table) is not type(tables[0]) or type(table.columns) is not TableColumns:
            return None
        columns = table.columns
        if (
            table.masked
            or len(columns) != len(names)
            or not all(type(k) is str and k in required for k in columns)
            or type(columns[names[0]]) not in (Column, Time)
        ):
            return None
        n = len(columns[names[0]])
        lengths.append(n)
        for name in names:
            col = columns[name]
            if not _plain(col, first[name], n):
                return None
            total += col.nbytes if type(col) is Column else 16 * n
            if total > _MAX_BYTES:
                return None
    if sum(lengths) < _MIN_ROWS or not total:
        return None
    return names, lengths


def _pack(arrays):
    dtype = arrays[0].dtype
    swap = 1 if dtype.isnative else dtype.itemsize // (2 if dtype.kind == "c" else 1)
    buffers = [np.asarray(x).reshape(-1).view(np.uint8) for x in arrays]
    return _PACK(buffers, swap).view(dtype.newbyteorder("="))


def _time(cols, conflicts, name):
    # Preserve the original info merge, location checks, input formats and
    # precision. Empty dummy dates avoid normalizing a full throwaway array.
    out = Time.info.new_like(cols, 0, conflicts, name)
    del out.cache
    # __setitem__ would look up every input at the output scale. Same-scale
    # getattr is observable: it inserts a self-reference in cache["scale"].
    parts = [_time_buffers(getattr(c, out.scale)) for c in cols]
    # Replace both parts of this private, unpublished empty result together.
    # Assigning one public property would broadcast against its old partner.
    out._time._jd1, out._time._jd2 = (_pack(a) for a in zip(*parts))
    return out


def _numeric(cols, conflicts, name, rows):
    first = cols[0]
    # A merge of empty column dictionaries and identical ordinary units
    # leaves the first column's attributes unchanged. Materialize .info.meta
    # on *all* inputs, as DataInfo.merge_cols_attributes does.
    if all(
        c.unit is first.unit
        and c.description is None
        and type(c.info.meta) is dict
        and not c.info.meta
        for c in cols
    ) and all(
        not cls.enabled or cls in (metadata.MergePlus, metadata.MergeNpConcatenate)
        for _, _, cls in metadata.MERGE_STRATEGIES
    ):
        inputs = cols[:1]
    else:
        inputs = cols
    attrs = Column.info.merge_cols_attributes(
        inputs, conflicts, name, ("meta", "unit", "format", "description")
    )
    data = _ARRAY(
        [np.asarray(c).reshape(-1).view(np.uint8) for c in cols],
        [not c.dtype.isnative for c in cols],
        attrs["dtype"].char,
        (rows, *attrs["shape"]),
    )
    return data, attrs


def _assemble(tables, plan, conflicts):
    names, lengths = plan
    # Table.__len__ records the current first column on every source.
    rows = sum(map(len, tables))
    if rows != sum(lengths):
        raise RuntimeError("table changed during stacking")
    out = type(tables[0])()
    for name in names:
        cols = [t[name] for t in tables]
        try:
            if type(cols[0]) is Time:
                col = _time(cols, conflicts, name)
            else:
                data, attrs = _numeric(cols, conflicts, name, rows)
                # A Column passed to add_column(copy=False) would leave
                # another view in .base. Hand off the owning ndarray itself.
                # Keep Astropy's copy/conversion rules for richer metadata.
                if (
                    type(attrs.get("meta")) is dict
                    and not attrs["meta"]
                    and attrs.get("description") is None
                    and (attrs.get("unit") is None or not isinstance(out, QTable))
                ):
                    out.add_column(data, name=name, copy=False)
                    if "unit" in attrs:
                        out[name].unit = attrs["unit"]
                    continue
                col = Column(data=data, copy=False, **attrs)
        except metadata.MergeConflictError as exc:
            # Preserve even Astropy's AttributeError when a metadata conflict
            # lacks the _incompat_types field used in the public error.
            raise operations.TableMergeError(
                f"The '{name}' columns have incompatible types: {exc._incompat_types}"
            ) from exc
        out[name] = col
    return out


@contextmanager
def scope():
    """Keep public validation and metadata merge in Astropy, including aliases."""
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or _PACK is None
        or _ARRAY is None
        or sys.implementation.name != "cpython"
        or sys.version_info[:2] != (3, 12)
        or sys.byteorder != "little"
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or operations._vstack is not _ORIGINAL
        or _ORIGINAL.__module__ != operations.__name__
    ):
        yield
        return
    owner = object()

    @wraps(_ORIGINAL)
    def stacked(*args, **kwargs):
        if (
            len(args) == 3
            and not kwargs
            and _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and operations._vstack is stacked
            and sys._getframe(1).f_code is _PUBLIC.__code__
            and getattr(_native, "stack_bytes", None) is _PACK
            and getattr(_native, "stack_array", None) is _ARRAY
            and Column.__setitem__ is _SET_COL
            and Time.__setitem__ is _SET_TIME
        ):
            plan = _plan(*args)
            if plan is not None:
                result = _assemble(args[0], plan, args[2])
                record_dispatch("table.vstack", "rust", "homogeneous")
                return result
        record_dispatch("table.vstack", "astropy", "delegated")
        return _ORIGINAL(*args, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        operations._vstack = stacked
        yield
    finally:
        _ACTIVE.reset(token)
        if operations._vstack is stacked:
            operations._vstack = _ORIGINAL


@wraps(_PUBLIC)
def vstack(*args, **kwargs):
    with scope():
        return _PUBLIC(*args, **kwargs)
