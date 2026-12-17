"""Scoped recognition of products and pruning of impossible unit suggestions."""

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
from astropy import units as u
from astropy.units.format import FITS, Generic, base

from . import _native
from ._config import acceleration_enabled, record_dispatch

_ACTIVE = ContextVar("rastropy_unit_text", default=None)
_MIXIN = base._ParsingFormatMixin
_PARSE = vars(_MIXIN)["_do_parse"]
_SUGGEST = vars(_MIXIN)["_did_you_mean_units"]
_GET = vars(_MIXIN)["_get_unit"]
_FIX = vars(_MIXIN)["_fix_deprecated"]
_VALIDATE = {cls: cls._validate_unit.__func__ for cls in (Generic, FITS)}
_MEAN = base.did_you_mean
_EXPRESSION = getattr(_native, "unit_expression", None)
_CANDIDATES = getattr(_native, "unit_candidates", None)
_MATCH = getattr(_native, "unit_keys_match", None)
_KNOWN = {
    id(value): value
    for module in (u.si, u.cgs, u.astrophys, u.misc)
    for value in vars(module).values()
    if type(value) in (u.Unit, u.PrefixUnit, u.IrreducibleUnit)
}
_UNIT = u.Unit
_COMPOSITE = u.CompositeUnit


def _product(terms):
    # The grammar reduces powers in input order, then products from the right.
    factors = [unit if p is None else unit**p for unit, p in terms]
    result = factors.pop()
    for unit in reversed(factors):
        result = unit * result
    return result


def _evaluate(cls, expression):
    factor, left, right = expression
    units = cls._units
    if type(units) is not dict:
        return None
    # Resolve against today's registry, including removals. Leave custom units,
    # aliases, symbols, deprecations and lookup errors to the complete parser.
    operands = []
    for word, power in left + right:
        value = units.get(word)
        if value is None or _KNOWN.get(id(value)) is not value:
            return None
        operands.append((value, power))
    if left:
        result = _product(operands[: len(left)])
        if right:
            result = _UNIT(result / _product(operands[len(left) :]))
    else:
        result = _product(operands) ** -1
    if factor is not None:
        if factor.startswith("10**"):
            scale = 10 ** int(factor[4:].strip("()"))
        elif factor.startswith(("10-", "10+")):
            scale = 10 ** int(factor[2:])
        else:
            scale = 1 if factor == "1" else float(factor)
        return _COMPOSITE(scale * result.scale, result.bases, result.powers)
    return _UNIT(result)


class _Names:
    """Bounded suggestion cache, valid only for the exact ordered dictionary."""

    def __init__(self, names):
        self.names = names
        self.lower = [s.lower() for s in self.names]
        self.results = {}

    def suggest(self, cls, word):
        if word in self.results:
            record_dispatch("units.suggest", "rust", "same registry")
            return self.results[word]
        indices = _CANDIDATES(word.lower(), self.lower)
        if indices is None:
            return None
        # Keep every case variant. Astropy handles singularization, ties,
        # accent stripping, formatting and the final SequenceMatcher scores.
        result = _MEAN(word, (self.names[i] for i in indices), fix=cls._fix_deprecated)
        if len(self.results) < 128:
            self.results[word] = result
        record_dispatch("units.suggest", "rust", "character bound")
        return result


def _standard(cls):
    return (
        (cls is Generic or cls is FITS)
        and getattr(cls._validate_unit, "__func__", None) is _VALIDATE[cls]
        and getattr(cls._get_unit, "__func__", None) is _GET.__func__
        and getattr(cls._fix_deprecated, "__func__", None) is _FIX.__func__
        and not cls._deprecated_units
        and u.Unit is _UNIT
        and u.CompositeUnit is _COMPOSITE
        and base.did_you_mean is _MEAN
    )


@contextmanager
def scope():
    """Keep the public Unit class, warning context and registry in Astropy."""
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or astropy.__version__ != "7.2.4"
        or _EXPRESSION is None
        or _CANDIDATES is None
        or _MATCH is None
        or any(
            getattr(cls._do_parse, "__func__", None) is not _PARSE.__func__
            or getattr(cls._did_you_mean_units, "__func__", None) is not _SUGGEST.__func__
            or "_do_parse" in vars(cls)
            or "_did_you_mean_units" in vars(cls)
            or not _standard(cls)
            for cls in (Generic, FITS)
        )
    ):
        yield
        return
    owner = object()
    tables = {}

    def enabled(cls):
        return (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and _standard(cls)
            and vars(cls).get("_do_parse") is parse
            and vars(cls).get("_did_you_mean_units") is suggest
        )

    @classmethod
    @wraps(_PARSE.__func__)
    def parse(cls, s, debug=False):
        if debug is False and type(s) is str and s.isascii() and len(s) <= 256 and enabled(cls):
            expression = _EXPRESSION(s, cls is FITS)
            if expression is not None:
                result = _evaluate(cls, expression)
                if result is not None:
                    record_dispatch("units.parse", "rust", cls.name)
                    return result
            record_dispatch("units.parse", "astropy", "reference")
        return _PARSE.__func__(cls, s, debug)

    @classmethod
    @wraps(_SUGGEST.__func__)
    def suggest(cls, unit):
        if type(unit) is str and unit.isascii() and 1 <= len(unit) <= 128 and enabled(cls):
            units = cls._units
            if type(units) is dict and len(units) <= 8192:
                table = tables.get(cls)
                names = tuple(units)
                if table is None or not _MATCH(table.names, names):
                    table = None
                    if all(type(k) is str and len(k) <= 256 for k in names):
                        table = tables[cls] = _Names(names)
                if table is not None:
                    result = table.suggest(cls, unit)
                    if result is not None:
                        return result
            record_dispatch("units.suggest", "astropy", "reference")
        return _SUGGEST.__func__(cls, unit)

    token = _ACTIVE.set(owner)
    try:
        for cls in (Generic, FITS):
            cls._do_parse = parse
            cls._did_you_mean_units = suggest
        yield
    finally:
        _ACTIVE.reset(token)
        tables.clear()
        for cls in (Generic, FITS):
            if vars(cls).get("_do_parse") is parse:
                del cls._do_parse
            if vars(cls).get("_did_you_mean_units") is suggest:
                del cls._did_you_mean_units
