"""Encode only the private ECSV body inside Astropy's public ASCII writer."""

import operator
import os
import sys
import threading
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.io.ascii import core, ecsv, ui
from astropy.io.registry import UnifiedReadWriteMethod
from astropy.table import Column, MaskedColumn
from astropy.table.connect import TableWrite

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_ACTIVE = ContextVar("rastropy_ecsv", default=None)
_DATA = ecsv.EcsvData
_ORIGINAL = core.BaseData.write
_ROWS = getattr(_native, "ecsv_rows", None)
_READER_CODE = core.BaseReader.write.__code__
_UI_CODE = ui.write.__code__
_MIN = 4096
_MAX = 1 << 26
_BINDINGS = tuple(
    (owner, k, getattr(owner, k))
    for owner, names in (
        (core.BaseData, ("write",)),
        (ecsv.Ecsv, ("write", "data_class", "update_table_data")),
        (_DATA, ("str_vals", "splitter_class")),
        (core.DefaultSplitter, ("join",)),
        (core.CsvWriter, ("writerow", "_writerow")),
        (ui, ("get_writer", "write")),
        (Column, ("__getitem__", "data", "dtype", "shape")),
        (MaskedColumn, ("__getitem__", "data", "mask", "dtype", "shape")),
        (np, ("asarray", "ascontiguousarray", "get_printoptions")),
    )
    for k in names
)


def _raw(a):
    arr = np.ascontiguousarray(a)
    if not arr.dtype.isnative:
        arr = arr.byteswap()
    return arr.view(np.uint8)


def _body(data):
    if (
        _ROWS is None
        or getattr(_native, "ecsv_rows", None) is not _ROWS
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or os.linesep != "\n"
        or sys.byteorder != "little"
        or type(data.cols) is not list
        or not 1 <= len(data.cols) <= 256
        or type(data.splitter) is not core.DefaultSplitter
        or type(data.start_line) is not int
        or data.start_line != 1
        or any(getattr(owner, k, None) is not value for owner, k, value in _BINDINGS)
    ):
        return None
    splitter = data.splitter
    sep = splitter.delimiter
    if (
        type(sep) is not str
        or sep not in (" ", ",")
        or splitter.doublequote is not True
        or splitter.escapechar is not None
        or type(splitter.quotechar) is not str
        or splitter.quotechar != '"'
        or type(splitter.quoting) is not int
        or splitter.quoting != 0
        or splitter.csv_writer is not None
        or type(splitter.process_val) is not operator.methodcaller
        or splitter.process_val.__reduce__() != (operator.methodcaller, ("strip", " \t"))
        or core.CsvWriter.replace_sentinel != "2b=48Av%0-V3p>bX"
        or np.get_printoptions()["legacy"] is not False
        or "str_vals" in vars(data)
        or "join" in vars(splitter)
    ):
        return None

    # Check all column types before inspecting anything on a custom column.
    if any(type(c) is not Column and type(c) is not MaskedColumn for c in data.cols):
        return None
    n = len(data.cols[0])
    if not _MIN <= n <= _MAX:
        return None
    # Check the worst-case body size before copying non-contiguous arrays.
    # Reserve room for a separator or newline, signs, and CSV quoting.
    bound = 0
    for col in data.cols:
        if col.ndim != 1 or len(col) != n or col.dtype.metadata is not None:
            return None
        kind, size = col.dtype.kind, col.itemsize
        if not (
            (kind in ("u", "i") and size in (1, 2, 4, 8))
            or (kind == "f" and size in (4, 8))
            or (kind == "b" and size == 1)
            or (kind == "S" and 0 < size <= 4096)
            or (kind == "U" and 0 < size <= 16384)
        ):
            return None
        if kind in ("u", "i"):
            bound += 21
        elif kind == "f":
            bound += 26
        elif kind == "b":
            bound += 6
        else:
            bound += size * (2 if kind == "S" else 1) + 3
    if bound * n > 512 << 20:
        return None
    inputs = []
    for col in data.cols:
        mask = None
        if type(col) is MaskedColumn:
            m = col.mask
            if type(m) is not np.ndarray or m.dtype != np.bool_ or m.shape != (n,):
                return None
            mask = _raw(m)
        inputs.append((col.dtype.kind, col.itemsize, _raw(col), mask))
    return _ROWS(inputs, n, sep)


@contextmanager
def scope():
    """Enable the original Table.write and ascii.write API on the owning main thread."""
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or "write" in vars(_DATA)
        or _DATA.write is not _ORIGINAL
        or _ORIGINAL.__module__ != core.__name__
    ):
        yield
        return
    owner = object()

    @wraps(_ORIGINAL)
    def dispatch(self, lines):
        if (
            type(self) is _DATA
            and _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and vars(_DATA).get("write") is dispatch
            and acceleration_enabled()
            and type(lines) is list
            and lines
            and sys._getframe(1).f_code is _READER_CODE
            and getattr(sys._getframe(1).f_back, "f_code", None) is _UI_CODE
        ):
            # Only ui.write consumes the private lines via os.linesep.join.
            # A retained low-level writer exposes individual rows, str_vals
            # and its splitter. Preserve that distinct API by delegating it.
            payload = _body(self)
            if payload is not None:
                lines.append(payload)
                record_dispatch("table.write.ecsv", "rust", "scalar rows")
                return None
            record_dispatch("table.write.ecsv", "astropy", "reference")
        return _ORIGINAL(self, lines)

    token = _ACTIVE.set(owner)
    try:
        _DATA.write = dispatch
        yield
    finally:
        _ACTIVE.reset(token)
        if vars(_DATA).get("write") is dispatch:
            del _DATA.write


@contextmanager
def read_write_scope():
    """Enable both ECSV directions for existing Astropy objects."""
    from ._ecsv_read import scope as read_scope

    with scope(), read_scope():
        yield


class _Write(TableWrite):
    __doc__ = TableWrite.__doc__

    def __call__(self, *args, serialize_method=None, **kwargs):
        fmt = kwargs.get("format")
        if fmt is None or (type(fmt) is str and fmt == "fits"):
            from .._fits_pack import _writer_scope

            with _writer_scope(), scope() if fmt is None else nullcontext():
                return super().__call__(*args, serialize_method=serialize_method, **kwargs)
        if type(fmt) is str and fmt in ("ascii.ecsv", "ecsv"):
            with scope():
                return super().__call__(*args, serialize_method=serialize_method, **kwargs)
        return super().__call__(*args, serialize_method=serialize_method, **kwargs)


write = UnifiedReadWriteMethod(_Write)
