"""Bulk compaction of ordinary FITS headers with the original card objects."""

import hashlib
import sys
import threading
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from types import BuiltinFunctionType, FunctionType
from weakref import getweakrefcount

import astropy
from astropy.io.fits import Card, Header, card, header

from . import _native
from ._config import acceleration_enabled, record_dispatch

_OWNER = ContextVar("rastropy_header_edits", default=None)
_STRIP = Header.strip
_DELETE = Header.__delitem__
_COMPACT = getattr(_native, "fits_header_compact", None)
_FILES = (
    (card, "8676456f3086c62311c5788409afa205f03c33d6765d8c16d72d242eb44ce446"),
    (header, "afa2f41f617bd6c73d429f09efd843621965b3d64da6cf1608f983352a5fe906"),
)
_NAMES = (
    "get",
    "remove",
    "__getitem__",
    "_cardindex",
    "_updateindices",
    "_haswildcard",
    "_wildcardmatch",
)
_METHODS = tuple((name, vars(Header)[name]) for name in ("strip", "__delitem__", *_NAMES))
_CODES = tuple(getattr(fn, "__code__", None) for _, fn in _METHODS)
_CHECKS = (
    (header, "Card", Card),
    (header, "Header", Header),
    (Header, "__getattribute__", object.__getattribute__),
    (Header, "__setattr__", object.__setattr__),
    (Card, "__getattribute__", object.__getattribute__),
    (_native, "fits_header_compact", _COMPACT),
)
_ATTRIBUTES = tuple(
    (name, vars(Card)[name])
    for name in ("keyword", "field_specifier", "normalize_keyword", "value")
)


def _supported():
    if (
        astropy.__version__ != "7.2.4"
        or sys.implementation.name != "cpython"
        or type(_COMPACT) is not BuiltinFunctionType
        or any(
            type(f) is not FunctionType
            or f.__qualname__ != f"Header.{name}"
            or f.__globals__ is not vars(header)
            for name, f in _METHODS
        )
    ):
        return False
    try:
        return all(
            hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() == v for m, v in _FILES
        )
    except (TypeError, OSError, AttributeError):
        return False


def _ordinary(h):
    state = vars(h)
    cards = state.get("_cards")
    indices = state.get("_keyword_indices")
    rvkc = state.get("_rvkc_indices")
    return (
        type(cards) is list
        and 16 <= len(cards) <= 262144
        and type(indices) is defaultdict
        and indices.default_factory is list
        and type(rvkc) is defaultdict
        and rvkc.default_factory is list
        and not rvkc
        and type(state.get("_modified")) is bool
        and not any(k in state for k in _NAMES)
        # Never read the dimension counts or run a wildcard on a Card subclass
        # speculatively. Its properties can be stateful.
        and all(type(c) is Card for c in cards)
        # Card finalization with weak references can expose intermediate states.
        and not any(map(getweakrefcount, cards))
    )


@contextmanager
def scope():
    owner = threading.current_thread()
    if (
        owner is not threading.main_thread()
        or not acceleration_enabled()
        or Header.strip is not _STRIP
        or Header.__delitem__ is not _DELETE
        or _OWNER.get() is not None
        or not _supported()
    ):
        yield
        return

    def active(h):
        return (
            type(h) is Header
            and _OWNER.get() is strip
            and threading.current_thread() is owner
            and acceleration_enabled()
            and Header.strip is strip
            and Header.__delitem__ is delete
            and all(getattr(o, k, None) is v for o, k, v in _CHECKS)
            and all(vars(Card).get(k) is f for k, f in _ATTRIBUTES)
            and all(vars(Header).get(k) is v for k, v in _METHODS[2:])
            and all(f.__code__ is c for (_, f), c in zip(_METHODS, _CODES, strict=True))
            and _ordinary(h)
        )

    def compact(h, kind, axes=0, fields=0, selection=None):
        count = _COMPACT(h._cards, h._keyword_indices, Card, axes, fields, selection)
        if count is None:
            return False
        if count:
            h._modified = True
        record_dispatch(
            "fits.Header.strip" if selection is None else "fits.Header.__delitem__", "rust", kind
        )
        return True

    @wraps(_STRIP)
    def strip(self):
        if active(self):
            # Preserve lazy value parsing in the same order as Header.strip.
            axes = self.get("NAXIS", 0)
            fields = self.get("TFIELDS", 0)
            if (
                type(axes) is int
                and type(fields) is int
                and 0 <= axes <= 999
                and 0 <= fields <= 999
                and compact(self, "structural", axes, fields)
            ):
                return None
        return _STRIP(self)

    @wraps(_DELETE)
    def delete(self, key):
        # Single-card edits, including internal index maintenance, bypass all guards.
        if type(key) is slice:
            if (
                all(v is None or type(v) is int for v in (key.start, key.stop, key.step))
                # Astropy reverses a range iterator for negative steps and can raise.
                and (key.step is None or key.step > 0)
                and active(self)
            ):
                chosen = range(*key.indices(len(self._cards)))
                if len(chosen) >= 8 and compact(self, "slice", selection=list(chosen)):
                    return
        elif (
            type(key) is str and ("*" in key or "?" in key or key.endswith("...")) and active(self)
        ):
            # Astropy owns regex translation and matching, including invalid patterns.
            chosen = self._wildcardmatch(key)
            if compact(self, "wildcard", selection=chosen):
                return
        return _DELETE(self, key)

    token = _OWNER.set(strip)
    try:
        Header.strip = strip
        Header.__delitem__ = delete
        yield
    finally:
        if Header.__delitem__ is delete:
            Header.__delitem__ = _DELETE
        if Header.strip is strip:
            Header.strip = _STRIP
        _OWNER.reset(token)
