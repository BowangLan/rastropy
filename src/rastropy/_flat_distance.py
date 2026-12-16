"""Ordered distance integrals on unmodified flat, radiation-free cosmologies."""

import hashlib
import threading
from contextvars import ContextVar
from copy import deepcopy
from functools import wraps
from pathlib import Path
from types import FunctionType

import astropy
import numpy as np
import scipy
from astropy import units as u
from astropy.cosmology import FlatLambdaCDM
from astropy.cosmology._src.flrw import base, scalar_inv_efuncs
from astropy.cosmology._src.traits.hubble import HubbleParameter
from scipy.integrate import _quadpack, quad

from . import _native
from ._config import acceleration_enabled, record_dispatch
from ._hubble_scales import standard_distance

_KERNEL = _native.flat_distance_grid
_INV = scalar_inv_efuncs.flcdm_inv_efunc_norel
_ABS = base.FLRW.absorption_distance
_VECTOR = _ABS.__vectorized__
_QUAD_IMPL = _quadpack._qagse
_QUAD_DEFAULTS = quad.__defaults__
_INTEGRAND = base.FLRW._abs_distance_integrand_scalar
_HUBBLE = HubbleParameter.hubble_distance
_LINSPACE = np.linspace
_ABSORPTION = "cosmology.FlatLambdaCDM.absorption_distance"
_LENS = "lenstronomy.CosmoInterp.comoving_distance"


def _digest(module):
    try:
        return hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
    except (AttributeError, OSError, TypeError):
        return None


# The first-panel decision depends on SciPy's default tolerance and
# summation order. Unknown wheels keep their own quadrature implementation.
_SUPPORTED = (
    astropy.__version__ == "7.2.4"
    and np.__version__ in {"2.4.6", "2.5.5"}
    and _digest(scalar_inv_efuncs)
    == "8483a94dbc5cb8ace459c02efe620c3b0acc65d533a1b3f1b0b5bd026de88522"
    and (scipy.__version__, _digest(_quadpack))
    in {
        ("1.17.1", "f0d7d5e5f18f87fb68c9626c1ecc64194c24138f54b3b5729a7c88fd88a99c7b"),
        ("1.18.1", "df03afae0c0121e722aa8b41643fc17ecd4e6cdf667dc1526cff04bd1db81e67"),
    }
)


def _parameters(model, cls):
    if (
        type(model) is not cls
        or not _SUPPORTED
        or not acceleration_enabled()
        or _native.flat_distance_grid is not _KERNEL
        or scalar_inv_efuncs.flcdm_inv_efunc_norel is not _INV
        or scipy.integrate.quad is not quad
        or quad.__defaults__ is not _QUAD_DEFAULTS
        or _quadpack._qagse is not _QUAD_IMPL
        or np.geterr() != dict(divide="warn", over="warn", under="ignore", invalid="warn")
    ):
        return None
    state = vars(model)
    args = state.get("_inv_efunc_scalar_args")
    if (
        state.get("_inv_efunc_scalar") is not _INV
        or type(args) is not tuple
        or len(args) != 2
        or type(args[0]) is not float
        or type(args[1]) not in (float, np.float64)
    ):
        return None
    return args


def absorption(model, cls, args, kwargs):
    """Return None to route the complete call back to the original method."""
    if len(args) != 1 or kwargs:
        return None
    z = args[0]
    if (
        type(z) is not np.ndarray
        or z.ndim != 1
        or not 32 <= z.size <= 4_000_000
        or z.dtype not in (np.dtype("float64"), np.dtype("float32"))
        or z.dtype.metadata is not None
        or not z.flags.c_contiguous
        or not z.flags.aligned
        or (z.dtype == np.float32 and not np.isfinite(z).all())
        or base.quad is not quad
        or base.FLRW.absorption_distance is not _ABS
        or getattr(_ABS, "__vectorized__", None) is not _VECTOR
        or _VECTOR.pyfunc is not _ABS.__wrapped__
        or cls._abs_distance_integrand_scalar is not _INTEGRAND
        or "_abs_distance_integrand_scalar" in vars(model)
    ):
        return None
    parameters = _parameters(model, cls)
    if parameters is not None:
        result = _KERNEL(z.astype(np.float64, copy=False), *parameters)
        if result is not None:
            # Astropy's np.vectorize returns writable, NumPy-owned output.
            return result.copy()
    return None


def local_absorption(model, cls, args, kwargs):
    parent = super(cls, model)
    if type(model) is cls and FlatLambdaCDM.absorption_distance is _ABS:
        result = absorption(model, cls, args, kwargs)
        if result is not None:
            record_dispatch(_ABSORPTION, "rust")
            return result
    record_dispatch(_ABSORPTION, "astropy", "outside flat distance domain")
    return parent.absorption_distance(*args, **kwargs)


def _ordinary(function, module, name):
    if type(function) is not FunctionType:
        return False
    if name.endswith("_scalar"):
        if function.__code__ is not _ABS.__code__:
            return False
        function = getattr(function, "__wrapped__", None)
    return (
        type(function) is FunctionType
        and function.__globals__ is vars(module)
        and function.__code__.co_qualname == "CosmoInterp." + name
    )


class DistanceScope:
    """One temporary method, restricted to the entering main-thread context."""

    def __init__(self, lens=False):
        self.lens = lens
        self.active = self.restored = False
        self.token = None
        self.context = ContextVar("flat_distance_scope", default=None)
        self.hits = self.fallbacks = 0

    def snapshot(self):
        return dict(hits=self.hits, fallbacks=self.fallbacks, restored=self.restored)

    def _lens_bindings(self):
        from lenstronomy.Cosmo import _cosmo_interp_astropy_v5 as scalar
        from lenstronomy.Cosmo import cosmo_interp as outer
        from scipy.interpolate import interp1d

        self.owner = outer.CosmoInterp
        self.name = "_interpolate_comoving_distance"
        self.original = vars(self.owner).get(self.name)
        self.operation = _LENS
        self.scalar = scalar
        self.outer = outer
        self.inner = scalar.CosmoInterp
        self.interp = interp1d
        self.bindings = {
            k: vars(self.inner).get(k)
            for k in (
                "_integral_comoving_distance_z1z2",
                "_integral_comoving_distance_z1z2_scalar",
            )
        }
        self.admitted = (
            _digest(outer) == "28d43aeabad50dea00b258bafa6716e40b5638b611df1cbba05792653a7bd113"
            and _digest(scalar)
            == "f53a7e36bf597b0103fd80182d52dd325a527504e9622da80e1f02cd1145d036"
            and type(self.original) is FunctionType
            and self.original.__globals__ is vars(outer)
            and self.original.__code__.co_qualname == "CosmoInterp." + self.name
            and all(_ordinary(v, scalar, k) for k, v in self.bindings.items())
        )

    def _grid(self, args, kwargs):
        if len(args) != 1 or kwargs.keys() != {"z_start", "z_stop", "num_interp"}:
            return None
        obj = args[0]
        a, b, n = kwargs["z_start"], kwargs["z_stop"], kwargs["num_interp"]
        if (
            not self.admitted
            or type(obj) is not self.owner
            or type(a) is not int
            or a != 0
            or type(b) not in (float, int, np.float64)
            or not 0 < b <= 12
            or type(n) is not int
            or not 16 <= n < 4_000_000
            or not 1e-9 <= float(b) / n <= 0.25
            or self.outer.np is not np
            or np.linspace is not _LINSPACE
            or self.outer.interp1d is not self.interp
            or self.outer.copy.deepcopy is not deepcopy
            or self.scalar.quad is not quad
            or self.scalar.CosmoInterp is not self.inner
            or (FlatLambdaCDM.hubble_distance is not _HUBBLE and not standard_distance())
            or any(vars(self.inner).get(k) is not v for k, v in self.bindings.items())
        ):
            return None
        helper = vars(obj).get("_comoving_interp")
        model = vars(obj).get("_cosmo")
        if (
            type(helper) is not self.inner
            or vars(helper).keys() != {"_cosmo"}
            or vars(helper)["_cosmo"] is not model
        ):
            return None
        parameters = _parameters(model, FlatLambdaCDM)
        if parameters is None:
            return None
        # The constructor has already accessed this cached property.
        dh = vars(model).get("hubble_distance")
        if (
            type(dh) is not u.Quantity
            or dh.shape
            or dh.dtype != np.float64
            or dh.unit is not u.Mpc
        ):
            return None
        steps = _LINSPACE(start=a, stop=b, num=n + 1)
        values = _KERNEL(steps, *parameters, dh.value.item())
        if values is None:
            return None
        return self.interp(steps, values, assume_sorted=True)

    def __enter__(self):
        if threading.current_thread() is not threading.main_thread() or self.token is not None:
            raise RuntimeError("Distance scope requires a fresh instance on the main thread")
        if self.lens:
            self._lens_bindings()
        else:
            self.owner = FlatLambdaCDM
            self.name = "absorption_distance"
            self.operation = _ABSORPTION
            self.original = _ABS
        owner, name, original = self.owner, self.name, self.original
        if (
            (not self.lens and name in vars(owner))
            or getattr(owner, name, None) is not original
            or type(original) is not FunctionType
            or getattr(original, "_rastropy_distance", False)
        ):
            raise RuntimeError("Distance method already in use or replaced")

        @wraps(original)
        def method(*args, **kwargs):
            if (
                self.active
                and self.context.get() is self
                and threading.current_thread() is threading.main_thread()
                and vars(owner).get(name) is method
            ):
                if self.lens:
                    result = self._grid(args, kwargs)
                elif args and type(args[0]) is owner:
                    result = absorption(args[0], owner, args[1:], kwargs)
                else:
                    result = None
                if result is not None:
                    self.hits += 1
                    record_dispatch(self.operation, "rust")
                    return result
                self.fallbacks += 1
                record_dispatch(self.operation, "astropy", "outside flat distance domain")
            return original(*args, **kwargs)

        method._rastropy_distance = True
        self.binding = method
        setattr(owner, name, method)
        self.token = self.context.set(self)
        self.active = True
        return self

    def __exit__(self, kind, value, traceback):
        if not self.active or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Inactive or foreign distance scope")
        self.context.reset(self.token)
        self.active = False
        if vars(self.owner).get(self.name) is self.binding:
            if self.lens:
                setattr(self.owner, self.name, self.original)
            else:
                delattr(self.owner, self.name)
            self.restored = True
        elif kind is None:
            raise RuntimeError("Distance binding replaced during scope")
        return False
