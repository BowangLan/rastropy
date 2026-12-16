"""Preserve lazy FLRW property semantics while avoiding repeated unit algebra."""

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cached_property, wraps

import astropy
import numpy as np
from astropy import constants as const
from astropy import cosmology as co
from astropy import units as u
from astropy.cosmology._src.traits.hubble import HubbleParameter

from . import _native
from ._config import acceleration_enabled, record_dispatch
from ._density import _standard_redshift

_NAMES = ("h", "hubble_distance", "hubble_time")
_ORIGINALS = tuple(getattr(HubbleParameter, name) for name in _NAMES)
_FUNCTIONS = tuple(prop.func for prop in _ORIGINALS)
_UNITS = (None, u.Mpc, u.Gyr)
_MODELS = (
    co.FlatLambdaCDM,
    co.LambdaCDM,
    co.FlatwCDM,
    co.wCDM,
    co.Flatw0waCDM,
    co.w0waCDM,
    co.Flatw0wzCDM,
    co.w0wzCDM,
    co.FlatwpwaCDM,
    co.wpwaCDM,
)
_BASE = co.FLRW
_C = const.c
_H0 = _BASE.H0
_UNIT = _H0.unit
_KERNEL = getattr(_native, "hubble_scales", None)
_ACTIVE = ContextVar("hubble_scales", default=None)
_ERRORS = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_BINDINGS = tuple(
    (owner, name, getattr(owner, name))
    for owner, names in (
        (u, ("Quantity", "Mpc", "km", "s", "Gyr")),
        (u.Quantity, ("to", "to_value", "__array_ufunc__", "_new_view", "__rtruediv__")),
        (u.UnitBase, ("to", "get_converter")),
        (np, ("float64", "asarray")),
    )
    for name in names
)


def standard_distance():
    """Recognize the descriptor installed here for the existing grid integration."""
    entries = _ACTIVE.get()
    return (
        entries is not None
        and threading.current_thread() is threading.main_thread()
        and co.FlatLambdaCDM.hubble_distance is entries["hubble_distance"]
        and HubbleParameter.hubble_distance is _ORIGINALS[1]
        and _ORIGINALS[1].func is _FUNCTIONS[1]
    )


def _eligible(model):
    cls = type(model)
    if not any(cls is item for item in _MODELS) or cls.H0 is not _H0:
        return None
    q = vars(model).get("H0")
    if (
        type(q) is not u.Quantity
        or q.unit is not _UNIT
        or q.shape != ()
        or q.dtype != np.float64
        or q.dtype.metadata is not None
        or q.flags.writeable
        or vars(q).keys() != {"_unit"}
        or getattr(_native, "hubble_scales", None) is not _KERNEL
        or const.c is not _C
        or _C.value != 299792458.0
        or np.geterr() != _ERRORS
        or np.geterrcall() is not None
        or np.getbufsize() != 8192
        or not _standard_redshift()
        or any(getattr(o, k, None) is not v for o, k, v in _BINDINGS)
        or _UNIT.scale != 1.0
        or _UNIT.powers != [1, -1, -1]
        or len(_UNIT.bases) != 3
        or _UNIT.bases[0] is not u.km
        or _UNIT.bases[1] is not u.Mpc
        or _UNIT.bases[2] is not u.s
    ):
        return None
    # h parses a string in the current unit registry.
    registry = u.get_current_unit_registry().registry
    if any(registry.get(k) is not getattr(u, k) for k in ("km", "s", "Mpc")):
        return None
    return _KERNEL(q.value.item())


def _descriptor(index, entries):
    name = _NAMES[index]
    unit = _UNITS[index]
    op = "cosmology.FLRW." + name
    original = _ORIGINALS[index]
    ready = None

    @wraps(_FUNCTIONS[index])
    def value(model):
        nonlocal ready
        if (
            _ACTIVE.get() is entries
            and threading.current_thread() is threading.main_thread()
            and vars(_BASE).get(name) is entries[name]
            and acceleration_enabled()
        ):
            if ready is not False and original.func is _FUNCTIONS[index]:
                scales = _eligible(model)
                if scales is not None:
                    v = np.float64(scales[index])
                    if ready is None:
                        actual = original.func(model)
                        ready = (
                            type(actual) is np.float64 and actual == v
                            if unit is None
                            else type(actual) is u.Quantity
                            and actual.unit is unit
                            and actual.value == v
                        )
                        record_dispatch(op, "astropy", "first access")
                        return actual
                    record_dispatch(op, "rust")
                    if unit is None:
                        return v
                    result = np.asarray(v).view(u.Quantity)
                    result._unit = unit
                    return result
            record_dispatch(op, "astropy", "reference")
        return original.func(model)

    prop = cached_property(value)
    prop.__set_name__(_BASE, name)
    return prop


@contextmanager
def scope():
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or _KERNEL is None
        or not acceleration_enabled()
        or astropy.__version__ != "7.2.4"
        or np.__version__ not in ("2.4.6", "2.5.5")
        or any(
            k in vars(_BASE)
            or getattr(_BASE, k, None) is not original
            or original.func is not function
            for k, original, function in zip(_NAMES, _ORIGINALS, _FUNCTIONS, strict=True)
        )
    ):
        yield
        return
    entries = {}
    token = _ACTIVE.set(entries)
    try:
        for index, k in enumerate(_NAMES):
            entries[k] = _descriptor(index, entries)
            setattr(_BASE, k, entries[k])
        yield
    finally:
        _ACTIVE.reset(token)
        for k, prop in entries.items():
            if vars(_BASE).get(k) is prop:
                delattr(_BASE, k)
