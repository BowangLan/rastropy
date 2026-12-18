"""Elide empty FITS masks after checking the original packed records in Rust."""

import io
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from types import BuiltinFunctionType

import astropy
import numpy as np
from astropy.io.fits import (
    BinTableHDU,
    ColDefs,
    Column,
    FITS_rec,
    HDUList,
    PrimaryHDU,
    column,
    connect,
)

from . import _native
from ._config import acceleration_enabled, record_dispatch

_ACTIVE = ContextVar("rastropy_fits_valid", default=None)
_READER = connect.read_table_fits
_CODE = _READER.__code__
_KERNEL = getattr(_native, "fits_all_valid", None)
_FILES = (str, type(Path()), io.FileIO, io.BufferedReader, io.BytesIO)
_NUMERIC = {
    "B": ("|u1", 0),
    "I": (">i2", 0),
    "J": (">i4", 0),
    "K": (">i8", 0),
    "E": (">f4", 4),
    "D": (">f8", 8),
    "C": (">c8", 4),
    "M": (">c16", 8),
}
_BINDINGS = tuple(
    (cls, name, getattr(cls, name))
    for cls, names in (
        (connect, "fits_open HDUList BinTableHDU Column MaskedColumn Table np"),
        (HDUList, "__iter__ __getitem__ index_of"),
        (BinTableHDU, "data _get_tbdata"),
        (FITS_rec, "__getitem__ field _convert_other view"),
        (np, "isnan any character inexact"),
    )
    for name in names.split()
)


def _ready():
    return (
        acceleration_enabled()
        and astropy.__version__ == "7.2.4"
        and np.__version__ in ("2.4.6", "2.5.5")
        and _READER.__code__ is _CODE
        and type(_KERNEL) is BuiltinFunctionType
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "fits_all_valid"
        and getattr(_native, "fits_all_valid", None) is _KERNEL
        and all(getattr(cls, name, None) is value for cls, name, value in _BINDINGS)
    )


def _complete(data):
    if (
        type(data) is not FITS_rec
        or data.ndim != 1
        or len(data) < 4096
        or data.nbytes > 512 << 20
        or not data.flags.c_contiguous
        or data.dtype.hasobject
        or data._character_as_bytes is not True
        or data._converted
        or data._heapsize
        or type(data.columns) is not ColDefs
        or not 1 <= len(data.columns) <= 256
        or data.dtype.names != tuple(c.name for c in data.columns)
    ):
        return False
    layout = []
    sum_width = 0
    for col in data.columns:
        if (
            type(col) is not Column
            or type(col.format) is not column._ColumnFormat
            or col.null is not None
            or col.bscale is not None
            or col.bzero is not None
            or col.dim is not None
        ):
            return False
        field, offset = data.dtype.fields[col.name][:2]
        width = field.itemsize
        if offset != sum_width or not 1 <= width <= 4096:
            return False
        repeat = col.format.repeat
        code = col.format.format
        if code == "A":
            if field.kind != "S" or width != repeat:
                return False
            tag = 1
        elif code in _NUMERIC:
            expected, tag = _NUMERIC[code]
            if field.base.str != expected or field.shape != (() if repeat == 1 else (repeat,)):
                return False
        else:
            return False
        layout.append((width, tag))
        sum_width += width
    if sum_width != data.itemsize or not any(tag for _, tag in layout):
        return False
    raw = data.view(np.ndarray).view(np.uint8)
    return _KERNEL(raw, data.itemsize, layout)


def _candidate(hdus, opts, caller):
    # Only the recursive call on the reader's private HDUList. Preserve
    # Astropy's traversal and decline ambiguous or explicitly named HDUs.
    hdu = opts.get("hdu")
    if (
        caller.f_code is not _CODE
        or type(caller.f_locals.get("input")) not in _FILES
        or caller.f_locals.get("character_as_bytes") is not True
        or caller.f_locals.get("memmap") is not False
        or (hdu is not None and (type(hdu) is not int or hdu != 1))
        or opts.get("mask_invalid") is not True
        or opts.get("strip_spaces") is not False
        or opts.get("astropy_native") is not False
        or opts.get("use_fsspec") is not None
        or opts.get("fsspec_kwargs") is not None
    ):
        return False
    items = [h for h in hdus]
    return (
        len(items) == 2
        and type(items[0]) is PrimaryHDU
        and type(items[1]) is BinTableHDU
        and _complete(items[1].data)
    )


@contextmanager
def scope():
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or connect.read_table_fits is not _READER
        or not _ready()
    ):
        yield
        return
    owner = object()

    @wraps(_READER)
    def dispatch(*args, **kwargs):
        if (
            _ACTIVE.get() is owner
            and connect.read_table_fits is dispatch
            and threading.current_thread() is threading.main_thread()
            and len(args) == 1
            and type(args[0]) is HDUList
            and _ready()
            and _candidate(args[0], kwargs, sys._getframe(1))
        ):
            kwargs["mask_invalid"] = False
            record_dispatch("fits.table_read", "rust", "complete")
        return _READER(*args, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        connect.read_table_fits = dispatch
        yield
    finally:
        if connect.read_table_fits is dispatch:
            connect.read_table_fits = _READER
        _ACTIVE.reset(token)
