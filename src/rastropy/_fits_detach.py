"""Detach surviving fixed-width FITS columns only at Astropy's normal close point."""

import sys
import threading
import weakref
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from hashlib import sha256
from pathlib import Path
from types import BuiltinFunctionType, FunctionType

import astropy
import numpy as np
from astropy.io.fits import BinTableHDU, ColDefs, Column, FITS_rec, column, fitsrec
from astropy.io.fits.file import _File
from astropy.io.fits.hdu import base, table

from . import _native
from ._config import acceleration_enabled, record_dispatch

_ACTIVE = ContextVar("rastropy_fits_detach", default=None)
_CLOSE = base._BaseHDU._close
_RELEASE = FITS_rec.__del__
_COPY = getattr(_native, "record_fields", None)
_MAX_BYTES = 3 << 30
_MIN_ROWS = 16_384
_MIN_BYTES = 1 << 20
_OPERATION = "fits.HDUList.close"
_METHODS = tuple(
    (owner, key, getattr(owner, key))
    for owner, names in (
        (base._BaseHDU, ("_close",)),
        (BinTableHDU, ("data", "columns", "__getattribute__")),
        (FITS_rec, ("_coldefs", "__getattribute__", "__delattr__")),
        (Column, ("array", "__getattribute__", "__setattr__")),
        (ColDefs, ("__getattribute__",)),
        (np, ("empty", "asarray", "shares_memory")),
    )
    for key in names
)


def _pinned():
    try:
        return all(
            sha256(Path(module.__file__).read_bytes()).hexdigest() == expected
            for module, expected in (
                (base, "397bbb9534a0e33f6b5a32c913fdb5b8f28d20d9fe5c5eca756e25718cda3336"),
                (table, "c2f9bec87edb412e96e07336caf28d74067aac96b08c2c408c5472762dcc4c83"),
                (column, "6358b03428a0857d8bd9a0e502657c46bde97fe88684652e3bbcf69908c58c68"),
                (fitsrec, "5cdfc3fc9711ac8450a42179ba9038ee80d4b906ccb76dc2e1947191cdfaf5ee"),
            )
        )
    except (OSError, TypeError):
        return False


_SUPPORTED = (
    sys.implementation.name == "cpython"
    and sys.version_info[:2] == (3, 12)
    and sys.byteorder == "little"
    and astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and type(_COPY) is BuiltinFunctionType
    and _COPY.__self__ is _native
    and _COPY.__name__ == "record_fields"
    and sys.maxsize > 2**32
    and type(_RELEASE) is FunctionType
    and _RELEASE.__qualname__ == "FITS_rec.__del__"
    and _RELEASE.__module__ == fitsrec.__name__
    and not hasattr(_RELEASE, "__wrapped__")
    and type(_CLOSE) is FunctionType
    and _CLOSE.__qualname__ == "_BaseHDU._close"
    and _CLOSE.__module__ == base.__name__
    and not hasattr(_CLOSE, "__wrapped__")
    and _pinned()
)


def _live():
    return (
        getattr(_native, "record_fields", None) is _COPY
        and all(getattr(cls, key, None) is fn for cls, key, fn in _METHODS)
        and threading.current_thread() is threading.main_thread()
        and acceleration_enabled()
    )


def _target(hdu):
    """A strong reference to data here would prevent finalization."""
    state = vars(hdu)
    source = state.get("_file")
    data = state.get("data")
    cols = state.get("columns")
    if (
        type(source) is not _File
        or source.mode not in ("readonly", "denywrite")
        or source.memmap is not True
        or type(cols) is not ColDefs
        or type(data) is not FITS_rec
        or vars(data).get("_coldefs") is not cols
        or data.ndim != 1
        or not _MIN_ROWS <= data.shape[0] <= 1 << 24
        or not _MIN_BYTES <= data.nbytes <= _MAX_BYTES
        or not data.flags.c_contiguous
        or not 8 <= len(data.dtype.names or ()) <= 4096
        or not 1 <= data.itemsize <= 65536
    ):
        return None
    return weakref.ref(data)


def _gather(data, hdu):
    """Build all copies before the first attribute change. Never access lazy fields."""
    cols = vars(hdu).get("columns")
    if type(cols) is not ColDefs or vars(data).get("_coldefs") is not cols:
        return None
    refs = vars(data).get("_col_weakrefs")
    held = vars(cols).get("columns")
    if type(refs) is not weakref.WeakSet or type(held) is not list:
        return None
    if not len(refs) == len(held) == len(data.dtype.names):
        return None
    # The HDU itself holds every Column in the WeakSet, so deleting
    # data._coldefs cannot change the population or the traversal order.
    members = list(refs)
    if len(members) != len(held) or set(map(id, members)) != set(map(id, held)):
        return None
    src, total = [], 0
    for col in members:
        if type(col) is not Column:
            return None
        state = vars(col)
        arr = state.get("array")
        if (
            state.get("_parent_fits_rec") is not None
            or type(arr) is not np.ndarray
            or arr.ndim not in (1, 2)
            or arr.shape[0] != data.shape[0]
            or arr.strides[0] != data.itemsize
            or (arr.ndim == 2 and arr.strides[1] != arr.itemsize)
            or arr.dtype.kind not in "biufcS"
            or arr.dtype.metadata is not None
            or not np.shares_memory(arr, data)
            or any(
                type(ref) is not weakref.ReferenceType or ref.__callback__ is not None
                for ref in weakref.getweakrefs(arr)
            )
        ):
            return None
        width = arr.itemsize * (arr.shape[1] if arr.ndim == 2 else 1)
        if not 1 <= width <= min(data.itemsize, 512):
            return None
        src.append(arr)
        total += arr.nbytes
    if total != data.nbytes:
        return None
    out = [np.empty(a.shape, a.dtype) for a in src]
    rows = [a[:, None] if a.ndim == 1 else a for a in src]
    _COPY([a.view(np.uint8) for a in rows], [b.reshape(-1).view(np.uint8) for b in out])
    return list(zip(members, out, strict=True))


@contextmanager
def scope():
    """Accelerate copies made by readonly memory-mapped binary table close."""
    if (
        not _SUPPORTED
        or _ACTIVE.get() is not None
        or "_close" in vars(BinTableHDU)
        or FITS_rec.__del__ is not _RELEASE
        or not _live()
    ):
        yield
        return
    owner = object()

    @wraps(_CLOSE)
    def close(*args, **kwargs):
        if (
            not args
            or type(args[0]) is not BinTableHDU
            or _ACTIVE.get() is not owner
            or FITS_rec.__del__ is not _RELEASE
            or BinTableHDU._close is not close_ref()
            or not _live()
        ):
            return _CLOSE(*args, **kwargs)
        hdu = args[0]
        target = _target(hdu)
        if target is None:
            return _CLOSE(*args, **kwargs)

        @wraps(_RELEASE)
        def release(data):
            # Never force cleanup. The original data deleter determines
            # whether the array survives and when the mapping can close.
            if target() is not data or type(data) is not FITS_rec:
                return _RELEASE(data)
            copies = None
            try:
                if (
                    _ACTIVE.get() is owner
                    and FITS_rec.__del__ is release_ref()
                    and BinTableHDU._close is close_ref()
                    and _live()
                ):
                    copies = _gather(data, hdu)
            except Exception:
                # An exception escaping __del__ would be unraisable. No
                # attribute has changed, so let Astropy do its usual work.
                pass
            if copies is None:
                _RELEASE(data)
                record_dispatch(_OPERATION, "astropy", "column copies")
                return
            del data._coldefs
            for col, array in copies:
                col.array = array
            record_dispatch(_OPERATION, "rust", "column copies")

        # A closure capturing its own identity would retain the HDU and
        # all copied columns until the next cyclic GC, or indefinitely
        # when callers disable it. Keep both identity checks weak.
        release_ref = weakref.ref(release)
        FITS_rec.__del__ = release
        try:
            return _CLOSE(*args, **kwargs)
        finally:
            if FITS_rec.__del__ is release:
                FITS_rec.__del__ = _RELEASE

    close_ref = weakref.ref(close)
    token = _ACTIVE.set(owner)
    try:
        BinTableHDU._close = close
        yield
    finally:
        if vars(BinTableHDU).get("_close") is close:
            del BinTableHDU._close
        _ACTIVE.reset(token)
