"""Reuse a bounded set of successful Astropy SI/CGS composition searches."""

import sys
import threading
from contextvars import ContextVar
from fractions import Fraction
from functools import cached_property, wraps
from math import isfinite
from struct import pack
from types import FunctionType

import astropy
import astropy.units as u
from astropy.units.core import _normalize_equivalencies

from ._config import acceleration_enabled, record_dispatch
from ._native import UnitNamespace

_CURRENT = ContextVar("rastropy_unit_system", default=None)
_LIMIT = 256
_UNIT = u.CompositeUnit
_SYSTEMS = {"cgs": u.cgs, "si": u.si}
_ORIGINAL = {name: getattr(u.UnitBase, name) for name in _SYSTEMS}
_METHODS = (_UNIT.to_system, _UNIT.decompose, _UNIT.compose, _UNIT._compose)
_IDENTITY = _normalize_equivalencies([(u.rad, None)])[0][2].__code__
# Keep strong references. Equality and even hashes can conflate distinct
# named units. User-registered units never enter this set.
_NAMED = {
    id(value): value
    for module in (u.si, u.cgs, u.astrophys, u.misc)
    for value in vars(module).values()
    if type(value) in (u.Unit, u.PrefixUnit, u.IrreducibleUnit)
}


def _equivalencies():
    eq = u.get_current_unit_registry().equivalencies
    if not eq:
        return 0
    # Importing cosmology here would itself change the registry.
    cu = sys.modules.get("astropy.cosmology.units")
    if len(eq) == 1 and cu is not None:
        src, dst, forward, backward = eq[0]
        if (
            src is vars(cu).get("redshift")
            and dst is None
            and type(forward) is FunctionType
            and forward is backward
            and forward.__code__ is _IDENTITY
        ):
            return 1
    return None


def _signature(unit, system):
    fields = vars(unit)
    scale = fields.get("_scale")
    bases = fields.get("_bases")
    powers = fields.get("_powers")
    if not (
        type(scale) is float
        and 1e-40 <= scale <= 1e40
        and type(bases) is list
        and type(powers) is list
        and 0 < len(bases) == len(powers) <= 8
        and fields.keys() <= _INPUT_FIELDS
    ):
        return None
    terms = []
    decomposes = False
    for base, power in zip(bases, powers):
        if id(base) not in _NAMED:
            return None
        # If decompose(bases=...) returns the input, composition may also
        # populate its lazy hash, physical type and decomposition caches.
        decomposes |= type(base) is not u.IrreducibleUnit or id(base) not in system.base_ids
        kind = type(power)
        if kind is float:
            if not 0 < abs(power) <= 8:
                return None
            token = pack("d", power)
        elif kind is int:
            if not 0 < abs(power) <= 8:
                return None
            token = power
        elif kind is Fraction:
            if not 0 < abs(power.numerator) <= 64 or power.denominator > 32:
                return None
            token = (power.numerator, power.denominator)
        else:
            return None
        terms.append((id(base), token))
    if not decomposes:
        return None
    return pack("d", scale), tuple(terms)


_INPUT_FIELDS = frozenset(
    ("_scale", "_bases", "_powers", "_hash", "_decomposed_cache", "_physical_type_id", "si", "cgs")
)


class _System:
    def __init__(self, module):
        self.module = module
        self.namespace = UnitNamespace(vars(module))
        self.base_ids = frozenset(map(id, module.bases))

    def unchanged(self, name):
        return (
            vars(u).get(name) is self.module
            and self.namespace.matches(vars(self.module))
            and frozenset(map(id, self.module.bases)) == self.base_ids
        )


def _freeze(result, source, depth=0):
    """Copy only recognized, independent composite state into immutable data."""
    if type(result) is not _UNIT or result is source or depth > 1:
        return None
    fields = vars(result)
    if not {"_scale", "_bases", "_powers"} <= fields.keys():
        return None
    recipe = []
    for key, value in fields.items():
        if key == "_bases":
            if (
                type(value) is not list
                or value is source.bases
                or any(id(base) not in _NAMED for base in value)
            ):
                return None
            value = tuple(value)
        elif key == "_powers":
            if (
                type(value) is not list
                or value is source.powers
                or any(type(p) not in (int, float, Fraction) for p in value)
            ):
                return None
            value = tuple(value)
        elif key == "_decomposed_cache":
            if value is result:
                value = None
            else:
                value = _freeze(value, source, depth + 1)
                if value is None:
                    return None
        elif not (
            (key == "_hash" and type(value) is int)
            or (key == "_scale" and type(value) is float and isfinite(value) and value > 0)
        ):
            return None
        recipe.append((key, value))
    return tuple(recipe)


def _replay(recipe):
    result = object.__new__(_UNIT)
    fields = vars(result)
    for key, value in recipe:
        if key in ("_bases", "_powers"):
            value = list(value)
        elif key == "_decomposed_cache":
            value = result if value is None else _replay(value)
        fields[key] = value
    return result


class UnitSystemScope:
    def __init__(self):
        self.active = self.restored = False
        self.searches = self.hits = self.fallbacks = 0
        self.cache = {}
        self.bindings = None

    def _key(self, unit, name):
        if not (
            type(unit) is _UNIT
            and self.active
            and _CURRENT.get() is self
            and threading.current_thread() is threading.main_thread()
            and astropy.__version__ == "7.2.4"
            and acceleration_enabled()
            and getattr(u.UnitBase, name, None) is _ORIGINAL[name]
            and _UNIT.to_system is _METHODS[0]
            and _UNIT.decompose is _METHODS[1]
            and _UNIT.compose is _METHODS[2]
            and _UNIT._compose is _METHODS[3]
        ):
            return None
        eq = _equivalencies()
        if eq is None:
            return None
        system = self.systems[name]
        signature = _signature(unit, system)
        if signature is not None and system.unchanged(name):
            return name, eq, signature
        return None

    def _binding(self, name):
        reference = _ORIGINAL[name].func
        operation = "units.CompositeUnit." + name

        @cached_property
        @wraps(reference)
        def converted(unit):
            key = self._key(unit, name)
            if key is None:
                self.fallbacks += 1
                record_dispatch(operation, "astropy", "outside unit reuse domain")
                return reference(unit)
            recipe = self.cache.get(key)
            if recipe is not None:
                self.hits += 1
                record_dispatch(operation, "cache", "unit search reuse")
                return _replay(recipe)

            self.searches += 1
            record_dispatch(operation, "astropy", "unit search")
            result = reference(unit)
            if len(self.cache) < _LIMIT:
                recipe = _freeze(result, unit)
                if recipe is not None:
                    self.cache[key] = recipe
            return result

        converted.__set_name__(_UNIT, name)
        return converted

    def __enter__(self):
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Unit system scope requires the main thread")
        if self.bindings is not None or any(
            name in vars(_UNIT)
            or getattr(_UNIT, name) is not original
            or type(original) is not cached_property
            for name, original in _ORIGINAL.items()
        ):
            raise RuntimeError("Unit system binding already in use")
        self.systems = {name: _System(module) for name, module in _SYSTEMS.items()}
        self.bindings = {name: self._binding(name) for name in _SYSTEMS}
        for name, binding in self.bindings.items():
            setattr(_UNIT, name, binding)
        self.token = _CURRENT.set(self)
        self.active = True
        return self

    def __exit__(self, kind, value, traceback):
        if not self.active or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Inactive or foreign unit system scope")
        _CURRENT.reset(self.token)
        del self.token
        self.active = False
        self.cache.clear()
        self.systems.clear()
        self.restored = True
        for name, binding in self.bindings.items():
            if vars(_UNIT).get(name) is binding:
                delattr(_UNIT, name)
            else:
                self.restored = False
        self.bindings.clear()
        if not self.restored and kind is None:
            raise RuntimeError("Unit system binding replaced during scope")
        return False

    def snapshot(self):
        return dict(
            searches=self.searches,
            hits=self.hits,
            fallbacks=self.fallbacks,
            active=self.active,
            restored=self.restored,
            entries=len(self.cache),
        )
