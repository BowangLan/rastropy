"""Turn interleaved records into independent columns for Table and QTable."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from hashlib import sha256
from pathlib import Path
from types import BuiltinFunctionType, FunctionType

import astropy
import numpy as np
from astropy.io.fits import FITS_rec, fitsrec
from astropy.table import Column, QTable, Table, column
from astropy.table import table as reference
from astropy.table.mixins.registry import get_mixin_handler

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_ORIGINAL = Table._init_from_ndarray
_FIELDS = getattr(_native, "record_fields", None)
_ACTIVE = ContextVar("rastropy_table_records", default=None)
_CHAR = getattr(fitsrec, "chararray", None)
_OPERATION = "table.records"
_MAX_BYTES = 3 << 30
_METHODS = tuple(
    (cls, k, getattr(cls, k))
    for cls, names in (
        (Table, ("_init_from_list", "_init_from_cols", "ColumnClass", "Column")),
        (QTable, ("_init_from_list", "_init_from_cols", "ColumnClass", "Column")),
        (Table, ("_convert_data_to_col", "_convert_col_for_table", "_is_mixin_for_table")),
        (QTable, ("_convert_data_to_col", "_convert_col_for_table", "_is_mixin_for_table")),
        (Column, ("__new__", "__array_finalize__")),
        (FITS_rec, ("__getitem__", "field")),
        (np, ("empty", "array", "asarray")),
        (reference, ("get_mixin_handler",)),
    )
    for k in names
)


def _pinned():
    try:
        return all(
            sha256(Path(m.__file__).read_bytes()).hexdigest() == digest
            for m, digest in (
                (reference, "d2d7b0b644c84ad095802ba394cba0988527e53d30ce191e75c12fcebf6bb611"),
                (column, "f6a4eb48842c1373ba0254a37edd5de299b7be3325f6d6b65ba838b38702b14b"),
                (fitsrec, "5cdfc3fc9711ac8450a42179ba9038ee80d4b906ccb76dc2e1947191cdfaf5ee"),
            )
        )
    except (OSError, TypeError):
        return False


_SUPPORTED = (
    sys.implementation.name == "cpython"
    and sys.version_info[:2] == (3, 12)
    and sys.byteorder == "little"
    and sys.maxsize > 2**32
    and astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and type(_FIELDS) is BuiltinFunctionType
    and _FIELDS.__self__ is _native
    and _FIELDS.__name__ == "record_fields"
    and type(_ORIGINAL) is FunctionType
    and _ORIGINAL.__module__ == reference.__name__
    and _ORIGINAL.__qualname__ == "Table._init_from_ndarray"
    and not hasattr(_ORIGINAL, "__wrapped__")
    and reference.get_mixin_handler is get_mixin_handler
    and _pinned()
)


def original_or_scoped():
    current = Table._init_from_ndarray
    return current is _ORIGINAL or current is _ACTIVE.get() and current is not None


def _live():
    return (
        threading.current_thread() is threading.main_thread()
        and acceleration_enabled()
        and getattr(_native, "record_fields", None) is _FIELDS
        and all(getattr(cls, key, None) is value for cls, key, value in _METHODS)
        and get_mixin_handler("numpy.ndarray") is None
        and get_mixin_handler("numpy.char.chararray") is None
    )


def _allocate(cols, count):
    """Check the actual fields *after* FITS scaling and string conversion."""
    inputs = []
    total = 0
    strided = 0
    for col in cols:
        if type(col) is not np.ndarray:
            if type(col) is not _CHAR or vars(col) or col.dtype.kind not in "SU":
                return None
            col = np.asarray(col)
        if (
            col.ndim not in (1, 2)
            or col.shape[0] != count
            or col.dtype.kind not in "biufcSU"
            or col.dtype.metadata is not None
            or col.ndim == 2
            and col.strides[1] != col.itemsize
        ):
            return None
        width = col.itemsize * (col.shape[1] if col.ndim == 2 else 1)
        step = col.strides[0]
        if not 1 <= width <= 512 or not width <= step <= 65536:
            return None
        strided += step > width
        total += col.nbytes
        if total > _MAX_BYTES:
            return None
        inputs.append(col)
    if strided < 4:
        return None
    dest = [np.empty(a.shape, dtype=a.dtype) for a in inputs]
    rows = [a[:, None] if a.ndim == 1 else a for a in inputs]
    _FIELDS([a.view(np.uint8) for a in rows], [a.reshape(-1).view(np.uint8) for a in dest])
    return dest


def initialize(self, data, names, dtype, n_cols, copy, *, local=False):
    if (
        not _SUPPORTED
        or copy is not True
        or not 8 <= n_cols <= 4096
        or not (type(data) is np.ndarray or type(data) is np.recarray or type(data) is FITS_rec)
        or data.ndim != 1
        or not data.dtype.names
        or data.dtype.hasobject
        or data.dtype.metadata is not None
        or not data.flags.c_contiguous
        or not 16384 <= data.shape[0] <= 1 << 24
        or not 1 <= data.itemsize <= 65536
        or not 1 << 20 <= data.nbytes <= _MAX_BYTES
        or type(dtype) is not list
        or any(dt is not None for dt in dtype)
        or vars(self).get("_masked") is not False
        or not _live()
    ):
        return _ORIGINAL(self, data, names, dtype, n_cols, copy)

    # Preserve Table._init_from_ndarray's name resolution and access order.
    # A FITS_rec can populate a cache or warn here. Never retry field reads.
    fields = data.dtype.names
    resolved = [name or field for name, field in zip(names, fields, strict=True)]
    if local and type(data) is FITS_rec:
        # Match the local Table.read opt-in. Original Astropy callers can
        # choose the text and column-copy scopes independently.
        from rastropy._fits_text import scope as text_scope

        with text_scope():
            cols = [data[field] for field in fields]
    else:
        cols = [data[field] for field in fields]
    try:
        prepared = _allocate(cols, data.shape[0])
    except (BufferError, MemoryError, OverflowError, RuntimeError, TypeError, ValueError):
        prepared = None
    if prepared is None:
        record_dispatch(_OPERATION, "astropy", "field layout")
        return self._init_from_list(cols, resolved, dtype, n_cols, copy)

    # Only this inner copy flag changes. The outer Table initializer still
    # deep-copies metadata, validates units and handles column descriptions.
    result = self._init_from_list(prepared, resolved, dtype, n_cols, False)
    record_dispatch(_OPERATION, "rust", "column copies")
    return result


@contextmanager
def scope():
    """Temporarily enable the record path on existing Astropy imports."""
    if (
        not _SUPPORTED
        or _ACTIVE.get() is not None
        or Table._init_from_ndarray is not _ORIGINAL
        or "_init_from_ndarray" in vars(QTable)
        or not _live()
    ):
        yield
        return

    @wraps(_ORIGINAL)
    def init(self, data, names, dtype, n_cols, copy):
        if (
            (type(self) is Table or type(self) is QTable)
            and _ACTIVE.get() is init
            and Table._init_from_ndarray is init
        ):
            return initialize(self, data, names, dtype, n_cols, copy)
        return _ORIGINAL(self, data, names, dtype, n_cols, copy)

    token = _ACTIVE.set(init)
    try:
        Table._init_from_ndarray = init
        yield
    finally:
        if Table._init_from_ndarray is init:
            Table._init_from_ndarray = _ORIGINAL
        _ACTIVE.reset(token)
