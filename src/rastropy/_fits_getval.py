"""A scoped shortcut for scalar keywords in ordinary, data-free primary HDUs."""

import builtins
import io
import os
import stat
import sys
import sysconfig
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from hashlib import sha256
from pathlib import Path, PosixPath

import astropy
import numpy as np
from astropy.config import configuration
from astropy.io import fits
from astropy.io.fits import card, convenience, header
from astropy.io.fits.hdu import base, hdulist

from . import _native
from ._config import acceleration_enabled, record_dispatch

_ACTIVE = ContextVar("rastropy_fits_getval", default=None)
_GETVAL = convenience.getval
_GETHEADER = convenience.getheader
_HEADER_SCOPE = ContextVar("rastropy_fits_local_header", default=_GETHEADER)
_GETEXT = convenience._getext
_OPEN = convenience.fitsopen
_READER = getattr(_native, "PrimaryHeader", None)
_GETITEM = header.Header.__getitem__
_CARD = vars(card.Card)["fromstring"]
_VALUE = card.Card.value
# The first lookup can be inside accelerate_fits(), which temporarily
# replaces this classmethod. Remember the original even in that case.
_FROM = getattr(
    sys.modules.get(__package__ + "._fits_image"), "_FROM", vars(header.Header)["fromstring"]
)
_LIMIT = 2880 * 16
_PREFIX = 2880 * 8
_MAX_HEADERS = 64
_CONF = fits.conf
_OPERATION = "fits.getval"


def _pinned():
    try:
        return all(
            sha256(Path(module.__file__).read_bytes()).hexdigest() == checksum
            for module, checksum in (
                (configuration, "9c4a4c838793f301e6bb2005ac7ee4dc918ae3affd3c3405f890042a9cbb2841"),
                (convenience, "a6af138b2e8b5a0a0569849430d3bc81cfbf78d09a13f554947ff2945aa2fe78"),
                (card, "8676456f3086c62311c5788409afa205f03c33d6765d8c16d72d242eb44ce446"),
                (header, "afa2f41f617bd6c73d429f09efd843621965b3d64da6cf1608f983352a5fe906"),
                (hdulist, "a3bae106c5ebce19d0a4b1558ea927b48bb54dfda6b9182b2efd9f675f141954"),
            )
        )
    except (OSError, TypeError):
        return False


_SUPPORTED = (
    sys.implementation.name == "cpython"
    # Both direct readers use only Python bytes and Astropy Card parsing.
    # NumPy is still relevant to Astropy scalar decoding. Keep the wheel
    # combinations checked in the reference suites, including the GIL.
    and (sys.version_info[:2], np.__version__)
    in {
        ((3, 11), "2.4.6"),
        ((3, 12), "2.5.5"),
        ((3, 13), "2.5.5"),
    }
    and not sysconfig.get_config_var("Py_GIL_DISABLED")
    and sys.platform == "linux"
    and sys.byteorder == "little"
    and astropy.__version__ == "7.2.4"
    and _READER is not None
    and _OPEN is fits.open
    and _GETHEADER is fits.getheader
    and all(
        getattr(fn, "__module__", None) == owner.__name__ and not hasattr(fn, "__wrapped__")
        for owner, fn in (
            (convenience, _GETVAL),
            (convenience, _GETHEADER),
            (convenience, _GETEXT),
            (header, _GETITEM),
            (header, _FROM.__func__),
            (card, _CARD.__func__),
            (hdulist, _OPEN),
        )
    )
    and _pinned()
)


def _settings():
    # ConfigItem.set_temp writes the same entries. Resolve the live section on
    # every call, including after a configuration reload. Leave string coercion
    # and legacy aliases to the regular reader.
    config = configuration._cfgobjs.get("astropy")
    if not isinstance(config, dict):
        return False
    section = dict.get(config, "io.fits")
    return (
        isinstance(section, dict)
        and dict.get(section, "lazy_load_hdus") is True
        and dict.get(section, "strip_header_whitespace") is True
        and "enabled_record_valued_keyword_cards" not in section
    )


def _live():
    return (
        threading.current_thread() is threading.main_thread()
        and acceleration_enabled()
        and builtins.open is io.open
        and (
            convenience.getheader is _GETHEADER
            or convenience.getheader is _HEADER_SCOPE.get() is fits.getheader
        )
        and convenience._getext is _GETEXT
        and convenience.fitsopen is _OPEN
        and header.Header.__getitem__ is _GETITEM
        and vars(header.Header).get("fromstring") is _FROM
        and vars(card.Card).get("fromstring") is _CARD
        and card.Card.value is _VALUE
        and card.Card.length == 80
        and not base._BaseHDU._hdu_registry
        and getattr(_native, "PrimaryHeader", None) is _READER
        and fits.conf is _CONF
        and _settings()
    )


def _primary(args, kwargs):
    if args:
        return len(args) == 1 and type(args[0]) is int and args[0] == 0 and not kwargs
    if not kwargs:
        return True
    if len(kwargs) == 1:
        key = next(iter(kwargs))
        return type(key) is str and key == "ext" and type(kwargs[key]) is int and kwargs[key] == 0
    return False


def _local_path(filename):
    if type(filename) is PosixPath:
        filename = str(filename)
    if (
        type(filename) is not str
        or not filename.endswith(".fits")
        or filename.startswith("~")
        or ":" in filename
        or "\0" in filename
    ):
        return None
    return filename


def _lookup(reader, filename, keyword, cache=None):
    filename = _local_path(filename)
    if (
        filename is None
        or type(keyword) is not str
        or not 1 <= len(keyword) <= 8
        or not keyword.isascii()
    ):
        return None
    # The default always reads the current file. Opt-in immutable archives
    # additionally get a bounded cache with a metadata invalidation check.
    try:
        info = os.stat(filename)
        if not stat.S_ISREG(info.st_mode) or info.st_size < 2880 or info.st_size % 2880:
            return None
        if cache is not None:
            signature = (
                info.st_dev,
                info.st_ino,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
                info.st_mode,
            )
            previous = cache.get(filename)
            if previous is not None and previous[0] == signature:
                return previous[1].snapshot(keyword)
            reader = _READER()
        n = min(info.st_size, _LIMIT)
        with open(filename, "rb", buffering=0) as stream:
            # Most supported primary HDUs end in the first 8 blocks.
            first = min(n, _PREFIX)
            raw = stream.read(first)
            if len(raw) != first:
                return None
            found = reader.lookup(raw, keyword)
            if found is None and first < n:
                raw += stream.read(n - first)
                if len(raw) != n:
                    return None
                found = reader.lookup(raw, keyword)
    except (OSError, ValueError, OverflowError):
        return None
    if cache is not None and found is not None:
        if len(cache) >= _MAX_HEADERS and filename not in cache:
            del cache[next(iter(cache))]
        cache[filename] = (signature, reader)
    return found


@contextmanager
def scope(*, assume_immutable=False):
    """Temporarily wrap module lookups. Previously bound calls remain with Astropy."""
    if type(assume_immutable) is not bool:
        raise TypeError("assume_immutable must be a bool")
    if (
        not _SUPPORTED
        or _ACTIVE.get() is not None
        or convenience.getval is not _GETVAL
        or fits.getval is not _GETVAL
        or fits.conf.lazy_load_hdus is not True
        or fits.conf.strip_header_whitespace is not True
        or not _live()
    ):
        yield
        return
    token_obj = object()
    reader = _READER()
    cache = {} if assume_immutable else None

    @wraps(_GETVAL)
    def getval(filename, keyword, *args, **kwargs):
        if (
            reader is not None
            and _ACTIVE.get() is token_obj
            and convenience.getval is getval
            and fits.getval is getval
            and _primary(args, kwargs)
            and _live()
        ):
            selected = _lookup(reader, filename, keyword, cache)
            if selected is not None:
                kind, text = selected
                if kind == 0:
                    record_dispatch(_OPERATION, "rust", "missing")
                    raise KeyError(f"Keyword {keyword.upper()!r} not found.")
                if kind == 1:
                    record_dispatch(_OPERATION, "rust", "text")
                    return text
                record_dispatch(_OPERATION, "rust", "card")
                return card.Card.fromstring(text).value
        record_dispatch(_OPERATION, "astropy", "outside primary header domain")
        return _GETVAL(filename, keyword, *args, **kwargs)

    token = _ACTIVE.set(token_obj)
    try:
        fits.getval = convenience.getval = getval
        yield
    finally:
        reader = None
        if cache is not None:
            cache.clear()
        if fits.getval is getval:
            fits.getval = _GETVAL
        if convenience.getval is getval:
            convenience.getval = _GETVAL
        _ACTIVE.reset(token)
