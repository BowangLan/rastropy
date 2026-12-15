"""Reuse the CGS unit search for ordinary FlatLambdaCDM critical densities."""

import threading
from contextvars import ContextVar
from functools import cached_property, wraps
from types import FunctionType

import astropy
import astropy.units as u
import numpy as np
from astropy.cosmology import FlatLambdaCDM
from astropy.cosmology import units as cu
from astropy.cosmology._src.flrw import base
from astropy.units.core import _normalize_equivalencies

from ._config import acceleration_enabled, record_dispatch

_NAME = "critical_density0"
_OPERATION = "cosmology.original.FlatLambdaCDM.critical_density0"
_REFERENCE = base.FLRW.critical_density0
_CGS = u.cgs
_GRAVITY = base.const.G
_HUBBLE_UNIT = FlatLambdaCDM.H0.unit
_UNIT_CGS = u.UnitBase.cgs
_QUANTITY_CGS = u.Quantity.cgs
_IDENTITY = _normalize_equivalencies(cu.dimensionless_redshift())[0][2].__code__
_CURRENT = ContextVar("rastropy_density_scope", default=None)
_LOCAL = threading.local()


def _standard_redshift():
    equivalencies = u.get_current_unit_registry().equivalencies
    if len(equivalencies) != 1:
        return False
    src, dst, forward, backward = equivalencies[0]
    return (
        src is cu.redshift
        and dst is None
        and type(forward) is FunctionType
        and forward is backward
        and forward.__code__ is _IDENTITY
    )


def _eligible(model):
    if not (
        astropy.__version__ == "7.2.4"
        and acceleration_enabled()
        and base.FLRW.critical_density0 is _REFERENCE
        and u.UnitBase.cgs is _UNIT_CGS
        and u.Quantity.cgs is _QUANTITY_CGS
        and base.const.G is _GRAVITY
        and u.cgs is _CGS
        and _standard_redshift()
    ):
        return False
    h = model.H0
    return (
        type(h) is u.Quantity
        and h.unit is _HUBBLE_UNIT
        and h.shape == ()
        and h.dtype == np.float64
        and 1.0 <= h.value.item() <= 200.0
    )


class _Conversion:
    """One Astropy-selected scaled unit. No model, quantity or numerical result."""

    def __init__(self):
        self.unit = None
        self.searches = self.hits = self.fallbacks = 0

    def _unchanged(self):
        # UnitBase.to_system(cgs) uses both the module's values and its base set.
        namespace = vars(_CGS)
        return (
            len(namespace) == len(self.namespace)
            and all(namespace.get(k) is v for k, v in self.namespace.items())
            and frozenset(map(id, _CGS.bases)) == self.bases
        )

    def calculate(self, model, *, scoped=False):
        # Keep the order, constants and Quantity arithmetic of FLRW.critical_density0.
        q = 3 * model.H0**2 / (8 * base.pi * base.const.G)
        if self.unit is None:
            self.namespace = vars(_CGS).copy()
            self.bases = frozenset(map(id, _CGS.bases))
            self.unit = q.unit.cgs
            self.searches += 1
            if scoped:
                record_dispatch(_OPERATION, "astropy", "CGS unit search")
        elif self._unchanged():
            self.hits += 1
            if scoped:
                record_dispatch(_OPERATION, "cache", "CGS unit reuse")
        else:
            self.fallbacks += 1
            if scoped:
                record_dispatch(_OPERATION, "astropy", "CGS namespace changed")
            return q.cgs
        # As in Quantity.cgs, division constructs a fresh output unit. Nothing
        # returned to a caller aliases the stored composite or its lists.
        unit = self.unit
        return q._new_view(q.value * unit.scale, unit / unit.scale)


def local_density(model, cls):
    if (
        type(model) is not cls
        or FlatLambdaCDM.critical_density0 is not _REFERENCE
        or not _eligible(model)
    ):
        return super(cls, model).critical_density0
    if not hasattr(_LOCAL, "conversion"):
        _LOCAL.conversion = _Conversion()
    return _LOCAL.conversion.calculate(model)


class DensityScope:
    """Temporarily shadow one inherited cached property on the original class."""

    def __init__(self):
        self.conversion = _Conversion()
        self.active = self.restored = False
        self.token = None

    def __enter__(self):
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Density scope requires the main thread")
        if self.token is not None or _NAME in vars(FlatLambdaCDM):
            raise RuntimeError("Density binding already in use")
        if (
            FlatLambdaCDM.critical_density0 is not _REFERENCE
            or type(_REFERENCE) is not cached_property
        ):
            raise RuntimeError("Unexpected inherited critical_density0")

        @cached_property
        @wraps(_REFERENCE.func)
        def density(model):
            if (
                type(model) is FlatLambdaCDM
                and self.active
                and _CURRENT.get() is self
                and threading.current_thread() is threading.main_thread()
                and _eligible(model)
            ):
                return self.conversion.calculate(model, scoped=True)
            self.conversion.fallbacks += 1
            record_dispatch(_OPERATION, "astropy", "outside density scope or domain")
            return super(FlatLambdaCDM, model).critical_density0

        density.__set_name__(FlatLambdaCDM, _NAME)
        self.binding = density
        setattr(FlatLambdaCDM, _NAME, density)
        self.token = _CURRENT.set(self)
        self.active = True
        return self

    def __exit__(self, kind, value, traceback):
        if not self.active or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Inactive or foreign density scope")
        _CURRENT.reset(self.token)
        self.active = False
        if vars(FlatLambdaCDM).get(_NAME) is self.binding:
            delattr(FlatLambdaCDM, _NAME)
            self.restored = True
        elif kind is None:
            raise RuntimeError("Density binding replaced during scope")
        return False

    def snapshot(self):
        return {
            "searches": self.conversion.searches,
            "hits": self.conversion.hits,
            "fallbacks": self.conversion.fallbacks,
            "active": self.active,
            "restored": self.restored,
        }
