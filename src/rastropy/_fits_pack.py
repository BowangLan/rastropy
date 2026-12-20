"""Private fixed-width binary records for Astropy's Table.write FITS writer."""

import io
import re
import sys
import threading
import weakref
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from types import BuiltinFunctionType

import astropy
import numpy as np
from astropy.io.fits import BinTableHDU, FITS_rec, connect, convenience
from astropy.table import Column, Table, TableColumns
from astropy.table.column import ColumnInfo

from . import _fits_valid, _native
from ._config import acceleration_enabled, record_dispatch

_ACTIVE = ContextVar("rastropy_fits_pack", default=None)
_ORIGINAL = convenience.table_to_hdu
_WRITER = connect.write_table_fits
_KERNEL = getattr(_native, "fits_pack", None)
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,47}")
_TYPES = {"i2", "i4", "i8", "u1", "f4", "f8"}
_MIN = 4096
_MAX_BYTES = 512 << 20
_PATH = type(Path())
_BINDINGS = tuple(
    (cls, name, getattr(cls, name))
    for cls, names in (
        (Table, "__len__ as_array has_masked_columns has_masked_values has_mixin_columns masked"),
        (TableColumns, "items values"),
        (Column, "view __array_finalize__ __array_wrap__ __len__"),
        (np, "ascontiguousarray dtype"),
        (BinTableHDU, "__init__ writeto data update_header"),
        (FITS_rec, "__array_finalize__ __del__ _coldefs _scale_back _scale_back_strings field"),
    )
    for name in names.split()
)
_FROM_COLUMNS = BinTableHDU.from_columns.__func__
_FROM_RECORDS = FITS_rec.from_columns.__func__


def _ready():
    return (
        acceleration_enabled()
        and sys.byteorder == "little"
        and astropy.__version__ == "7.2.4"
        and np.__version__ in ("2.4.6", "2.5.5")
        and type(_KERNEL) is BuiltinFunctionType
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "fits_pack"
        and getattr(_native, "fits_pack", None) is _KERNEL
        and connect.write_table_fits is _WRITER
        and convenience.table_to_hdu is _ORIGINAL
        and convenience.BinTableHDU is BinTableHDU
        and getattr(BinTableHDU.from_columns, "__func__", None) is _FROM_COLUMNS
        and getattr(FITS_rec.from_columns, "__func__", None) is _FROM_RECORDS
        and all(getattr(cls, key, None) is value for cls, key, value in _BINDINGS)
    )


def _unchanged_strings(col_idx, input_field, output_field):
    # Installed on the private output record only. Both arguments refer to
    # the same raw field and no character can be a space or a NUL.
    return None


def _pack(table, *, release=True):
    if type(table) is not Table:
        from .table import Table as LocalTable

        if type(table) is not LocalTable or any(
            getattr(LocalTable, name, None) is not original
            for cls, name, original in _BINDINGS
            if cls is Table
        ):
            return None
    if (
        type(table.columns) is not TableColumns
        or not 1 <= len(table.columns) <= 256
        or vars(table).get("_masked") is not False
        or "as_array" in vars(table)
        or type(vars(table).get("_meta", {})) is not dict
        or vars(table).get("_meta")
    ):
        return None

    layout, fields = [], []
    n = None
    for name, col in table.columns.items():
        if type(col) is not Column or type(name) is not str or not _NAME.fullmatch(name):
            return None
        attrs = vars(col)
        if (
            type(attrs.get("_name")) is not str
            or attrs["_name"] != name
            or type(attrs.get("info")) is not ColumnInfo
            or attrs.get("_unit") is not None
            or attrs.get("_format") is not None
            or attrs.get("description") is not None
            or type(attrs.get("_meta", {})) is not dict
            or attrs.get("_meta")
            or "view" in attrs
            or col.ndim != 1
            or col.dtype.metadata is not None
        ):
            return None
        if n is None:
            n = len(col)
        if len(col) != n or not _MIN <= n <= 1 << 26:
            return None
        dtype = col.dtype
        if dtype.str[1:] not in _TYPES and not (dtype.kind == "S" and 1 <= col.itemsize <= 4096):
            return None
        layout.append((name, dtype.newbyteorder(">")))
        fields.append((col.itemsize, dtype.str[0] == "<", col))
    dtype = np.dtype(layout)
    if n * dtype.itemsize > _MAX_BYTES or len(table) != n:
        return None

    # Byte views also work for unaligned, strided and non-native FITS columns.
    buffers = [
        (width, swap, np.ascontiguousarray(col.view(np.ndarray)).view(np.uint8))
        for width, swap, col in fields
    ]
    raw = _KERNEL(buffers, n)
    records = raw.view(dtype).view(np.recarray).view(FITS_rec)
    records._character_as_bytes = True
    hdu = BinTableHDU(data=records, character_as_bytes=True)
    view = hdu.data
    if (
        release
        and type(view) is FITS_rec
        and view.base is records
        and view.columns is records.columns
        and view._col_weakrefs is records._col_weakrefs
        and all(
            type(c._parent_fits_rec) is weakref.ReferenceType and c._parent_fits_rec() is records
            for c in records.columns
        )
    ):
        # The HDU owns a second view. Its destructor would copy every
        # field while the base record still owns all the column objects.
        # Keep survivor protection on the actual parent. Never clear its
        # shared WeakSet or alter any externally supplied FITS_rec.
        view._col_weakrefs = weakref.WeakSet()
        record_dispatch("fits.table_release", "python", "parent")
    # Astropy would flatten and recopy each S field onto itself, then
    # replace trailing spaces with NULs. Only elide that step when every
    # byte is printable ASCII without spaces. No private HDU is returned
    # through the public table_to_hdu API.
    text = [buf for (_, dt), (_, _, buf) in zip(layout, buffers, strict=True) if dt.kind == "S"]
    if text and not hdu.data._converted and all(buf.min() > 32 and buf.max() < 127 for buf in text):
        hdu.data._scale_back_strings = _unchanged_strings
    # The reference consumes coordinate metadata and materializes lazy meta.
    table.meta.pop("__coordinate_columns__", {})
    record_dispatch("fits.table_write", "rust", "fixed")
    return hdu


@contextmanager
def _writer_scope(*, release=True):
    """Use private packed records only when the file writer consumes the HDU."""
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or connect.table_to_hdu is not _ORIGINAL
        or not _ready()
    ):
        yield
        return
    owner = object()

    @wraps(_ORIGINAL)
    def dispatch(*args, **kwargs):
        if (
            _ACTIVE.get() is owner
            and connect.table_to_hdu is dispatch
            and threading.current_thread() is threading.main_thread()
            and len(args) == 1
            and kwargs.get("character_as_bytes") is True
            and kwargs.get("name") is None
            and _ready()
            and sys._getframe(1).f_code is _WRITER.__code__
        ):
            writer = sys._getframe(1).f_locals
            if writer["append"] is False and type(writer["output"]) in (str, _PATH, io.BytesIO):
                hdu = _pack(args[0], release=release)
                if hdu is not None:
                    return hdu
        return _ORIGINAL(*args, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        connect.table_to_hdu = dispatch
        yield
    finally:
        if connect.table_to_hdu is dispatch:
            connect.table_to_hdu = _ORIGINAL
        _ACTIVE.reset(token)


@contextmanager
def scope(*, masks=False):
    """Check for empty masks on read and pack private records on write."""
    with _fits_valid.scope(masks=masks), _writer_scope():
        yield
