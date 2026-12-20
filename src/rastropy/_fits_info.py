"""Summarize ordinary local FITS extensions with the original HDUList formatter."""

import io
import os
import stat
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

from astropy.io import fits
from astropy.io.fits import convenience
from astropy.io.fits.hdu import base, hdulist, image, table

from . import _fits_getheader as headers
from . import _native
from ._config import record_dispatch

_ORIGINAL = convenience.info
_FORMAT = hdulist.HDUList.info
_READER = getattr(_native, "fits_info_hdu", None)
_ACTIVE = ContextVar("rastropy_fits_info", default=None)
_LIMIT = 128
_BLOCK = 2880
_METHODS = (
    (convenience, "info", _ORIGINAL),
    (hdulist.HDUList, "info", _FORMAT),
    (image._ImageBaseHDU, "_summary", image._ImageBaseHDU._summary),
    (image._ImageBaseHDU, "_dtype_for_bitpix", image._ImageBaseHDU._dtype_for_bitpix),
    (table._TableBaseHDU, "_summary", table._TableBaseHDU._summary),
)
_CLASSES = (fits.PrimaryHDU, fits.ImageHDU, fits.BinTableHDU)
_DTYPES = {8: "uint8", 16: "int16", 32: "int32", 64: "int64", -32: "float32", -64: "float64"}
_ATTRIBUTES = tuple(
    (owner, attr, getattr(owner, attr))
    for owner in _CLASSES
    for attr in ("name", "ver", "_summary")
)
_SUPPORTED = (
    headers._SUPPORTED
    and _READER is not None
    and fits.info is _ORIGINAL
    and all(
        getattr(fn, "__module__", None) == getattr(obj, "__module__", obj.__name__)
        and not hasattr(fn, "__wrapped__")
        for obj, _, fn in _METHODS
    )
    and all(
        getattr(getattr(getattr(base._BaseHDU, key), "fget", None), "__module__", None)
        == base.__name__
        for key in ("name", "ver")
    )
    and all(
        cls.name is base._BaseHDU.name
        and cls.ver is base._BaseHDU.ver
        and cls._summary
        is (
            table._TableBaseHDU._summary
            if cls is fits.BinTableHDU
            else image._ImageBaseHDU._summary
        )
        for cls in _CLASSES
    )
)


def _live():
    return (
        headers._live()
        and (fits.PrimaryHDU, fits.ImageHDU, fits.BinTableHDU) == _CLASSES
        and fits.HDUList is hdulist.HDUList
        and image.BITPIX2DTYPE is base.BITPIX2DTYPE
        and type(image.BITPIX2DTYPE) is dict
        and image.BITPIX2DTYPE == _DTYPES
        and fits.PrimaryHDU._default_name == "PRIMARY"
        and fits.ImageHDU._default_name == fits.BinTableHDU._default_name == ""
        and getattr(_native, "fits_info_hdu", None) is _READER
        and all(vars(owner).get(key) is fn for owner, key, fn in _METHODS[1:])
        and all(getattr(owner, key, None) is fn for owner, key, fn in _ATTRIBUTES)
    )


class _Row(tuple):
    """Provide HDUList.info with the exact tuple an unloaded HDU would return."""

    __slots__ = ()

    def _summary(self):
        return self


class _Rows(list):
    """The formatter accesses only the filename and each HDU's summary."""

    __slots__ = ("_file",)


def _walk(source, size, reader):
    """Yield validated HDUs in order. A caller needing the whole file checks EOF."""
    index = 0
    offset = 0
    carry = b""
    while offset < size:
        if index >= _LIMIT:
            return
        remaining = size - offset
        limit = min(remaining, headers.common._LIMIT)
        if carry:
            # The previous bounded read included the start of this HDU.
            # The descriptor is already positioned at offset + len(carry).
            data = carry
        else:
            if offset:
                source.seek(offset)
            n = min(limit, headers.common._PREFIX) if index else limit
            data = source.read(n)
            if len(data) != n:
                return
        plan = reader(data, remaining, index == 0)
        if plan is None and len(data) < limit:
            data += source.read(limit - len(data))
            if len(data) != limit:
                return
            plan = reader(data, remaining, index == 0)
        if plan is None:
            return
        yield index, offset, data, plan
        span = plan[0]
        carry = data[span:]
        offset += span
        index += 1


def _scan(source, size):
    rows = _Rows()
    rows._file = source
    end = 0
    for _, offset, _, plan in _walk(source, size, _READER):
        span, name, ver, kind, count, dims, fmt = plan
        shape = f"{dims[0]}R x {dims[1]}C" if kind == "BinTableHDU" else tuple(dims)
        rows.append(_Row((name, ver, kind, count, shape, fmt, "")))
        end = offset + span
    return rows if end == size else None


def _try_local(filename, output):
    name = headers.common._local_path(filename)
    if name is None:
        return None
    try:
        # Do not open a pipe even if its name happens to end in .fits.
        if not stat.S_ISREG(os.stat(name).st_mode):
            return None
        source = open(name, "rb", buffering=0)
    except (OSError, ValueError, OverflowError):
        return None
    with source:
        try:
            info = os.fstat(source.fileno())
            size = info.st_size
            if not stat.S_ISREG(info.st_mode) or size < _BLOCK or size % _BLOCK:
                return None
            rows = _scan(source, size)
        except (OSError, ValueError, OverflowError):
            return None
        if rows is None:
            return None
        # Commit to output only after checking the last extension. A failed
        # write must propagate to the caller, never be retried by the fallback.
        record_dispatch("fits.info", "rust", "HDU summaries")
        return (_FORMAT(rows, output=output),)


@contextmanager
def scope():
    """Replace module-level summary functions only while this owner is active."""
    if (
        not _SUPPORTED
        or _ACTIVE.get() is not None
        or fits.info is not _ORIGINAL
        or convenience.info is not _ORIGINAL
        or fits.conf.lazy_load_hdus is not True
        or fits.conf.strip_header_whitespace is not True
        or any(getattr(fits.conf, key) is not value for key, value in headers._DEFAULTS)
        or not _live()
    ):
        yield
        return
    owner = object()

    @wraps(_ORIGINAL)
    def info(filename, output=None, **kwargs):
        if (
            not kwargs
            and (
                output is None or output is False or type(output) in (io.StringIO, io.TextIOWrapper)
            )
            and _ACTIVE.get() is owner
            and fits.info is convenience.info is info
            and _live()
        ):
            result = _try_local(filename, output)
            if result is not None:
                return result[0]
        record_dispatch("fits.info", "astropy", "outside local summary domain")
        return _ORIGINAL(filename, output=output, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        fits.info = convenience.info = info
        yield
    finally:
        if fits.info is info:
            fits.info = _ORIGINAL
        if convenience.info is info:
            convenience.info = _ORIGINAL
        _ACTIVE.reset(token)
