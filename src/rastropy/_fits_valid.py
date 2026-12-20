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


def _layout(data, *, numeric=False):
    if (
        type(data) is not FITS_rec
        or data.ndim != 1
        or len(data) < 4096
        or data.nbytes > (3 << 30 if numeric else 512 << 20)
        or not data.flags.c_contiguous
        or data.dtype.hasobject
        or data._character_as_bytes is not True
        or data._converted
        or data._heapsize
        or type(data.columns) is not ColDefs
        or not 1 <= len(data.columns) <= 256
        or data.dtype.names != tuple(c.name for c in data.columns)
    ):
        return None
    layout = []
    sum_width = 0
    for col in data.columns:
        if (
            type(col) is not Column
            or type(col.format) is not column._ColumnFormat
            or (
                col.null is not None and not (numeric and col.format.format in ("B", "I", "J", "K"))
            )
            or col.bscale is not None
            or col.bzero is not None
            or (
                col.dim is not None
                and not (
                    numeric
                    and col.format.format in _NUMERIC
                    and col.dim == f"({col.format.repeat})"
                )
            )
        ):
            return None
        field, offset = data.dtype.fields[col.name][:2]
        width = field.itemsize
        if offset != sum_width or not 1 <= width <= 4096:
            return None
        repeat = col.format.repeat
        code = col.format.format
        if code == "A":
            if field.kind != "S" or width != repeat:
                return None
            tag = 1
        elif numeric and code == "L":
            # Leave conversion of logical bytes to FITS_rec.field.
            if field.base.str != "|i1" or width != repeat:
                return None
            tag = 0
        elif numeric and code == "X":
            if field.base.str != "|u1" or width != (repeat + 7) // 8:
                return None
            tag = 0
        elif code in _NUMERIC:
            expected, tag = _NUMERIC[code]
            if field.base.str != expected or field.shape != (() if repeat == 1 else (repeat,)):
                return None
        else:
            return None
        layout.append((width, tag))
        sum_width += width
    return layout if sum_width == data.itemsize else None


def _complete(data):
    layout = _layout(data)
    if not layout or not any(tag for _, tag in layout):
        return False
    raw = data.view(np.ndarray).view(np.uint8)
    return _KERNEL(raw, data.itemsize, layout)


def _candidate(hdus, opts, caller, *, numeric=False):
    # Only the recursive call on the reader's private HDUList. Preserve
    # Astropy's traversal. The mask reader also accepts an exact table name.
    hdu = opts.get("hdu")
    named = (
        numeric
        and type(hdu) is str
        and hdu.isascii()
        and hdu == hdu.strip().upper()
        and hdu not in ("", "PRIMARY")
    )
    if (
        caller.f_code is not _CODE
        or type(caller.f_locals.get("input")) not in _FILES
        or caller.f_locals.get("character_as_bytes") is not True
        or caller.f_locals.get("memmap") is not False
        or (hdu is not None and not named and (type(hdu) is not int or not 1 <= hdu <= 127))
        or opts.get("mask_invalid") is not True
        or opts.get("strip_spaces") is not False
        or opts.get("astropy_native") is not False
        or opts.get("use_fsspec") is not None
        or opts.get("fsspec_kwargs") is not None
    ):
        return None
    items = [h for h in hdus]
    if (
        not 2 <= len(items) <= 128
        or type(items[0]) is not PrimaryHDU
        or any(type(h) is not BinTableHDU for h in items[1:])
        or (len(items) != 2 and (not numeric or hdu is None))
    ):
        return None
    if named:
        try:
            index = hdus.index_of(hdu)
        except KeyError:
            return None
    else:
        index = hdu if hdu is not None else 1
    if 1 <= index < len(items):
        return items[index].data
    return None


@contextmanager
def scope(*, masks=False):
    if type(masks) is not bool:
        raise TypeError("masks must be a bool")
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or connect.read_table_fits is not _READER
        or not _ready()
    ):
        yield
        return
    if masks:
        from . import _fits_masks

        if not _fits_masks.supported():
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
        ):
            data = _candidate(args[0], kwargs, sys._getframe(1), numeric=masks)
            if data is not None:
                if masks:
                    reader = _fits_masks.reader(data)
                    if reader is not None:
                        record_dispatch("fits.table_read", "rust", "numeric masks")
                        return reader(*args, **kwargs)
                elif _complete(data):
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
