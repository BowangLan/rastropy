"""Accelerate fixed-width text and numeric ASCII fields inside Astropy's lazy FITS records."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.io.fits import column as fitscolumn
from astropy.io.fits import fitsrec
from astropy.utils.compat import chararray

from . import _native
from ._config import acceleration_enabled, record_dispatch

_DECODE = fitsrec.decode_ascii
_ENCODE = fitsrec._ascii_encode
_CONVERT = fitsrec.FITS_rec._convert_other
_SCALE = fitsrec.FITS_rec._scale_back_strings
_WIDEN = getattr(_native, "fits_decode", None)
_NARROW = getattr(_native, "fits_encode", None)
_NUMBERS = getattr(_native, "fits_numbers", None)
_ASCII = fitsrec.FITS_rec._convert_ascii
_ACTIVE = ContextVar("rastropy_fits_text", default=None)
_MAX_CHARS = 1 << 26
_MIN_ROWS = 4096


def _eligible(a, kind):
    return (
        type(a) is chararray
        and a.ndim == 1
        and a.dtype.kind == kind
        and a.dtype.isnative
        and a.dtype.metadata is None
        and len(a) >= _MIN_ROWS
        and a.strides[0] >= a.itemsize
    )


def _rows(field):
    # For a one-byte item a reshape can preserve the record stride on
    # the singleton axis. Canonicalize just that case before taking a view.
    raw = np.asarray(field)
    if field.itemsize == 1:
        raw = np.ascontiguousarray(raw)
    return raw.reshape(len(field), 1).view(np.uint8)


def _decode(field):
    if not _eligible(field, "S"):
        return None
    width = field.itemsize
    n = len(field)
    if not 1 <= width <= 4096 or n * width > _MAX_CHARS:
        return None
    # Adding a singleton dimension exposes just the bytes of each field,
    # even when thousands of unrelated bytes separate adjacent rows.
    rows = _rows(field)
    result = np.empty(n, dtype=f"U{width}")
    full = _WIDEN(rows, result.view(np.uint32))
    if full is None:
        return None
    # np.char.decode infers the maximum width (minimum one). Astropy
    # then views the result as a chararray and casts only if narrower.
    values = result.view(chararray)
    return values if full else values.copy()


def _encode(a, out):
    if not _eligible(a, "U") or not _eligible(out, "S"):
        return None
    if (
        a.shape != out.shape
        or a.itemsize != 4 * out.itemsize
        or not 1 <= out.itemsize <= 4096
        or out.nbytes > _MAX_CHARS
        or not a.flags.c_contiguous
        or not a.flags.aligned
        or not out.flags.writeable
        or np.may_share_memory(a, out)
    ):
        return None
    # The native result is a separate, fully validated buffer. On a
    # decline the original converter still owns every partial write.
    raw = _NARROW(np.asarray(a).view(np.uint32))
    if raw is None:
        return None
    target = out.view(out.dtype)
    np.copyto(np.asarray(target), raw.view(out.dtype), casting="no")
    return target


def _numbers(column, field):
    if type(column) is not fitscolumn.Column or not _eligible(field, "S"):
        return None
    fmt = column.format
    if type(fmt) is not fitscolumn._AsciiColumnFormat or type(column.null) not in (
        type(None),
        str,
        int,
    ):
        return None
    width = field.itemsize
    if (
        not 1 <= width <= 128
        or fmt.width != width
        or field.nbytes > _MAX_CHARS
        or len(field) > 1 << 24
        or fmt.recformat not in ("i2", "i4", "i8", "f8")
        or type(fitsrec.ASCIITNULL) is not int
        or fitsrec.ASCIITNULL != 0
    ):
        return None
    try:
        null = str(column.null).strip().encode("ascii")[:width]
    except (ValueError, UnicodeEncodeError):
        return None
    return _NUMBERS(_rows(field), fmt.recformat, null)


@contextmanager
def scope():
    """Accelerate FITS_rec field access and writeback within this context."""
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or sys.byteorder != "little"
        or _WIDEN is None
        or _NARROW is None
        or _NUMBERS is None
        or fitsrec.FITS_rec._convert_ascii is not _ASCII
        or any(
            getattr(f, "__module__", None) != fitsrec.__name__
            for f in (_CONVERT, _SCALE, _ASCII, _ENCODE)
        )
        or fitsrec.decode_ascii is not _DECODE
        or fitsrec._ascii_encode is not _ENCODE
        or getattr(_DECODE, "__module__", None) != "astropy.io.fits.util"
    ):
        yield
        return
    owner = object()

    def enabled():
        return (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and fitsrec.decode_ascii is decode
            and fitsrec._ascii_encode is encode
            and fitsrec.FITS_rec._convert_ascii is numbers
            and getattr(_native, "fits_numbers", None) is _NUMBERS
            and getattr(_native, "fits_decode", None) is _WIDEN
            and getattr(_native, "fits_encode", None) is _NARROW
        )

    @wraps(_DECODE)
    def decode(s):
        if (
            enabled()
            and fitsrec.FITS_rec._convert_other is _CONVERT
            and sys._getframe(1).f_code is _CONVERT.__code__
        ):
            result = _decode(s)
            if result is not None:
                record_dispatch("fits.decode_ascii", "rust", "fixed width")
                return result
            record_dispatch("fits.decode_ascii", "astropy", "reference")
        return _DECODE(s)

    @wraps(_ENCODE)
    def encode(inarray, out=None):
        if (
            enabled()
            and fitsrec.FITS_rec._scale_back_strings is _SCALE
            and sys._getframe(1).f_code is _SCALE.__code__
        ):
            result = _encode(inarray, out)
            if result is not None:
                record_dispatch("fits.encode_ascii", "rust", "fixed width")
                return result
            record_dispatch("fits.encode_ascii", "astropy", "reference")
        return _ENCODE(inarray, out=out)

    @wraps(_ASCII)
    def numbers(self, column, field):
        if (
            enabled()
            and type(self) is fitsrec.FITS_rec
            and fitsrec.FITS_rec._convert_other is _CONVERT
            and sys._getframe(1).f_code is _CONVERT.__code__
        ):
            result = _numbers(column, field)
            if result is not None:
                record_dispatch("fits.ascii_numbers", "rust", "fixed width")
                return result
            record_dispatch("fits.ascii_numbers", "astropy", "reference")
        return _ASCII(self, column, field)

    token = _ACTIVE.set(owner)
    try:
        fitsrec.decode_ascii = decode
        fitsrec._ascii_encode = encode
        fitsrec.FITS_rec._convert_ascii = numbers
        yield
    finally:
        _ACTIVE.reset(token)
        if fitsrec.FITS_rec._convert_ascii is numbers:
            fitsrec.FITS_rec._convert_ascii = _ASCII
        if fitsrec._ascii_encode is encode:
            fitsrec._ascii_encode = _ENCODE
        if fitsrec.decode_ascii is decode:
            fitsrec.decode_ascii = _DECODE
