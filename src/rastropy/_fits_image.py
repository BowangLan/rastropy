"""Guarded FITS header and image operations for the original Astropy HDUs."""

import io
import math
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.io.fits import Card, Header, ImageHDU, PrimaryHDU
from astropy.io.fits import file as _file
from astropy.io.fits.file import _File
from astropy.io.fits.hdu import image
from astropy.io.fits.hdu.base import _ValidHDU

from . import _native
from ._config import acceleration_enabled, record_dispatch
from ._fits_bits import scope as bit_scope
from ._fits_columns import scope as column_scope
from ._fits_pack import scope as pack_scope
from ._fits_text import scope as text_scope

_Image = image._ImageBaseHDU
_ACTIVE = ContextVar("rastropy_fits_image", default=None)
_MAX = 1 << 30
_PIXELS = getattr(_native, "fits_pixels", None)
_DECODE = getattr(_native, "fits_decode_owned", None)
_LOAD = _Image._get_scaled_image_data
_RAW = _Image._get_raw_data
_READ = _File.readarray
_FROM_FILE = _file._array_from_file
_NUMPY_READ = np.fromfile
_SUM = getattr(_native, "fits_image_sum", None)
_CARDS = getattr(_native, "fits_cards", None)
_FROM = vars(Header)["fromstring"]
_SCALE = _Image._scale_data
_WRITE = _Image._writedata_internal
_DATA = _Image._calculate_datasum
_COMPUTE = _ValidHDU._compute_checksum
_PSEUDO = image._is_pseudo_integer
_ZERO = image._pseudo_zero
_DTYPE = _Image._dtype_for_bitpix
_CARD_METHODS = tuple(
    (cls, name, vars(cls)[name])
    for cls, names in (
        (
            Card,
            (
                "__init__",
                "keyword",
                "field_specifier",
                "fromstring",
                "normalize_keyword",
                "_parse_keyword",
                "_check_if_rvkc_image",
                "_rvkc_keyword_val_comm_RE",
                "_rvkc_keyword_name_RE",
            ),
        ),
        (Header, ("__init__", "clear", "_fromcards")),
    )
    for name in names
)
_SPECIAL = frozenset(("", "COMMENT", "HISTORY", "END", "CONTINUE"))


def _ordinary(a):
    return (
        type(a) is np.ndarray
        and 1 <= a.ndim <= 6
        and 4096 <= a.nbytes <= _MAX
        and a.flags.c_contiguous
        and a.flags.aligned
        and a.dtype.metadata is None
        and (a.dtype.kind in "iu" or (a.dtype.kind == "f" and a.itemsize in (4, 8)))
        and a.itemsize in (1, 2, 4, 8)
    )


def _bytes(a):
    return a.reshape(-1).view(np.uint8)


def _pseudo_image(hdu):
    b = hdu._orig_bitpix
    return (
        type(b) is int
        and b in (8, 16, 32, 64)
        and hdu._uint is True
        and hdu._do_not_scale_image_data is False
        and hdu._blank is None
        and type(hdu._orig_bscale) in (int, float)
        and hdu._orig_bscale == 1
        and type(hdu._orig_bzero) in ((int,) if b == 8 else (int, float))
        and hdu._orig_bzero == (-128 if b == 8 else 1 << (b - 1))
        and (hdu._file is None or (type(hdu._file) is _File and not hdu._file.strict_memmap))
        and type(hdu)._dtype_for_bitpix is _DTYPE
        and "_dtype_for_bitpix" not in vars(hdu)
    )


def _scalable(hdu, a):
    if not (_ordinary(a) and _pseudo_image(hdu)):
        return False
    b = hdu._orig_bitpix
    return a.dtype == (np.dtype("u1") if b == 8 else np.dtype(f">i{b // 8}"))


def _private_read(hdu, offset, shape):
    # Only the real file, non-mapped np.fromfile branch returns a new,
    # private, owning allocation. Buffer-backed HDUs and compressed streams
    # must never be modified. Keep Astropy's seek, read and restore logic.
    f = hdu._file
    return (
        _DECODE is not None
        and getattr(_native, "fits_decode_owned", None) is _DECODE
        and type(f) is _File
        and f.mode == "readonly"
        and f.memmap is False
        and f.compression is None
        and type(f._file) is io.BufferedReader
        and type(f._file.raw) is io.FileIO
        and hdu._buffer is None
        and type(offset) is int
        and offset >= 0
        and type(shape) in (tuple, list)
        and 1 <= len(shape) <= 6
        and all(type(n) is int and n > 0 for n in shape)
        and _pseudo_image(hdu)
        and 4096 <= math.prod(shape) * (hdu._orig_bitpix // 8) <= _MAX
        and type(hdu)._get_raw_data is _RAW
        and "_get_raw_data" not in vars(hdu)
        and "_scale_data" not in vars(hdu)
        and _File.readarray is _READ
        and "readarray" not in vars(f)
        and _file._array_from_file is _FROM_FILE
        and np.fromfile is _NUMPY_READ
    )


def _card_methods_live():
    return (
        Card.length == 80
        and Card._special_keywords == _SPECIAL
        and all(vars(c).get(k) is method for c, k, method in _CARD_METHODS)
    )


def _header(data):
    if (
        type(data) not in (str, bytes)
        or not 1280 <= len(data) <= 80 * 262144
        or not data.isascii()
        or not _card_methods_live()
    ):
        return None
    cards = _CARDS(data if type(data) is bytes else data.encode("ascii"))
    if cards is None:
        return None
    return _from_scanned(cards)


def _from_scanned(cards):
    """Construct independent Astropy cards for each call, preserving lazy state."""
    header = Header()
    for idx, (text, keyword) in enumerate(cards):
        # The scanner only returns whole 80-character images. Keep lazy
        # values and comments, including Astropy's own verification state.
        card = Card()
        card._image = text
        card._verified = False
        header._cards.append(card)
        if keyword is None:
            keyword = Card.normalize_keyword(card.keyword)
            if card.field_specifier is not None:
                header._rvkc_indices[card.rawkeyword].append(idx)
        else:
            card._keyword = keyword
        header._keyword_indices[keyword].append(idx)
    header._modified = False
    return header


@contextmanager
def _image_scope():
    if (
        threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or _ACTIVE.get() is not None
        or sys.implementation.name != "cpython"
        or sys.version_info[:2] != (3, 12)
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or sys.byteorder != "little"
        or any(fn is None for fn in (_CARDS, _SUM, _PIXELS))
        or any(
            fn.__module__ != cls.__module__
            for cls, fn in (
                (_Image, _DATA),
                (_Image, _SCALE),
                (_Image, _WRITE),
                (_ValidHDU, _COMPUTE),
                (Header, _FROM.__func__),
                (_Image, _DTYPE),
            )
        )
    ):
        yield
        return
    owner = object()

    def enabled():
        return (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and getattr(_native, "fits_pixels", None) is _PIXELS
            and getattr(_native, "fits_image_sum", None) is _SUM
            and getattr(_native, "fits_cards", None) is _CARDS
            and image._is_pseudo_integer is _PSEUDO
            and image._pseudo_zero is _ZERO
            and all(vars(cls).get(name) is wrapper for cls, name, _, wrapper in bindings)
        )

    @wraps(_FROM.__func__)
    def fromstring(cls, data, sep=""):
        if cls is Header and type(sep) is str and not sep and enabled():
            result = _header(data)
            if result is not None:
                record_dispatch("fits.header", "rust", "card images")
                return result
        return _FROM.__func__(cls, data, sep)

    @wraps(_SCALE)
    def scale(self, raw_data):
        if type(self) in (PrimaryHDU, ImageHDU) and enabled() and _scalable(self, raw_data):
            out = np.empty(raw_data.shape, dtype=_DTYPE(self))
            _PIXELS(_bytes(raw_data), _bytes(out), out.itemsize, True, True)
            record_dispatch("fits.scale", "rust", "pseudo integer")
            return out
        return _SCALE(self, raw_data)

    @wraps(_LOAD)
    def load(self, offset, shape):
        if (
            type(self) in (PrimaryHDU, ImageHDU)
            and enabled()
            and type(self)._scale_data is scale
            and _private_read(self, offset, shape)
        ):
            # Binary fromfile does not convert the bytes. Request the final
            # dtype of identical width, then decode the freshly read words.
            arr = _RAW(self, shape, _DTYPE(self), offset)
            owner = arr.base
            if (
                type(owner) is np.ndarray
                and owner.flags.owndata
                and owner.flags.writeable
                and owner.shape == (arr.size,)
                and owner.dtype == arr.dtype
                and arr.flags.c_contiguous
                and sys.getrefcount(owner) == 3
                and sys.getrefcount(arr) == 2
            ):
                del arr
                owner.resize(shape)
                _DECODE(_bytes(owner), owner.itemsize)
                record_dispatch("fits.scale", "rust", "private read")
                return owner
            # Reuse the bytes already read even if their ownership differs.
            stored = np.dtype(image.BITPIX2DTYPE[self._orig_bitpix]).newbyteorder(">")
            return self._scale_data(arr.view(stored))
        return _LOAD(self, offset, shape)

    @wraps(_WRITE)
    def write(self, fileobj):
        if type(self) in (PrimaryHDU, ImageHDU) and type(fileobj) is _File and enabled():
            # Never trigger a lazy load just to choose a backend.
            a = vars(self).get("data")
            if _ordinary(a) and _PSEUDO(a.dtype):
                out = np.empty(a.shape, dtype=f">i{a.itemsize}")
                _PIXELS(_bytes(a), _bytes(out), a.itemsize, a.dtype.isnative, False)
                record_dispatch("fits.write", "rust", "pseudo integer")
                fileobj.writearray(out)
                return out.nbytes
        return _WRITE(self, fileobj)

    @wraps(_DATA)
    def datasum(self):
        if (
            type(self) in (PrimaryHDU, ImageHDU)
            and enabled()
            and type(self)._compute_checksum is compute
            and "_compute_checksum" not in vars(self)
        ):
            a = vars(self).get("data")
            if _ordinary(a):
                value = _SUM(_bytes(a), a.itemsize, a.dtype.isnative, _PSEUDO(a.dtype), 0)
                record_dispatch("fits.datasum", "rust", "image")
                return np.uint32(value)
        return _DATA(self)

    @wraps(_COMPUTE)
    def compute(self, data, sum32=0):
        if (
            type(self) in (PrimaryHDU, ImageHDU)
            and enabled()
            and type(data) is np.ndarray
            and data.ndim == 1
            and data.dtype == np.dtype("u1")
            and data.dtype.metadata is None
            and data.flags.c_contiguous
            and data.size <= _MAX
            and type(sum32) in (int, np.uint32)
            and 0 <= sum32 <= 0xFFFFFFFF
        ):
            value = _SUM(data, 1, False, False, int(sum32))
            record_dispatch("fits.checksum", "rust", "storage bytes")
            return np.uint32(value)
        return _COMPUTE(self, data, sum32)

    bindings = (
        (Header, "fromstring", _FROM, classmethod(fromstring)),
        (_Image, "_scale_data", _SCALE, scale),
        (_Image, "_get_scaled_image_data", _LOAD, load),
        (_Image, "_writedata_internal", _WRITE, write),
        (_Image, "_calculate_datasum", _DATA, datasum),
        (_ValidHDU, "_compute_checksum", _COMPUTE, compute),
    )
    if any(vars(cls).get(name) is not old for cls, name, old, _ in bindings):
        yield
        return
    token = _ACTIVE.set(owner)
    try:
        for cls, name, _, wrapper in bindings:
            setattr(cls, name, wrapper)
        yield
    finally:
        _ACTIVE.reset(token)
        for cls, name, old, wrapper in reversed(bindings):
            if vars(cls).get(name) is wrapper:
                setattr(cls, name, old)


@contextmanager
def scope():
    with bit_scope(), text_scope(), column_scope(), pack_scope(), _image_scope():
        yield
