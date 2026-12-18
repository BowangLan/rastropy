"""Unpack ordinary FITS cards without changing their Python sequence protocol."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType

import astropy
from astropy.config import configuration as config
from astropy.extern.configobj import validate
from astropy.extern.configobj.configobj import ConfigObj, Section
from astropy.io import fits
from astropy.io.fits import Card, card

from . import _native
from ._config import acceleration_enabled, record_dispatch

_ACTIVE = ContextVar("rastropy_fits_fields", default=None)
_GET = Card.__getitem__
_SCAN = getattr(_native, "fits_card_fields", None)
_WHITESPACE = fits.Conf.strip_header_whitespace
_RECORD = fits.Conf.enable_record_valued_keyword_cards
_CONF = fits.conf
_VALIDATOR = config.ConfigItem._validator
_KEYWORD, _VALUE, _COMMENT = Card.keyword, Card.value, Card.comment
_FIELD, _READ = Card.field_specifier, config.ConfigItem.__call__
_HOOKS = (
    (card, "_str_to_num"),
    (config, "get_config"),
    (config.ConfigItem, "__get__"),
    (config.ConfigItem, "__call__"),
    (config.ConfigItem, "_validate_val"),
    (Section, "__getitem__"),
    (validate.Validator, "check"),
    *(
        (Card, name)
        for name in (
            "__init__",
            "__getattribute__",
            "__setattr__",
            "field_specifier",
            "_parse_keyword",
            "_parse_value",
            "_parse_comment",
            "_check_if_rvkc",
            "_check_if_rvkc_image",
            "_split",
            "_value_NFSC_RE",
            "_number_NFSC_RE",
        )
    ),
)
_BINDINGS = tuple((obj, key, getattr(obj, key)) for obj, key in _HOOKS)
_OP = "fits.Card.__getitem__"


def _standard():
    return (
        sys.implementation.name == "cpython"
        and sys.version_info[:2] == (3, 12)
        and astropy.__version__ == "7.2.4"
        and type(_SCAN) is BuiltinFunctionType
        and getattr(_native, "fits_card_fields", None) is _SCAN
        and _GET.__module__ == card.__name__
        and Card.__getattribute__ is object.__getattribute__
        and Card.__setattr__ is object.__setattr__
        and Card.length == 80
        and Card._special_keywords == {"", "COMMENT", "HISTORY", "END", "CONTINUE"}
        and Card._commentary_keywords == {"", "COMMENT", "HISTORY", "END"}
        and Card._value_indicator == "= "
        and all(getattr(cls, key, None) is attr for cls, key, attr in _BINDINGS)
        and fits.conf is card.conf is _CONF
        and type(_CONF) is fits.Conf
        and type(config._cfgobjs) is dict
        and type(_VALIDATOR) is validate.Validator
        and _VALIDATOR.functions.get("boolean") is validate.is_boolean
        and all(
            type(item) is config.ConfigItem
            and item.module == "astropy.io.fits"
            and item.name == name
            and item.cfgtype == "boolean"
            and item._validator is _VALIDATOR
            and item.aliases == aliases
            for item, name, aliases in (
                (_WHITESPACE, "strip_header_whitespace", []),
                (
                    _RECORD,
                    "enable_record_valued_keyword_cards",
                    ["astropy.io.fits.enabled_record_valued_keyword_cards"],
                ),
            )
        )
    )


def _populate(obj, keyword, value, comment, section):
    """Validate before updating any of the lazily populated fields."""
    image = obj._image
    if (
        obj._modified
        or obj._valuemodified
        or obj._invalid
        or obj._hierarch
        or type(image) is not str
        or len(image) != 80
        or not image.isascii()
        or (value is None and obj._valuestring is not None)
        or type(dict.get(section, "enable_record_valued_keyword_cards")) is not bool
        or "enabled_record_valued_keyword_cards" in section
        or fits.Conf.enable_record_valued_keyword_cards is not _RECORD
        or card.conf is not _CONF
        or Card._parse_value is not _PARSE
        or Card._parse_comment is not _PARSE_COMMENT
        or Card._check_if_rvkc is not _RVKC
        or vars(obj).keys() != _STATE
    ):
        return False
    parts = _SCAN(image.encode("ascii"))
    if parts is None:
        return False
    name, kind, token, spelling, text = parts
    if keyword is not None and keyword != name:
        return False
    if value is None:
        if kind == "str":
            parsed = token
        elif kind == "bool":
            parsed = token == "T"
        elif kind == "int":
            parsed = int(token)
        else:
            parsed = float(token)
    if keyword is None:
        obj._keyword = name
    if value is None:
        obj._valuestring = spelling
        obj._value = parsed
    if comment is None:
        obj._comment = text
    record_dispatch(_OP, "rust", "scalar fields")
    return True


_PARSE, _PARSE_COMMENT, _RVKC = Card._parse_value, Card._parse_comment, Card._check_if_rvkc
_STATE = frozenset(vars(Card()))


@contextmanager
def scope():
    """Guard ordinary Card[index] reads, including unpacking by Table.read."""
    owner = threading.current_thread()
    if (
        owner is not threading.main_thread()
        or not acceleration_enabled()
        or Card.__getitem__ is not _GET
        or not _standard()
    ):
        yield
        return

    @wraps(_GET)
    def getitem(self, index):
        if (
            type(self) is Card
            and _ACTIVE.get() is getitem
            and threading.current_thread() is owner
            and Card.__getitem__ is getitem
            and Card.keyword is _KEYWORD
            and Card.value is _VALUE
            and Card.comment is _COMMENT
            and Card.field_specifier is _FIELD
            and card.conf is _CONF
            and config.ConfigItem.__call__ is _READ
            and _VALIDATOR.functions.get("boolean") is validate.is_boolean
            and fits.Conf.strip_header_whitespace is _WHITESPACE
            and acceleration_enabled()
        ):
            # ConfigItem initializes missing entries and can validate or warn on
            # text and aliases. Skip it only for live, already validated booleans.
            root = config._cfgobjs.get("astropy")
            section = dict.get(root, "io.fits") if type(root) is ConfigObj else None
            strip = (
                dict.get(section, "strip_header_whitespace") if type(section) is Section else None
            )
            if type(strip) is bool and getattr(self, "_field_specifier", False) is None:
                keyword, value, comment = self._keyword, self._value, self._comment
                if (
                    (keyword is None or type(keyword) is str)
                    and (value is None or type(value) in (str, bool, int, float))
                    and (comment is None or type(comment) is str)
                ):
                    if keyword is None or value is None or comment is None:
                        if not _populate(self, keyword, value, comment, section):
                            return _GET(self, index)
                        keyword, value, comment = self._keyword, self._value, self._comment
                    else:
                        record_dispatch(_OP, "python", "cached fields")
                    if strip:
                        if type(value) is str:
                            value = value.rstrip()
                        comment = comment.rstrip()
                    # Keep native tuple indexing, including slices, failures,
                    # and custom __index__ callbacks after all three reads.
                    return (keyword, value, comment)[index]
        return _GET(self, index)

    token = _ACTIVE.set(getitem)
    try:
        Card.__getitem__ = getitem
        yield
    finally:
        if Card.__getitem__ is getitem:
            Card.__getitem__ = _GET
        _ACTIVE.reset(token)
