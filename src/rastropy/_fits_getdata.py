"""A scoped fits.getdata path for ordinary unscaled local image planes."""

import mmap
import os
import stat
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import numpy as np
from astropy.io import fits
from astropy.io.fits import convenience, file
from astropy.io.fits.hdu import base, image

from . import _fits_getheader as headers
from . import _fits_info as info
from . import _native
from ._config import record_dispatch

_ORIGINAL = convenience.getdata
_ACTIVE = ContextVar("rastropy_fits_getdata", default=None)
_FILE = file._File
_READER = getattr(_native, "fits_image_hdu", None)
_CARDS = getattr(_native, "fits_cards", None)
_IMAGE = image._ImageBaseHDU
_ARRAY = np.ndarray
_FROMFILE = np.fromfile
_MMAP = mmap.mmap
_BINDINGS = tuple(
    (obj, k, vars(obj)[k])
    for obj, names in (
        (
            _FILE,
            (
                "__init__",
                "close",
                "readarray",
                "_open_fileobj",
                "_open_filename",
                "_maybe_close_mmap",
            ),
        ),
        (base._BaseHDU, ("_get_raw_data",)),
        (base.NonstandardExtHDU, ("match_header",)),
        (
            _IMAGE,
            ("data", "shape", "_get_scaled_image_data", "_update_header_scale_info", "_scale_data"),
        ),
    )
    for k in names
)
_SUPPORTED = (
    info._SUPPORTED
    and _READER is not None
    and _CARDS is headers.cards._CARDS
    and _CARDS is not None
    and fits.getdata is _ORIGINAL
    and _ORIGINAL.__module__ == convenience.__name__
    and not hasattr(_ORIGINAL, "__wrapped__")
    and all(
        getattr(getattr(fn, "__func__", getattr(fn, "fget", fn)), "__module__", None)
        == owner.__module__
        and not hasattr(getattr(fn, "__func__", getattr(fn, "fget", fn)), "__wrapped__")
        for owner, _, fn in _BINDINGS
    )
)


def _live():
    return (
        info._live()
        and file._File is _FILE
        and image._ImageBaseHDU is _IMAGE
        and file._array_from_file is headers.cards._FROM_FILE
        and file.MEMMAP_MODES.get("readonly") == mmap.ACCESS_COPY
        and np.ndarray is _ARRAY
        and np.fromfile is _FROMFILE is headers.cards._NUMPY_READ
        and mmap.mmap is _MMAP
        and getattr(_native, "fits_image_hdu", None) is _READER
        and getattr(_native, "fits_cards", None) is _CARDS
        and all(vars(obj).get(k) is fn for obj, k, fn in _BINDINGS)
        and all(
            cls.data is _IMAGE.data
            and cls._get_raw_data is base._BaseHDU._get_raw_data
            and cls._get_scaled_image_data is _IMAGE._get_scaled_image_data
            and cls._scale_data is _IMAGE._scale_data
            for cls in info._CLASSES[:2]
        )
    )


def _options(args, kwargs):
    if len(args) > 1 or len(kwargs) > 2:
        return None
    ext = args[0] if args else None
    mapping = None
    for key, value in kwargs.items():
        if type(key) is not str:
            return None
        if key == "memmap" and (value is None or type(value) is bool):
            mapping = value
        elif key == "ext" and not args:
            ext = value
        else:
            return None
    if args or "ext" in kwargs:
        if type(ext) is not int or not 0 <= ext < info._LIMIT:
            return None
    return ext, mapping


def _locate(source, size, ext, header):
    result = None
    end = 0
    full = False
    for i, offset, window, (span, used, image_data) in info._walk(source, size, _READER):
        end = offset + span
        if ext is None:
            # With no explicit HDU and an empty primary, Astropy asks for
            # len(hdulist) before trying HDU 1. This visits every extension.
            full = span == used
            ext = 1 if full else 0
        if i == ext:
            if image_data is None:
                return None
            bitpix, shape = image_data
            result = (
                offset + used,
                tuple(shape),
                info._DTYPES[bitpix],
                window[:used] if header else None,
            )
            if not full:
                return result
    return result if end == size else None


def _load(path, options, want_header):
    name = headers.common._local_path(path)
    if name is None:
        return None
    ext, mapping = options
    try:
        if not stat.S_ISREG(os.stat(name).st_mode):
            return None
        stream = open(name, "rb", buffering=0)
    except (OSError, ValueError, OverflowError):
        return None
    with stream:
        try:
            st = os.fstat(stream.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size < info._BLOCK or st.st_size % info._BLOCK:
                return None
            plan = _locate(stream, st.st_size, ext, want_header)
            if plan is None:
                return None
            stream.seek(0)
        except (OSError, ValueError, OverflowError):
            return None
        offset, shape, dtype, raw = plan
        if want_header:
            cards = _CARDS(raw)
            if cards is None:
                return None
            header = headers.cards._from_scanned(cards)
            if (ext == 0 or (ext is None and offset == len(raw))) and "EXTEND" in header:
                # update_extend() reads this primary value in the original.
                header["EXTEND"]
        # Use the very same descriptor for the data and the inspected bytes.
        # Keep Astropy's mapping fallback, native .base array and file close.
        f = _FILE(stream, mode="readonly", memmap=mapping)
        try:
            pixels = f.readarray(shape=shape, dtype=dtype, offset=offset)
            data = pixels.view(pixels.dtype.newbyteorder(">"))
        finally:
            f.close()
    record_dispatch("fits.getdata", "rust", "image and header" if want_header else "image")
    return (data, header) if want_header else data


@contextmanager
def scope():
    """Patch module calls. Previously imported aliases keep their binding."""
    if (
        not _SUPPORTED
        or _ACTIVE.get() is not None
        or fits.getdata is not _ORIGINAL
        or convenience.getdata is not _ORIGINAL
        or fits.conf.lazy_load_hdus is not True
        or fits.conf.strip_header_whitespace is not True
        or any(getattr(fits.conf, k) is not v for k, v in headers._DEFAULTS)
        or not _live()
    ):
        yield
        return
    owner = object()

    @wraps(_ORIGINAL)
    def getdata(filename, *args, header=None, lower=None, upper=None, view=None, **kwargs):
        if (
            (header is None or type(header) is bool)
            and lower is upper is view is None
            and _ACTIVE.get() is owner
            and fits.getdata is convenience.getdata is getdata
            and _live()
        ):
            options = _options(args, kwargs)
            if options is not None:
                result = _load(filename, options, header)
                if result is not None:
                    return result
        record_dispatch("fits.getdata", "astropy", "outside local image domain")
        return _ORIGINAL(
            filename, *args, header=header, lower=lower, upper=upper, view=view, **kwargs
        )

    token = _ACTIVE.set(owner)
    try:
        fits.getdata = convenience.getdata = getdata
        yield
    finally:
        if fits.getdata is getdata:
            fits.getdata = _ORIGINAL
        if convenience.getdata is getdata:
            convenience.getdata = _ORIGINAL
        _ACTIVE.reset(token)
