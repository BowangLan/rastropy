"""Fuse numerical work only after Astropy has selected its real converter."""

import dis
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import CodeType, FunctionType, ModuleType

import astropy
import numpy as np
from astropy import units as u
from astropy.coordinates import SpectralCoord
from astropy.coordinates.spectral_quantity import SpectralQuantity
from astropy.units import core
from astropy.units import equivalencies as eq

from . import _native
from ._config import acceleration_enabled, record_dispatch

_TO = u.UnitBase.to
_GET = u.UnitBase.get_converter
_APPLY = u.UnitBase._apply_equivalencies
_CONDITION = core._condition_arg
_SPECTRAL = eq.spectral
_QUANTITY_VALUE = u.Quantity.to_value
_SPECTRAL_VALUE = SpectralQuantity.to_value
_RENDER = getattr(_native, "spectral_convert", None)
_OWNER = ContextVar("rastropy_spectral_owner", default=None)
_TYPES = (u.Unit, core.PrefixUnit, core.IrreducibleUnit, u.CompositeUnit)
_EMPTY = np.empty(0, dtype=np.float64)
_MIN = 4096
_MAX = 1 << 26

# These spellings describe the arithmetic stack of the reviewed 7.2.4
# lambdas. Only code objects nested inside the actual spectral factory
# are eligible. A user's equivalent-looking lambda must still be called.
_FORMS = {
    "c x /": ("reciprocal", "c", None),
    "hc x /": ("reciprocal", "hc", None),
    "h x *": ("multiply", "h", None),
    "x h /": ("divide", "h", None),
    "1.0 x /": ("reciprocal", None, None),
    "x c /": ("divide", "c", None),
    "c x *": ("multiply", "c", None),
    "x hc /": ("divide", "hc", None),
    "hc x *": ("multiply", "hc", None),
    "x two_pi *": ("multiply", "two_pi", None),
    "x two_pi /": ("divide", "two_pi", None),
    "two_pi x /": ("reciprocal", "two_pi", None),
    "two_pi x * c /": ("multiply_divide", "two_pi", "c"),
    "c x * two_pi /": ("multiply_divide", "c", "two_pi"),
    "x two_pi * hc /": ("multiply_divide", "two_pi", "hc"),
    "hc x * two_pi /": ("multiply_divide", "hc", "two_pi"),
}
_DENSITY = {
    "f_la_to_f_nu": "c_Aps",
    "f_la_from_f_nu": "c_Aps",
    "f_nu_to_nu_f_nu": None,
    "f_nu_from_nu_f_nu": None,
    "f_la_to_la_f_la": None,
    "f_la_from_la_f_la": None,
    "phot_f_la_to_f_la": "hc",
    "phot_f_la_from_f_la": "hc",
    "phot_f_la_to_f_nu": "h_cgs",
    "phot_f_la_from_f_nu": "h_cgs",
    "phot_f_la_to_phot_f_nu": "c_Aps",
    "phot_f_la_from_phot_f_nu": "c_Aps",
}


def _nested(f, name):
    if type(f) is not FunctionType:
        return ()
    return tuple(c for c in f.__code__.co_consts if type(c) is CodeType and c.co_name == name)


def _contracts():
    if astropy.__version__ != "7.2.4" or sys.version_info[:2] != (3, 12):
        return None, {}, {}
    outer = _nested(_APPLY, "make_converter")
    if len(outer) != 1:
        return None, {}, {}
    inner = [c for c in outer[0].co_consts if type(c) is CodeType and c.co_name == "convert"]
    if len(inner) != 1 or inner[0].co_freevars != ("func", "scale1", "scale2"):
        return None, {}, {}
    ordinary = {}
    for code in _nested(getattr(eq.spectral, "__wrapped__", None), "<lambda>"):
        form = " ".join(i.argrepr for i in dis.get_instructions(code) if i.argrepr)
        if form in _FORMS:
            ordinary[id(code)] = (code, _FORMS[form])
    spectral_density = getattr(eq.spectral_density, "__wrapped__", None)
    density = {}
    for name in _DENSITY:
        for code in _nested(spectral_density, name):
            density[id(code)] = code
    return inner[0], ordinary, density


_CONVERTER, _ORDINARY, _FLUX = _contracts()


def _array(x):
    return (
        type(x) is np.ndarray
        and x.dtype.isnative
        and x.dtype.metadata is None
        and x.flags.aligned
        and x.flags.c_contiguous
    )


def _wavelength(wav, target, shape):
    # Specutils defines an ordinary subclass inheriting the original
    # SpectralQuantity conversion. Don't import an optional package to test it.
    cls = type(wav)
    module = sys.modules.get("specutils.spectra.spectral_axis")
    if cls is u.Quantity:
        original = _QUANTITY_VALUE
    elif (
        cls is SpectralCoord
        or cls is SpectralQuantity
        or (type(module) is ModuleType and cls is vars(module).get("SpectralAxis"))
    ):
        original = _SPECTRAL_VALUE
    else:
        return None
    if (
        cls.to_value is not original
        or "to_value" in vars(wav)
        or wav.unit is not target
        or wav.dtype != np.float64
        or wav.ndim == 0
        or shape[-wav.ndim :] != wav.shape
        or not wav.flags.c_contiguous
        or not wav.flags.aligned
        or wav.dtype.metadata is not None
    ):
        return None
    # Retain Astropy's spectral coordinate and unit behavior. In this
    # domain the axis is already in the requested unit.
    axis = wav.to_value(target, _SPECTRAL())
    if not _array(axis) or axis.dtype != np.float64 or axis.shape != wav.shape:
        return None
    return axis


def _fused(converter, values):
    if (
        type(converter) is not FunctionType
        or converter.__code__ is not _CONVERTER
        or converter.__globals__ is not vars(core)
    ):
        return None
    func, scale1, scale2 = (cell.cell_contents for cell in converter.__closure__)
    if type(func) is not FunctionType or func.__globals__ is not vars(eq):
        return None
    if type(scale1) is not float or type(scale2) is not float:
        return None
    code = func.__code__
    key = id(code)
    if key not in _ORDINARY and key not in _FLUX:
        return None
    try:
        constants = {
            name: cell.cell_contents
            for name, cell in zip(code.co_freevars, func.__closure__ or (), strict=True)
        }
    except ValueError:
        return None
    if key in _ORDINARY:
        _, (op, first, second) = _ORDINARY[key]
        # Two dependent divisions on cache-resident float64 data were
        # slower than NumPy's separate loops on the measured host.
        if (
            op == "reciprocal"
            and scale1 != 1.0
            and values.dtype == np.float64
            and values.size < 1 << 20
        ):
            return None
        # Pure Python constants preserve float32 in NumPy 2. The Rust
        # target is binary64, so it needs promotion at the first operator.
        if values.dtype == np.float32 and type(constants.get(first)) is not np.float64:
            return None
        a = constants.get(first, 1.0)
        b = constants.get(second, 1.0)
        axis = _EMPTY
        family = "spectral"
    else:
        op = code.co_name
        target = u.Hz if op in ("f_nu_to_nu_f_nu", "f_nu_from_nu_f_nu") else u.AA
        a = constants.get(_DENSITY[op], 1.0)
        b = 1.0
        axis = _wavelength(constants.get("wav"), target, values.shape)
        if axis is None:
            return None
        family = "spectral_density"
    if type(a) not in (float, np.float64) or type(b) not in (float, np.float64):
        return None
    result = _RENDER(values, axis, op, (scale1, scale2, a, b))
    if result is not None:
        record_dispatch("units." + family, "rust", op)
    return result


@contextmanager
def scope():
    """Enable scoped conversion on original Quantity and unit objects."""
    if (
        _OWNER.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or u.UnitBase.to is not _TO
        or not acceleration_enabled()
        or _CONVERTER is None
        or _RENDER is None
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or sys.byteorder != "little"
    ):
        yield
        return

    @wraps(_TO)
    def convert(self, other, value=core.UNITY, equivalencies=_TO.__defaults__[1]):
        if (
            type(value) is np.ndarray
            and _MIN <= value.size <= _MAX
            and 1 <= value.ndim <= 6
            and value.dtype in (np.float64, np.float32)
            and _array(value)
            and _OWNER.get() is convert
            and threading.current_thread() is threading.main_thread()
            and u.UnitBase.to is convert
            and any(type(self) is cls for cls in _TYPES)
            and type(self).get_converter is _GET
            and "get_converter" not in vars(self)
            and u.UnitBase._apply_equivalencies is _APPLY
            and core._condition_arg is _CONDITION
            and eq.spectral is _SPECTRAL
            and _native.spectral_convert is _RENDER
            and _native.ephemeris_rounding_nearest()
            and acceleration_enabled()
        ):
            # Exactly one converter lookup, even for generators, user
            # equivalencies, or failures. Never change get_converter itself.
            converter = self.get_converter(core.Unit(other), equivalencies)
            result = _fused(converter, value)
            return converter(value) if result is None else result
        return _TO(self, other, value, equivalencies)

    token = _OWNER.set(convert)
    try:
        u.UnitBase.to = convert
        yield
    finally:
        _OWNER.reset(token)
        if u.UnitBase.to is convert:
            u.UnitBase.to = _TO
