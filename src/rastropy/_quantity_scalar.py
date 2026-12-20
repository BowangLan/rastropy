"""Guarded creation of ordinary scalar Quantities with the default numeric options."""

import functools
import os
import sys
import sysconfig
import threading
from hashlib import sha256
from itertools import chain
from pathlib import Path
from types import BuiltinFunctionType

import astropy
import numpy as np
from astropy.units import (
    CompositeUnit,
    IrreducibleUnit,
    PrefixUnit,
    Quantity,
    Unit,
    UnitBase,
    core,
    quantity,
)
from astropy.units import format as formats
from astropy.units.format import Generic, generic

from . import _native
from . import _quantity_scope as batch
from ._config import _backend, _dispatch, acceleration_enabled, record_dispatch

_KERNEL = getattr(_native, "quantity_scalar", None)
_UNIT_META = type(Unit)
_PARSE = _UNIT_META.__call__
_PHYSICAL = UnitBase._physical_type_id
_NEW = batch._NEW
_DEFAULTS = getattr(_NEW, "__defaults__", None)
_ARRAY = batch._ARRAY
_SET = batch._SET_UNIT
_FINAL = batch._FINALIZE
_DIMENSIONLESS = core.dimensionless_unscaled
_ENV = os.environ
_DISABLED = b"RASTROPY_DISABLE_ACCELERATION"
_FORMAT = formats.get_format
_VALIDATE = vars(Generic).get("_validate_unit")
_UNITS = vars(Generic).get("_units")
_SYMBOLS = vars(Generic).get("_unit_symbols")
_REGISTRY = getattr(generic, "get_current_unit_registry", None)
_REGISTRY_CLASS = getattr(core, "_UnitRegistry", None)
_ENTRIES = getattr(_REGISTRY_CLASS, "registry", None)


def _pinned():
    if (
        sys.implementation.name != "cpython"
        or sys.platform != "linux"
        or sys.byteorder != "little"
        or sysconfig.get_config_var("Py_GIL_DISABLED")
        or (sys.version_info[:2], np.__version__)
        not in {((3, 11), "2.4.6"), ((3, 12), "2.5.5"), ((3, 13), "2.5.5")}
        or astropy.__version__ != "7.2.4"
        or type(_KERNEL) is not BuiltinFunctionType
        or _KERNEL.__self__ is not _native
        or _KERNEL.__name__ != "quantity_scalar"
        or type(_ARRAY) is not BuiltinFunctionType
        or _ARRAY.__name__ != "array"
        or _ARRAY.__module__ != "numpy"
        or Quantity.__bases__ != (np.ndarray,)
        or type(_PHYSICAL) is not functools.cached_property
        or type(_ENV) is not getattr(os, "_Environ", None)
        or type(getattr(_ENV, "_data", None)) is not dict
    ):
        return False
    try:
        return (
            sha256(Path(quantity.__file__).read_bytes()).hexdigest()
            == "a5b0a0803597c68f3f048deec51db5a07a134739f50baf8e6d228bb62bce3597"
            and sha256(Path(core.__file__).read_bytes()).hexdigest()
            == "b9cf8e197c62f41527359da46b8abfb6ed64ce19898d8e5f8989864898637851"
            and sha256(Path(formats.__file__).read_bytes()).hexdigest()
            == "cadec5b332ce68644df1b5cee641167f367d821034fa8b327fbe6f436c8fb97a"
            and sha256(Path(generic.__file__).read_bytes()).hexdigest()
            == "fb766c38144ec30188739895454f987b402fb49d14e3094fc5e41f49dc1daaff"
            and all(
                fn.__module__ == mod.__name__
                and fn.__code__.co_filename == mod.__file__
                and fn.__code__.co_firstlineno == line
                and not hasattr(fn, "__wrapped__")
                for fn, mod, line in (
                    (_NEW, quantity, 412),
                    (_SET, quantity, 817),
                    (_FINAL, quantity, 560),
                    (_PARSE, core, 2018),
                    (_PHYSICAL.func, core, 119),
                    (_FORMAT, formats, 65),
                    (_VALIDATE.__func__, generic, 414),
                    (_UNITS.fget.__wrapped__, generic, 410),
                    (_REGISTRY, core, 1465),
                    (_ENTRIES.fget, core, 1267),
                )
            )
        )
    except (OSError, AttributeError, TypeError):
        return False


_SUPPORTED = _pinned()


def _word(name):
    # For a nonempty ASCII name outside Generic's symbol table,
    # _validate_unit returns exactly the live registry entry. Never cache
    # either a hit or a miss across calls or changes of enabled units.
    if (
        1 <= len(name) <= 64
        and name.isascii()
        and name.isalnum()
        and vars(formats).get("Generic") is Generic
        and vars(formats).get("get_format") is _FORMAT
        and sys.modules.get("astropy.units.format") is formats
        and vars(Generic).get("_validate_unit") is _VALIDATE
        and vars(Generic).get("_units") is _UNITS
        and vars(Generic).get("_unit_symbols") is _SYMBOLS
        and type(_SYMBOLS) is dict
        and name not in _SYMBOLS
        and vars(generic).get("get_current_unit_registry") is _REGISTRY
        and vars(_REGISTRY_CLASS).get("registry") is _ENTRIES
    ):
        current = _REGISTRY()
        if type(current) is _REGISTRY_CLASS and type(current.registry) is dict:
            return current.registry.get(name)
    return None


def wrap(scope, fallback):
    if (
        not _SUPPORTED
        or not acceleration_enabled()
        or getattr(_NEW, "__defaults__", None) is not _DEFAULTS
        or type(_DEFAULTS) is not tuple
        or len(_DEFAULTS) != 6
        or not all(
            a is b for a, b in zip(_DEFAULTS, (None, np.inexact, True, None, False, 0), strict=True)
        )
        or type(_backend.get()) is not str
        or _backend.get() != "auto"
        or type(getattr(_ENV, "_data", None)) is not dict
    ):
        return fallback
    # The live dictionaries are used on every call. Look at descriptors
    # without invoking their getters or comparing user objects by value.
    env = _ENV._data
    bindings = tuple(
        chain.from_iterable(
            (
                (vars(Quantity), "_set_unit", _SET),
                (vars(Quantity), "__array_finalize__", _FINAL),
                (vars(Quantity), "_default_unit", _DIMENSIONLESS),
                (vars(_UNIT_META), "__call__", _PARSE),
                (vars(UnitBase), "_physical_type_id", _PHYSICAL),
                (vars(quantity), "UnitBase", UnitBase),
                (vars(quantity), "Quantity", Quantity),
                (vars(quantity), "Unit", Unit),
                (vars(quantity), "np", np),
                (vars(np), "array", _ARRAY),
                (vars(np), "inexact", _DEFAULTS[1]),
                (vars(_native), "quantity_scalar", _KERNEL),
                (vars(batch), "_ACTIVE", scope),
                (vars(os), "environ", _ENV),
                (vars(_ENV), "_data", env),
            )
        )
    )
    # Keep this order in sync with rust/src/quantity_scalar.rs. The partial
    # lives on the descriptor so all its Python references are GC-visible.
    policy = (
        fallback,
        (scope, vars(scope), Quantity, vars(Quantity), _DIMENSIONLESS),
        (Unit, IrreducibleUnit, PrefixUnit, CompositeUnit),
        bindings,
        (
            batch._CONTEXT.get,
            _backend.get,
            _backend.get(),
            threading.get_ident,
            threading.get_ident(),
        ),
        (env, _DISABLED, acceleration_enabled),
        (_dispatch.get, record_dispatch),
        (_NEW, _DEFAULTS, _word),
    )
    return functools.update_wrapper(functools.partial(_KERNEL, policy), _NEW)
