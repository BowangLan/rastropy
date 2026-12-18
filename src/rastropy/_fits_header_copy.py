"""Batch the standard shallow card copies made by Astropy Header.copy."""

import copy
import copyreg
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType

import astropy
from astropy.io.fits import Card, Header, header

from . import _native
from ._config import acceleration_enabled, record_dispatch

_OWNER = ContextVar("rastropy_header_copy", default=None)
_ORIGINAL = Header.copy
_NATIVE = getattr(_native, "fits_header_copy", None)
_SLOTNAMES = copyreg._slotnames
_BINDINGS = (
    (header, "copy", copy),
    (header, "Card", Card),
    (header, "Header", Header),
    (copy, "copy", copy.copy),
    (copy, "_copy_dispatch", copy._copy_dispatch),
    (copy, "dispatch_table", copyreg.dispatch_table),
    (copy, "_reconstruct", copy._reconstruct),
    (copyreg, "_slotnames", _SLOTNAMES),
    (copyreg, "__newobj__", copyreg.__newobj__),
    (Header, "__new__", object.__new__),
    (Header, "__getattribute__", object.__getattribute__),
    (Card, "__new__", object.__new__),
    (Card, "__getattribute__", object.__getattribute__),
    (Card, "__getstate__", object.__getstate__),
    (Card, "__reduce_ex__", object.__reduce_ex__),
    (Card, "__reduce__", object.__reduce__),
    (Card, "__getnewargs__", None),
    (Card, "__getnewargs_ex__", None),
    (Card, "__copy__", None),
    (Card, "__setstate__", None),
    (Card, "keyword", Card.keyword),
    (Card, "field_specifier", Card.field_specifier),
    (Card, "_keywd_FSC_RE", Card._keywd_FSC_RE),
    (_native, "fits_header_copy", _NATIVE),
)
_METHODS = tuple((name, vars(Header)[name]) for name in ("__init__", "append", "clear"))
_NORMALIZE = vars(Card)["normalize_keyword"]


def _intact():
    return (
        all(getattr(obj, name, None) is value for obj, name, value in _BINDINGS)
        and all(vars(Header).get(name) is value for name, value in _METHODS)
        and vars(Card).get("normalize_keyword") is _NORMALIZE
        and Card not in copy._copy_dispatch
        and Card not in copy.dispatch_table
        and ("__slotnames__" not in vars(Card) or vars(Card)["__slotnames__"] == [])
    )


@contextmanager
def scope():
    """Keep stripping, validation of unusual cards and all subclasses in Astropy."""
    owner = threading.current_thread()
    if (
        sys.implementation.name != "cpython"
        or sys.version_info[:2] != (3, 12)
        or astropy.__version__ != "7.2.4"
        or type(_NATIVE) is not BuiltinFunctionType
        or owner is not threading.main_thread()
        or Header.copy is not _ORIGINAL
        or _ORIGINAL.__module__ != header.__name__
        or not acceleration_enabled()
        or not _intact()
    ):
        yield
        return

    @wraps(_ORIGINAL)
    def clone(self, strip=False):
        if (
            type(self) is Header
            and type(strip) is bool
            and _OWNER.get() is clone
            and threading.current_thread() is owner
            and Header.copy is clone
            and acceleration_enabled()
            and _intact()
            and type(vars(self).get("_cards")) is list
        ):
            parts = _NATIVE(self._cards, Card)
            if parts is not None:
                # object.__reduce_ex__ on the first original card would
                # populate this empty class cache. Keep the same transition.
                if "__slotnames__" not in vars(Card):
                    _SLOTNAMES(Card)
                out = Header()
                out._cards, indices = parts
                out._keyword_indices.update(indices)
                record_dispatch("fits.Header.copy", "rust", "shallow cards")
                if strip:
                    out.strip()
                return out
        return _ORIGINAL(self, strip=strip)

    token = _OWNER.set(clone)
    try:
        Header.copy = clone
        yield
    finally:
        if Header.copy is clone:
            Header.copy = _ORIGINAL
        _OWNER.reset(token)
