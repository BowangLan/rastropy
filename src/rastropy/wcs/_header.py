"""Guarded WCS construction for standard TAN, TAN-SIP and SIN image headers."""

import os
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType

import astropy
from astropy.io import fits
from astropy.wcs import WCS, Sip, Wcsprm
from astropy.wcs import wcs as reference

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_INIT = WCS.__init__
_OWNER = ContextVar("rastropy_wcs_header", default=None)
_SCAN = getattr(_native, "wcs_header", None)
_BASE = reference.WCSBase
_END = 80 * 4096
_METHODS = tuple(
    (obj, name, getattr(obj, name))
    for obj, names in (
        (reference, "WCSBase Sip Wcsprm _parse_keysel SIP_KW fits"),
        (_BASE, "__init__"),
        (fits, "Header Card HDUList"),
        (fits.Header, "tostring __getitem__ __delitem__ __contains__ get"),
        (fits.Card, "image __str__ _verify _parse_keyword _parse_value"),
    )
    for name in names.split()
)
_CARDS = ((fits.Header, "fromstring"), (fits.Header, "_fromcards"), (fits.Card, "fromstring"))
_CLASS_METHODS = tuple((obj, name, vars(obj)[name]) for obj, name in _CARDS)
_WCS_METHODS = tuple(
    (name, getattr(WCS, name))
    for name in (
        "_remove_sip_kw",
        "_read_sip_kw",
        "_fix_pre2012_scamp_tpv",
        "_read_det2im_kw",
        "_read_distortion_kw",
        "_get_naxis",
        "fix",
        "_fix_scamp",
        "__new__",
        "__setattr__",
        "__getattribute__",
    )
)
_OPTIONS = {"header", "fix", "_do_set", "preserve_units", "fobj"}


class _Serialized(fits.Header):
    """Pass a Header through the reference path without verifying its cards twice."""

    def __init__(self, raw):
        self.raw = raw

    def tostring(self):
        return self.raw


def _ready():
    return (
        threading.current_thread() is threading.main_thread()
        and acceleration_enabled()
        and astropy.__version__ == "7.2.4"
        and type(_SCAN) is BuiltinFunctionType
        and _SCAN.__self__ is _native
        and _SCAN.__name__ == "wcs_header"
        and getattr(_native, "wcs_header", None) is _SCAN
        and _INIT.__module__ == "astropy.wcs.wcs"
        and fits.Card.length == 80
        and fits.conf.strip_header_whitespace is True
        and all(getattr(obj, name, None) is old for obj, name, old in _METHODS)
        and all(vars(obj).get(name) is old for obj, name, old in _CLASS_METHODS)
    )


def _initialize(self, args, kwargs):
    if len(args) > 1 or (args and "header" in kwargs) or not kwargs.keys() <= _OPTIONS:
        return False
    header = args[0] if args else kwargs.get("header")
    fix = kwargs.get("fix", True)
    do_set = kwargs.get("_do_set", True)
    preserve = kwargs.get("preserve_units", False)
    hdus = kwargs.get("fobj")
    if (
        type(header) not in (str, bytes, fits.Header)
        or type(fix) is not bool
        or type(do_set) is not bool
        or type(preserve) is not bool
        or (hdus is not None and type(hdus) is not fits.HDUList)
        or vars(self)
        or not _ready()
        or any(getattr(type(self), name, None) is not old for name, old in _WCS_METHODS)
    ):
        return False
    is_header = type(header) is fits.Header
    if is_header:
        if (
            "tostring" in vars(header)
            or type(header._cards) is not list
            or not 4 <= len(header._cards) < 4096
            or any(type(card) is not fits.Card for card in header._cards)
        ):
            return False
    else:
        if not 320 <= len(header) <= _END or not header.isascii():
            return False
        # A serialized header and a path are both valid WCS inputs.
        try:
            if os.path.exists(header):
                return False
        except (OSError, ValueError):
            pass
    self._preserve_units = preserve
    self._init_kwargs = dict(keysel=None, colsel=None, preserve_units=preserve)
    if is_header:
        # Preserve lazy verification, modifications and warnings on the caller's
        # original Card objects before working with private serialized bytes.
        header = header.tostring().rstrip()
    raw = header.encode("ascii") if type(header) is str else header

    def fallback():
        if not is_header:
            return False
        # The reference checks for a filename on str/bytes. Keep the Header
        # branch even when a serialized input could also be a valid pathname.
        _INIT(self, **{**kwargs, "header": _Serialized(header)})
        return True

    parsed = _SCAN(raw)
    if parsed is None:
        return fallback()
    probe, final_header, dimensions, center, polys = parsed
    # Preserve both WCSLIB parses. The first one establishes dimensionality
    # before SIP consumption and can fail even if the final header is valid.
    keywords = dict(
        key=" ", relax=True, keysel=-1, colsel=None, hdulist=hdus, preserve_units=preserve
    )
    try:
        preliminary = Wcsprm(header=probe, warnings=False, **keywords)
    except reference.NoWcsKeywordsFoundError:
        return fallback()
    if preliminary.naxis != 2:
        return fallback()
    self.naxis = 2
    sip = Sip(*polys, tuple(center)) if polys[0] is not None else None
    core = Wcsprm(header=final_header, **keywords)
    self.naxis = core.naxis
    _BASE.__init__(self, sip, (None, None), core, (None, None))
    if fix:
        self.fix(translate_units="")
    if do_set:
        self.wcs.set()
    self._naxis = list(dimensions)
    self._pixel_bounds = None
    record_dispatch("wcs.init", "rust", "SIP" if sip is not None else "image")
    return True


@wraps(_INIT)
def local_init(self, *args, **kwargs):
    from . import WCS as LocalWCS

    current = WCS.__init__
    if (
        type(self) is LocalWCS
        and (current is _INIT or current is _OWNER.get())
        and _initialize(self, args, kwargs)
    ):
        return
    current(self, *args, **kwargs)


@contextmanager
def scope():
    """Temporarily accelerate the original initializer in the owning context."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("WCS header acceleration requires the main thread")
    if _OWNER.get() is not None or WCS.__init__ is not _INIT or not _ready():
        yield
        return
    # The copy accelerator records the original initializer during import.
    from rastropy import _frame_copy

    if _frame_copy._WCS_INIT is not _INIT:
        yield
        return
    active = True

    @wraps(_INIT)
    def init(self, *args, **kwargs):
        if (
            active
            and type(self) is WCS
            and _OWNER.get() is init
            and WCS.__init__ is init
            and _initialize(self, args, kwargs)
        ):
            return
        _INIT(self, *args, **kwargs)

    token = _OWNER.set(init)
    try:
        WCS.__init__ = init
        yield
    finally:
        active = False
        if WCS.__init__ is init:
            WCS.__init__ = _INIT
        _OWNER.reset(token)
