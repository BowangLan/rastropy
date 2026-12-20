"""Read delayed image HDUs while preserving Astropy's lazy list and file."""

import io
import os
import stat
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

from astropy.io import fits
from astropy.io.fits import file, header
from astropy.io.fits.hdu import base, hdulist, image

from . import _fits_getheader as headers
from . import _native
from ._config import record_dispatch

_BASE = base._BaseHDU
_FILE = file._File
_IMAGES = (fits.PrimaryHDU, fits.ImageHDU)
_DELAYED = base.DELAYED
_DESCRIPTOR = header._DelayedHeader
_HEADER = vars(_BASE)["_header"]
_GET = _DESCRIPTOR.__get__
_OLD = vars(_BASE)["_readfrom_internal"]
_PREVIEW = getattr(os, "pread", None)
_READER = getattr(_native, "fits_delayed_image", None)
_SCAN = getattr(_native, "fits_cards", None)
_ACTIVE = ContextVar("rastropy_fits_open", default=None)
_OPERATION = "fits.open"
_BLOCK = 2880
_LIMIT = headers.common._LIMIT
_NEXT = hdulist.HDUList._read_next_hdu
_SELECTOR = base._hdu_class_from_header
_BINDINGS = tuple(
    (owner, key, vars(owner)[key])
    for owner, names in (
        (_BASE, ("__init__",)),
        (base._ValidHDU, ("__init__",)),
        (image._ImageBaseHDU, ("__init__", "_verify_blank")),
        (_FILE, ("read", "seek", "tell")),
        (_DESCRIPTOR, ("__set__", "__delete__")),
    )
    for key in names
)
_MATCHERS = tuple(
    (cls, vars(cls)["match_header"])
    for cls in base.itersubclasses(_BASE)
    if cls.__module__.startswith("astropy.io.fits.") and "match_header" in vars(cls)
)
_SUPPORTED = (
    headers._SUPPORTED
    and _READER is not None
    and _PREVIEW is not None
    and _SCAN is headers.cards._CARDS
    and _SCAN is not None
    and type(_HEADER) is _DESCRIPTOR
    and all(
        getattr(getattr(fn, "__func__", fn), "__module__", None) == cls.__module__
        and not hasattr(getattr(fn, "__func__", fn), "__wrapped__")
        for cls, _, fn in (*_BINDINGS, (_DESCRIPTOR, "__get__", _GET))
    )
    and all(
        getattr(getattr(method, "__func__", None), "__module__", None) == cls.__module__
        and not hasattr(getattr(method, "__func__", None), "__wrapped__")
        for cls, method in _MATCHERS
    )
)


class _ImageKeys(dict, header._BasicHeader):
    """Only visible inside an unmodified Astropy DELAYED image constructor."""


def _live(internal, get):
    return (
        headers._live(internal=internal)
        and base._BaseHDU is hdulist._BaseHDU is _BASE
        and base._File is file._File is _FILE
        and header._DelayedHeader is _DESCRIPTOR
        and vars(_BASE).get("_header") is _HEADER
        and _DESCRIPTOR.__get__ is get
        and fits.PrimaryHDU is _IMAGES[0]
        and fits.ImageHDU is _IMAGES[1]
        and image.PrimaryHDU is _IMAGES[0]
        and image.ImageHDU is _IMAGES[1]
        and base.DELAYED is image.DELAYED is _DELAYED
        and base._hdu_class_from_header is _SELECTOR
        and hdulist.HDUList._read_next_hdu is _NEXT
        and getattr(os, "pread", None) is _PREVIEW
        and getattr(_native, "fits_delayed_image", None) is _READER
        and getattr(_native, "fits_cards", None) is _SCAN
        and all(vars(cls).get(key) is method for cls, key, method in _BINDINGS)
        and all(vars(cls).get("match_header") is method for cls, method in _MATCHERS)
    )


def _file_ok(f):
    return (
        type(f) is _FILE
        and not f.closed
        and f.mode == "readonly"
        and f.close_on_error is True
        and f.file_like is False
        and f.compression is None
        and type(f._file) is io.BufferedReader
        and type(f._file.raw) is io.FileIO
        and type(f.size) is int
        and f.size > 0
        and f.size % _BLOCK == 0
        and headers.common._local_path(f.name) is not None
        and not any(key in vars(f) for key in ("read", "seek", "tell"))
        and not any(key in vars(f._file) for key in ("read", "seek", "tell", "fileno"))
    )


def _peek(f, start):
    # A failed candidate must not advance the file or disturb buffered reads.
    remaining = f.size - start
    if start < 0 or start % _BLOCK or remaining < _BLOCK:
        return None
    fd = f._file.fileno()
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_size != f.size:
        return None
    limit = min(remaining, _LIMIT)
    n = min(limit, headers.common._PREFIX)
    data = _PREVIEW(fd, n, start)
    if len(data) != n:
        return None
    fields = _READER(data, remaining, start == 0)
    if fields is None and n < limit:
        data += _PREVIEW(fd, limit - n, start + n)
        if len(data) != limit:
            return None
        fields = _READER(data, remaining, start == 0)
    if fields is None:
        return None
    return data[: fields[1]], fields


def _delayed(f, unscaled):
    if not _file_ok(f):
        return None
    try:
        start = f.tell()
        plan = _peek(f, start)
    except (OSError, ValueError, OverflowError):
        return None
    if plan is None:
        return None
    raw, (span, used, bitpix, axes, unsigned, checksum, datasum) = plan
    # Preserve Astropy's per-block reads, including the buffer and OS cursors.
    # Compare with the preview before using any metadata in the constructor.
    try:
        for i in range(0, used, _BLOCK):
            if f.read(_BLOCK) != raw[i : i + _BLOCK]:
                f.seek(start)
                return None
    except (OSError, ValueError, OverflowError):
        f.seek(start)
        return None

    values = _ImageKeys(BITPIX=bitpix, NAXIS=len(axes))
    for i, length in enumerate(axes, 1):
        values["NAXIS" + str(i)] = length
    if start:
        values.update(XTENSION="IMAGE", PCOUNT=0, GCOUNT=1)
    else:
        values["SIMPLE"] = True
    if unsigned:
        values.update(BSCALE=1, BZERO=2147483648)
    # Only membership is tested at construction, before checksum verification.
    if checksum:
        values["CHECKSUM"] = True
    if datasum:
        values["DATASUM"] = True
    constructor = _IMAGES[int(start != 0)]
    hdu = constructor(data=_DELAYED, header=values, do_not_scale_image_data=unscaled)
    hdu._file = f
    hdu._header_offset = start
    hdu._data_offset = start + used
    hdu._data_size = span - used
    del hdu._header
    hdu._header_str = raw.decode("ascii")
    record_dispatch(_OPERATION, "rust", "primary" if not start else "image")
    return hdu


def _expand(obj):
    raw = vars(obj).get("_header_str")
    f = vars(obj).get("_file")
    if not (type(raw) is str and _BLOCK <= len(raw) <= _LIMIT and raw.isascii() and _file_ok(f)):
        return None
    start = vars(obj).get("_header_offset")
    if (
        type(start) is not int
        or not 0 <= start < f.size
        or (start == 0) != (type(obj) is _IMAGES[0])
    ):
        return None
    data = raw.encode("ascii")
    plan = _READER(data, f.size - start, start == 0)
    if (
        plan is None
        or plan[1] != len(data)
        or obj._data_size != plan[0] - len(data)
        or obj._data_offset != start + len(data)
    ):
        return None
    cards = _SCAN(data)
    if cards is None:
        return None
    result = headers.cards._from_scanned(cards)
    obj._header_str = None
    vars(obj)["_header"] = result
    record_dispatch(_OPERATION, "rust", "materialize header")
    return result


def _default_options(kwargs):
    return all(
        type(key) is str
        and (
            (key == "save_backup" and value is False)
            or (key == "uint" and value is True)
            or (key == "do_not_scale_image_data" and type(value) is bool)
        )
        for key, value in kwargs.items()
    )


@contextmanager
def scope():
    """Keep delayed headers and data on real Astropy PrimaryHDU and ImageHDU objects."""
    if (
        not _SUPPORTED
        or _ACTIVE.get() is not None
        or fits.conf.lazy_load_hdus is not True
        or fits.conf.strip_header_whitespace is not True
        or any(getattr(fits.conf, k) is not v for k, v in headers._DEFAULTS)
        or not _live(_OLD, _GET)
    ):
        yield
        return
    active = object()

    @wraps(_OLD.__func__)
    def read(cls, data, header=None, checksum=False, ignore_missing_end=False, **kwargs):
        if (
            cls is _BASE
            and type(data) is _FILE
            and header is None
            and checksum is False
            and type(ignore_missing_end) is bool
            and _ACTIVE.get() is active
            and _default_options(kwargs)
            and _live(internal, get)
        ):
            hdu = _delayed(data, kwargs.get("do_not_scale_image_data", False))
            if hdu is not None:
                return hdu
        try:
            result = _OLD.__func__(
                cls,
                data,
                header=header,
                checksum=checksum,
                ignore_missing_end=ignore_missing_end,
                **kwargs,
            )
        except EOFError:
            record_dispatch(_OPERATION, "astropy", "end of file")
            raise
        record_dispatch(_OPERATION, "astropy", "original HDU")
        return result

    @wraps(_GET)
    def get(self, obj, owner=None):
        if (
            self is _HEADER
            and (type(obj) is _IMAGES[0] or type(obj) is _IMAGES[1])
            and "_header" not in vars(obj)
            and _ACTIVE.get() is active
            and _live(internal, get)
        ):
            result = _expand(obj)
            if result is not None:
                return result
        return _GET(self, obj, owner)

    internal = classmethod(read)
    token = _ACTIVE.set(active)
    try:
        _BASE._readfrom_internal = internal
        _DESCRIPTOR.__get__ = get
        yield
    finally:
        _ACTIVE.reset(token)
        if _DESCRIPTOR.__get__ is get:
            _DESCRIPTOR.__get__ = _GET
        if vars(_BASE).get("_readfrom_internal") is internal:
            _BASE._readfrom_internal = _OLD
