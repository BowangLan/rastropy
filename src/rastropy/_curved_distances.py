"""Guard the scalar quadrature loops used by the original LambdaCDM class."""

import sys
import threading
import weakref
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache, wraps
from types import BuiltinFunctionType, FunctionType, SimpleNamespace

import astropy
import numpy as np
import scipy
from astropy import cosmology as co
from astropy import units as u
from astropy.cosmology._src import utils
from astropy.cosmology._src.flrw import base, lambdacdm
from astropy.cosmology._src.flrw import scalar_inv_efuncs as inv
from astropy.table import Column
from scipy.integrate import _quadpack_py as qp

from . import _flat_distance as flat
from . import _native
from ._config import acceleration_enabled, record_dispatch

_CLASS = co.LambdaCDM
_PARENT = base.FLRW
_NAMES = (
    "_integral_comoving_distance_z1z2_scalar",
    "_integral_lookback_time",
    "absorption_distance",
)
_LABELS = tuple(
    f"cosmology.LambdaCDM.{k}"
    for k in ("comoving_distance", "lookback_time", "absorption_distance")
)
_ORIGINALS = tuple(vars(_PARENT)[name] for name in _NAMES)
_VECTORS = tuple(getattr(fn, "__vectorized__", None) for fn in _ORIGINALS)
_BODIES = tuple(getattr(fn, "__wrapped__", None) for fn in _ORIGINALS)
_INTEGRANDS = ("_lookback_time_integrand_scalar", "_abs_distance_integrand_scalar")
_SCALARS = tuple(getattr(_PARENT, name) for name in _INTEGRANDS)
_NO_RAD = inv.lcdm_inv_efunc_norel
_MASSLESS = inv.lcdm_inv_efunc_nomnu
_NATIVE = getattr(_native, "curved_integral_grid", None)
_REDSHIFT = utils.cu.redshift
_TO_VALUE = u.Quantity.to_value
_ACTIVE = ContextVar("rastropy_curved_distances", default=None)
_MAX_SIZE = 8_000_000
_QUAD = qp.quad
_DEFAULTS = _QUAD.__defaults__ if type(_QUAD) is FunctionType else None
_SUB = qp._quad
_ENGINE = qp._quadpack._qagse
_BINDINGS = tuple(
    (module, key, getattr(module, key))
    for module, names in (
        (np, ("asarray", "isfinite", "vectorize", "empty_like", "copyto")),
        (np.vectorize, ("__call__", "_get_ufunc_and_otypes", "_vectorize_call")),
        (co, ("LambdaCDM",)),
        (utils, ("Quantity", "cu")),
        (utils.cu, ("redshift",)),
        (u, ("Quantity",)),
        (u.Quantity, ("to_value", "unit", "view")),
        (base, ("FLRW", "quad")),
        (lambdacdm, ("LambdaCDM", "scalar_inv_efuncs")),
        (inv, ("lcdm_inv_efunc_norel", "lcdm_inv_efunc_nomnu")),
        (qp, ("quad", "_quad", "_quadpack")),
        (qp._quadpack, ("_qagse",)),
        (scipy.integrate, ("quad",)),
        (_native, ("short_stack_fp_supported",)),
    )
    for key in names
)


def _sources():
    return all(
        flat._digest(mod) == h
        for mod, h in (
            (base, "cefdc53f2c15cbe416ac4de4bafd06580da545f9df1ac8aece075021f5d811dd"),
            (lambdacdm, "7817d7454d084c76d4ec5c482ac60a295012b8e18ab49cab518047b58b4fe0de"),
            (utils, "e16a0785da38a3528551c8363826974d3dd0ae8e458f63263511683dd17518bb"),
            (u.quantity, "a5b0a0803597c68f3f048deec51db5a07a134739f50baf8e6d228bb62bce3597"),
            (qp, "c59e4133f23ef272e488204c217caf36a38b5921fe0ffeeb2a8f1b804f5ba0d9"),
        )
    )


def _usual(fn, mod, name, *, vector=False):
    # A user wrapper can carry the original module and qualified name.
    owner = utils if vector else mod
    body = "vectorize_redshift_method.<locals>.wrapper" if vector else name
    return (
        type(fn) is FunctionType
        and fn.__module__ == mod.__name__
        and fn.__qualname__ == name
        and fn.__globals__ is vars(owner)
        and fn.__code__.co_qualname == body
        and fn.__code__.co_filename == owner.__file__
    )


_CODES = tuple(
    (fn, getattr(fn, "__code__", None))
    for fn in (*_ORIGINALS, *_BODIES, *_SCALARS, _QUAD, _SUB, _TO_VALUE)
)


_SUPPORTED = (
    sys.implementation.name == "cpython"
    and sys.version_info[:2] == (3, 12)
    and sys.byteorder == "little"
    and astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and scipy.__version__ == "1.18.1"
    and flat._SUPPORTED
    and _sources()
    and type(_NATIVE) is BuiltinFunctionType
    and _NATIVE.__self__ is _native
    and _NATIVE.__name__ == "curved_integral_grid"
    and _CLASS is lambdacdm.LambdaCDM
    and _usual(_QUAD, qp, "quad")
    and _usual(_SUB, qp, "_quad")
    and u.Quantity is utils.Quantity
    and _usual(_TO_VALUE, u.quantity, "Quantity.to_value")
    and _DEFAULTS == ((), 0, 1.49e-8, 1.49e-8, 50, None, None, None, None, 50, 50, False)
    and type(_ENGINE) is BuiltinFunctionType
    and _ENGINE.__name__ == "_qagse"
    and _ENGINE.__self__ is qp._quadpack
    and base.quad is scipy.integrate.quad is _QUAD
    and all(
        _usual(fn, base, "FLRW." + name, vector=methods is _ORIGINALS)
        for methods, names in ((_ORIGINALS, _NAMES), (_BODIES, _NAMES), (_SCALARS, _INTEGRANDS))
        for fn, name in zip(methods, names, strict=True)
    )
    and all(
        fn.__module__ == inv.__name__
        and fn.__name__ == name
        and type(fn).__name__ == "cython_function_or_method"
        for fn, name in (
            (_NO_RAD, "lcdm_inv_efunc_norel"),
            (_MASSLESS, "lcdm_inv_efunc_nomnu"),
        )
    )
)


def _vector_ready(i):
    v = _VECTORS[i]
    f = _ORIGINALS[i]
    return (
        getattr(_PARENT, _NAMES[i], None) is f
        and getattr(f, "__wrapped__", None) is _BODIES[i]
        and getattr(f, "__vectorized__", None) is v
        and type(v) is np.vectorize
        and v.pyfunc is _BODIES[i]
        and v.cache is False
        and v.otypes is None
        and v.signature is None
        and type(v.excluded) is set
        and not v.excluded
    )


def _live():
    return (
        acceleration_enabled()
        and threading.current_thread() is threading.main_thread()
        and getattr(_native, "curved_integral_grid", None) is _NATIVE
        and _QUAD.__defaults__ is _DEFAULTS
        and all(fn.__code__ is code for fn, code in _CODES)
        and all(getattr(mod, name, None) is original for mod, name, original in _BINDINGS)
        and all(_vector_ready(i) for i in range(3))
        and all(getattr(_CLASS, k, None) is f for k, f in zip(_INTEGRANDS, _SCALARS, strict=True))
        and np.geterr() == dict(divide="warn", over="warn", under="ignore", invalid="warn")
        and np.geterrcall() is None
        and np.getbufsize() == 8192
        and _native.short_stack_fp_supported()
    )


def _parameters(obj):
    fields = vars(obj)
    if any(name in fields for name in (*_NAMES, *_INTEGRANDS)):
        return None
    fn = fields.get("_inv_efunc_scalar")
    args = fields.get("_inv_efunc_scalar_args")
    if type(args) is not tuple:
        return None
    if fn is _NO_RAD and len(args) == 3:
        args = (*args, 0.0)
    elif fn is not _MASSLESS or len(args) != 4:
        return None
    if all(type(arg) in (float, np.float64) for arg in args):
        return args
    return None


@cache
def _calibrated():
    # Exercise both Cython callbacks and one bisection without creating
    # extra cosmology instances or populating a caller's cached properties.
    z = np.array([k * 0.09375 for k in range(65)], dtype=np.float64)
    for callback, args in (
        (_NO_RAD, (0.3, 0.65, 0.05)),
        (_MASSLESS, (0.3, 0.65, 0.04992, 8.0e-5)),
    ):
        obj = SimpleNamespace(_inv_efunc_scalar=callback, _inv_efunc_scalar_args=args)
        for name, integrand in zip(_INTEGRANDS, _SCALARS, strict=True):
            setattr(obj, name, integrand.__get__(obj))
        params = (*args, 0.0) if callback is _NO_RAD else args
        for index, original in enumerate(_ORIGINALS):
            sample = original(obj, 0.0, z) if index == 0 else original(obj, z)
            native = _NATIVE(z, *params, index)
            if native is None or sample.tobytes() != native.tobytes():
                return False
    return True


def _batch(i, owner, args):
    # Astropy passes 0.0 from comoving_distance and 0 from the transverse path.
    if i == 0 and ((type(args[1]) is not float and type(args[1]) is not int) or args[1] != 0):
        return None
    z = args[-1]
    column = None
    if type(z) is Column:
        from ._cosmology_scope import _column_array

        if not _column_array(z):
            return None
        column = z
        z = np.asarray(z)
    elif type(z) is u.Quantity:
        # Unit identity makes this the same view-only conversion performed
        # by vectorize_redshift_method, with no user equivalencies involved.
        attrs = vars(z)
        if (
            len(attrs) != 1
            or type(next(iter(attrs))) is not str
            or attrs.get("_unit") is not _REDSHIFT
        ):
            return None
        z = _TO_VALUE(z, _REDSHIFT)
    if (
        type(z) is not np.ndarray
        or z.ndim != 1
        or not 32 <= z.size <= _MAX_SIZE
        or z.dtype.type not in (np.float64, np.float32)
        or z.dtype.metadata is not None
        or not z.flags.c_contiguous
        or not z.flags.aligned
        or (z.dtype.itemsize == 4 and not np.isfinite(z).all())
    ):
        return None
    params = _parameters(owner)
    if params is None or not _calibrated():
        return None
    result = _NATIVE(z.astype(np.float64, copy=False), *params, i)
    # Restore np.vectorize's independently owned, writable result.
    if result is None:
        return None
    if column is None:
        return result.copy()
    out = np.empty_like(column, dtype=np.float64)
    np.copyto(out, result)
    return out


def _wrapper(i, token):
    name, original = _NAMES[i], _ORIGINALS[i]
    arity = 3 if i == 0 else 2

    @wraps(original)
    def invoke(*args, **kwargs):
        if (
            len(args) == arity
            and not kwargs
            and type(args[0]) is _CLASS
            and _ACTIVE.get() is token
            and vars(_CLASS).get(name) is current()
            and _live()
        ):
            value = _batch(i, args[0], args)
            if value is not None:
                record_dispatch(_LABELS[i], "rust", "ordered quadrature")
                return value
            record_dispatch(_LABELS[i], "astropy", "outside fast domain")
        return original(*args, **kwargs)

    current = weakref.ref(invoke)
    return invoke


@contextmanager
def scope():
    """Batch eligible LambdaCDM scalar integrals during a synchronous call."""
    if (
        not _SUPPORTED
        or _ACTIVE.get() is not None
        or any(key in vars(_CLASS) for key in _NAMES)
        or not _live()
    ):
        yield
        return
    owner = object()
    installed = {}
    token = _ACTIVE.set(owner)
    try:
        for i, name in enumerate(_NAMES):
            wrapper = installed[name] = _wrapper(i, owner)
            setattr(_CLASS, name, wrapper)
        yield
    finally:
        for name, wrapper in installed.items():
            if vars(_CLASS).get(name) is wrapper:
                delattr(_CLASS, name)
        _ACTIVE.reset(token)
