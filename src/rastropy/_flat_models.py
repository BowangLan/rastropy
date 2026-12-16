"""Scoped construction of the standard two-parameter, radiation-free flat model."""

import threading
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from inspect import getattr_static

import astropy
import numpy as np
from astropy import units as u
from astropy.cosmology import Cosmology
from astropy.cosmology import FlatLambdaCDM as Model
from astropy.cosmology._src.flrw import base, lambdacdm, scalar_inv_efuncs
from astropy.cosmology._src.parameter.core import Parameter

from . import _native
from ._config import acceleration_enabled, record_dispatch
from ._density import _standard_redshift

_ACTIVE = ContextVar("flat_models", default=None)
_OPERATION = "cosmology.FlatLambdaCDM.__init__"
_ORIGINAL = Model.__init__
_KERNEL = getattr(_native, "flat_model_terms", None)
_HUBBLE = Model.H0.unit
_CMB = Model.Tcmb0.default
_GRAVITY = base.const.G
_INV = scalar_inv_efuncs.flcdm_inv_efunc_norel
_CGS = u.cgs
_FIELDS = ("H0", "Om0", "Tcmb0", "Neff", "m_nu", "Ob0", "Ode0")
_PARAMETERS = tuple(
    (k, field, field.fvalidate, field.default, field.unit)
    for k in _FIELDS
    for field in (getattr(Model, k),)
)
_META = getattr_static(Model, "meta")
_NAME = getattr_static(Model, "name")
_BINDINGS = tuple(
    (owner, name, getattr(owner, name))
    for owner, names in (
        (Model, ("__post_init__", "_optimize_flat_norad", "Ok0", "Ogamma0", "Onu0")),
        (base.FlatFLRWMixin, ("__post_init__",)),
        (lambdacdm.LambdaCDM, ("__post_init__",)),
        (base.FLRW, ("__post_init__", "critical_density0")),
        (base, ("NeutrinoInfo",)),
        (Cosmology, ("__post_init__",)),
        (type(_META), ("__set__",)),
        (type(_NAME), ("__set__",)),
        (Parameter, ("__set__", "validate")),
        (u.UnitBase, ("cgs", "to_system")),
        (u.Quantity, ("__array_ufunc__", "_new_view", "cgs", "__pow__", "copy")),
        (u, ("Quantity", "CompositeUnit", "g", "cm", "K")),
        (np, ("array", "asarray", "float64")),
    )
    for name in names
)
_DEFAULT_ERRORS = dict(divide="warn", over="warn", under="ignore", invalid="warn")


def _supported():
    if (
        _KERNEL is None
        or getattr(_native, "flat_model_terms", None) is not _KERNEL
        or astropy.__version__ != "7.2.4"
        or np.__version__ not in ("2.4.6", "2.5.5")
        or np.geterr() != _DEFAULT_ERRORS
        or np.geterrcall() is not None
        or np.getbufsize() != 8192
        or u.cgs is not _CGS
        or base.const.G is not _GRAVITY
        or _GRAVITY.value != 6.67430e-11
        or scalar_inv_efuncs.flcdm_inv_efunc_norel is not _INV
        or Model.critical_density0 is not base.FLRW.critical_density0
        or "name" in vars(Model)
        or "meta" in vars(Model)
        or vars(Cosmology).get("name") is not _NAME
        or vars(Cosmology).get("meta") is not _META
        or _META._default_factory is not OrderedDict
        or base.pi != 3.141592653589793
        or not _standard_redshift()
        or any(getattr(owner, k, None) is not value for owner, k, value in _BINDINGS)
    ):
        return False
    for k, field, validate, default, unit in _PARAMETERS:
        if (
            getattr(Model, k, None) is not field
            or field.fvalidate is not validate
            or field.default is not default
            or field.unit is not unit
        ):
            return False
    return (
        type(_CMB) is u.Quantity
        and _CMB.unit is u.K
        and _CMB.shape == ()
        and _CMB.dtype == np.float64
        and vars(_CMB).keys() == {"_unit"}
        and np.ndarray.tobytes(_CMB) == bytes(8)
        and Model.Neff.default == 3.04
        and Model.Ob0.default == 0.0
        and not Model.H0.equivalencies
        and not Model.Tcmb0.equivalencies
        and _HUBBLE.scale == 1.0
        and _HUBBLE.powers == [1, -1, -1]
        and len(_HUBBLE.bases) == 3
        and _HUBBLE.bases[0] is u.km
        and _HUBBLE.bases[1] is u.Mpc
        and _HUBBLE.bases[2] is u.s
    )


def _arguments(args, kwargs):
    # Only the two required parameters, both supplied exactly once. Passing
    # explicit optional defaults still goes through Astropy validation.
    if any(type(k) is not str for k in kwargs):
        return None
    if len(args) == 3 and not kwargs:
        _, h, om = args
    elif len(args) == 2 and kwargs.keys() == {"Om0"}:
        h, om = args[1], kwargs["Om0"]
    elif len(args) == 1 and kwargs.keys() == {"H0", "Om0"}:
        h, om = kwargs["H0"], kwargs["Om0"]
    else:
        return None
    for v in (h, om):
        if type(v) is int:
            if v.bit_length() > 8:
                return None
        elif type(v) is not float and type(v) is not np.float64:
            return None
    return float(h), float(om)


def _quantity(value, unit):
    q = np.asarray(value).view(u.Quantity)
    q._unit = unit
    return q


def _populate(model, h, matter, rho, dark):
    # Build every mutable object anew. Match the insertion order of the
    # dataclass, FLRW.__post_init__, and the lazily evaluated properties.
    hubble = _quantity(h, _HUBBLE)
    hubble.setflags(write=False)
    temperature = _CMB.copy()
    temperature.setflags(write=False)
    density_unit = u.CompositeUnit(1.0, [u.g, u.cm], [1, -3])
    density = _quantity(rho, density_unit)
    ode = np.float64(dark)
    vars(model).update(
        _name=None,
        _meta=OrderedDict(),
        H0=hubble,
        Om0=matter,
        Tcmb0=temperature,
        Neff=Model.Neff.default,
        m_nu=None,
        Ob0=Model.Ob0.default,
        Ode0=ode,
        _nu_info=base.NeutrinoInfo(0, None, False, 0, 0, None, None),
        _inv_efunc_scalar=_INV,
        _inv_efunc_scalar_args=(matter, ode),
        critical_density0=density,
        Ogamma0=np.float64(0.0),
        Onu0=np.float64(0.0),
        Ok0=0.0,
    )
    # Astropy selects different distance and age methods at Om0=0 and 1.
    model._optimize_flat_norad()


def _matches(model, rho, dark):
    unit = model.critical_density0.unit
    return (
        model.H0.unit is _HUBBLE
        and model.critical_density0.value == rho
        and type(unit) is u.CompositeUnit
        and unit.scale == 1.0
        and len(unit.bases) == 2
        and unit.bases[0] is u.g
        and unit.bases[1] is u.cm
        and unit.powers == [1, -3]
        and model.Ode0 == dark
        and model._inv_efunc_scalar is _INV
    )


@contextmanager
def scope():
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or not acceleration_enabled()
        or Model.__init__ is not _ORIGINAL
        or getattr(_ORIGINAL, "__module__", None) != lambdacdm.__name__
        or getattr_static(Model, "meta") is not _META
        or getattr_static(Model, "name") is not _NAME
        or not _supported()
    ):
        yield
        return
    owner = object()
    namespace = vars(_CGS).copy()
    bases = frozenset(map(id, _CGS.bases))
    ready = None

    @wraps(_ORIGINAL)
    def initialize(*args, **kwargs):
        nonlocal ready
        if (
            _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and Model.__init__ is initialize
            and acceleration_enabled()
        ):
            if args and type(args[0]) is Model and not vars(args[0]) and ready is not False:
                params = _arguments(args, kwargs)
                if params is not None and _supported():
                    h, matter = params
                    terms = _KERNEL(h, matter, vars(_CGS), namespace)
                    if terms is not None and frozenset(map(id, _CGS.bases)) == bases:
                        if ready is None:
                            _ORIGINAL(*args, **kwargs)
                            ready = _matches(args[0], *terms)
                            record_dispatch(_OPERATION, "astropy", "first model")
                            return
                        _populate(args[0], h, matter, *terms)
                        record_dispatch(_OPERATION, "rust", "flat model")
                        return
            record_dispatch(_OPERATION, "astropy", "reference")
        return _ORIGINAL(*args, **kwargs)

    token = _ACTIVE.set(owner)
    try:
        Model.__init__ = initialize
        yield
    finally:
        _ACTIVE.reset(token)
        if vars(Model).get("__init__") is initialize:
            Model.__init__ = _ORIGINAL
