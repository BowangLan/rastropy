"""Scoped conversion of binary table X fields on the original FITS_rec."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.io.fits import column, fitsrec

from . import _native
from ._config import acceleration_enabled, record_dispatch

_ACTIVE = ContextVar("rastropy_fits_bits", default=None)
_UNPACK = column._unwrapx
_PACK = column._wrapx
_KERNEL = getattr(_native, "fits_bits", None)
_RECORD = fitsrec.FITS_rec
_CONVERT = _RECORD._convert_x
_SCALE = _RECORD._scale_back
_CREATE = vars(_RECORD)["from_columns"]
_NUMPY = {name: getattr(np, name) for name in ("bitwise_and", "add", "left_shift", "array")}
_CODES = tuple((fn, fn.__code__) for fn in (_UNPACK, _PACK, _CONVERT, _SCALE, _CREATE.__func__))


def _convert(source, target, repeat, pack):
    if (
        type(repeat) is not int
        or not 2 <= repeat <= 4096
        or type(source) is not np.ndarray
        or type(target) is not np.ndarray
        or source.ndim != 2
        or target.ndim != 2
        or not target.flags.writeable
    ):
        return False
    raw, values = (target, source) if pack else (source, target)
    rows = len(raw)
    width = (repeat + 7) // 8
    if (
        not 1 <= rows <= 1 << 24
        or (rows < 256 and repeat < 8)
        or rows * repeat > 1 << 28
        # FITS_rec can construct an equivalent, non-interned uint8 dtype.
        or raw.dtype != np.dtype("uint8")
        or raw.dtype.metadata is not None
        or raw.shape != (rows, width)
        or raw.strides[1] != 1
        or raw.strides[0] < width
        or (rows - 1) * raw.strides[0] + width > sys.maxsize
        or values.shape != (rows, repeat)
        or values.strides != (repeat, 1)
        or not values.flags.c_contiguous
        or values.dtype.metadata is not None
        or not (values.dtype == np.dtype(bool) or (pack and values.dtype == np.dtype("uint8")))
        or np.may_share_memory(source, target)
    ):
        return False
    # Work on the existing arrays. FITS_rec owns all lazy caches, aliases,
    # record offsets, repeated writeback and the lifetime of memory maps.
    return _KERNEL(source.view(np.uint8), target.view(np.uint8), pack)


@contextmanager
def scope():
    """Accelerate bit expansion and writeback in a synchronous main-thread scope."""
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or astropy.__version__ != "7.2.4"
        or np.__version__ not in ("2.4.6", "2.5.5")
        or _KERNEL is None
        or fitsrec._unwrapx is not _UNPACK
        or fitsrec._wrapx is not _PACK
        or _UNPACK.__module__ != column.__name__
        or _PACK.__module__ != column.__name__
    ):
        yield
        return
    owner = object()

    def enabled():
        return (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and fitsrec._unwrapx is unpack
            and fitsrec._wrapx is pack
            and getattr(_native, "fits_bits", None) is _KERNEL
            and _RECORD._convert_x is _CONVERT
            and _RECORD._scale_back is _SCALE
            and vars(_RECORD).get("from_columns") is _CREATE
            and all(fn.__code__ is code for fn, code in _CODES)
            and all(getattr(np, name) is fn for name, fn in _NUMPY.items())
        )

    @wraps(_UNPACK)
    def unpack(input, output, repeat):
        if enabled() and sys._getframe(1).f_code is _CONVERT.__code__:
            if _convert(input, output, repeat, False):
                record_dispatch("fits.unpack_bits", "rust", "binary table X")
                return
            record_dispatch("fits.unpack_bits", "astropy", "reference")
        return _UNPACK(input, output, repeat)

    @wraps(_PACK)
    def pack(input, output, repeat):
        if enabled():
            caller = sys._getframe(1).f_code
            if caller is _SCALE.__code__ or caller is _CREATE.__func__.__code__:
                if _convert(input, output, repeat, True):
                    record_dispatch("fits.pack_bits", "rust", "binary table X")
                    return
                record_dispatch("fits.pack_bits", "astropy", "reference")
        return _PACK(input, output, repeat)

    token = _ACTIVE.set(owner)
    try:
        fitsrec._unwrapx = unpack
        fitsrec._wrapx = pack
        yield
    finally:
        _ACTIVE.reset(token)
        if fitsrec._wrapx is pack:
            fitsrec._wrapx = _PACK
        if fitsrec._unwrapx is unpack:
            fitsrec._unwrapx = _UNPACK
