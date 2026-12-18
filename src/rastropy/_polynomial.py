"""Scoped evaluation and fitting of Astropy's one-dimensional polynomials."""

import sys
import threading
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.modeling.core import Model
from astropy.modeling.fitting import _NonLinearLSQFitter as _Fitter
from astropy.modeling.polynomial import (
    Chebyshev1D,
    Hermite1D,
    Legendre1D,
    Polynomial1D,
    PolynomialModel,
)

from . import _native
from ._config import acceleration_enabled, record_dispatch
from ._table_scope import _canonical

_NAME = "_wrap_deriv"
_SLOT = vars(_Fitter)[_NAME]
_CLASSES = (Chebyshev1D, Polynomial1D, Legendre1D, Hermite1D)
_KERNEL = _native.polynomial_jacobian
_VALUES = _native.polynomial_values
_BASIS = _native.polynomial_basis
_FP = _native.short_stack_fp_supported
_ROUND = _native.ephemeris_rounding_nearest
_CONTEXT = ContextVar("rastropy_polynomial_fit", default=None)
_ERRORS = dict(divide="warn", over="warn", under="ignore", invalid="warn")


def _methods():
    """Compare the initial live Python functions with installed Astropy sources."""
    sources = {}
    props = {
        "degree": PolynomialModel.degree,
        "sync_constraints": Model.sync_constraints,
        "has_fixed": Model.has_fixed,
        "has_tied": Model.has_tied,
    }
    if type(_SLOT) is not staticmethod:
        return None
    original = _SLOT.__func__
    if original.__qualname__ != "_NonLinearLSQFitter._wrap_deriv":
        return None
    try:
        _canonical(original, sources)
        for prop in props.values():
            _canonical(prop, sources)
        derivatives = []
        for cls in _CLASSES:
            fn = cls.fit_deriv
            if fn.__qualname__ != f"{cls.__name__}.fit_deriv":
                return None
            _canonical(fn, sources)
            derivatives.append((fn, fn.__code__))
    except (RuntimeError, AttributeError, OSError):
        return None
    checks = tuple((name, prop, prop.fget.__code__) for name, prop in props.items())
    return original, original.__code__, original.__defaults__, checks, tuple(derivatives)


_METHODS = _methods()


def _series():
    sources = {}
    entries = []
    try:
        for cls in _CLASSES:
            name = "horner" if cls is Polynomial1D else "clenshaw"
            slot = vars(cls)[name]
            if type(slot) is not staticmethod:
                return None
            fn = slot.__func__
            if fn.__qualname__ != f"{cls.__name__}.{name}":
                return None
            _canonical(fn, sources)
            entries.append((name, slot, fn.__code__))
    except (KeyError, RuntimeError, AttributeError, OSError):
        return None
    return tuple(entries)


_SERIES = _series()


def _array(a, n):
    return (
        type(a) is np.ndarray
        and a.shape == (n,)
        and a.dtype == np.float64
        and a.dtype.metadata is None
        and a.flags.aligned
        and a.flags.c_contiguous
    )


def _matrix(scope, params, model, weights, x, y):
    cls = type(model)
    for kind, known in enumerate(_CLASSES):
        if cls is known:
            break
    else:
        return None
    original, code, defaults, properties, derivatives = _METHODS
    fn, derivative_code = derivatives[kind]
    if (
        original.__code__ is not code
        or original.__defaults__ is not defaults
        or cls.fit_deriv is not scope.descriptors.get((cls, "fit_deriv"), fn)
        or fn.__code__ is not derivative_code
        or "fit_deriv" in vars(model)
        or any(getattr(cls, k) is not p or p.fget.__code__ is not c for k, p, c in properties)
    ):
        return None
    state = vars(model)
    degree = state.get("_degree")
    cache = state.get("_constraints_cache")
    # The public fitter has already synchronized the constraints. Do not
    # create a missing cache, evaluate arbitrary ties or call setters here.
    if (
        type(degree) is not int
        or not 1 <= degree <= 16
        or state.get("_sync_constraints") is not False
        or type(cache) is not dict
        or cache.get("has_fixed") is not False
        or cache.get("has_tied") is not False
        or type(state.get("_n_models")) is not int
        or state["_n_models"] != 1
        or not _array(params, degree + 1)
        or type(x) is not np.ndarray
        or not 256 <= x.size <= (1 << 25) // (degree + 1)
        or not _array(x, x.size)
        or not _array(y, x.size)
        or (weights is not None and not _array(weights, x.size))
    ):
        return None
    result = _KERNEL(x, kind, degree, weights)
    if result is not None and weights is not None:
        return result.T
    return result


def _coefficients(values):
    # The first Clenshaw subtraction can occur between two scalar
    # coefficients, before broadcasting over x. Keep mixed types in NumPy.
    if type(values) is not tuple or not 2 <= len(values) <= 17:
        return None
    cls = type(values[0])
    if (cls is float or cls is np.float64) and all(type(v) is cls for v in values):
        return values
    if cls is np.ndarray and all(_array(v, 1) for v in values):
        return tuple(v[0] for v in values)
    return None


class PolynomialFitScope:
    def __init__(self, *, models=False):
        self.models = models
        self.descriptors = {}
        self._originals = {}
        self.active = self.restored = self.used = False
        self.matrices = self.weighted = self.fallbacks = 0
        self.evaluations = self.bases = 0

    def _eligible(self, x):
        return (
            self.active
            and _CONTEXT.get() is self
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
            and astropy.__version__ == "7.2.4"
            and np.__version__ == "2.5.5"
            and _native.short_stack_fp_supported is _FP
            and _FP()
            and np.geterr() == _ERRORS
            and np.geterrcall() is None
            and sys.gettrace() is None
            and sys.getprofile() is None
            and type(x) is np.ndarray
            and 256 <= x.size <= 1 << 25
            and _array(x, x.size)
        )

    def _bind_model(self, kind, cls):
        name, slot, code = _SERIES[kind]
        original = slot.__func__
        deriv, deriv_code = _METHODS[-1][kind]
        _, degree_prop, degree_code = _METHODS[3][0]
        if vars(cls).get(name) is not slot or vars(cls).get("fit_deriv") is not deriv:
            return

        @wraps(original)
        def value(*args, **kwargs):
            if (
                len(args) == 2
                and not kwargs
                and self._eligible(args[0])
                and vars(cls).get(name) is binding
                and original.__code__ is code
                and _native.polynomial_values is _VALUES
            ):
                coeffs = _coefficients(args[1])
                if coeffs is not None:
                    out = _VALUES(args[0], kind, coeffs)
                    if out is not None:
                        self.evaluations += 1
                        record_dispatch("modeling.polynomial_fit", "rust", "polynomial values")
                        return out
            return original(*args, **kwargs)

        @wraps(deriv)
        def basis(*args, **kwargs):
            if (
                len(args) >= 2
                and not kwargs
                and type(args[0]) is cls
                and self._eligible(args[1])
                and vars(cls).get("fit_deriv") is basis
                and deriv.__code__ is deriv_code
                and cls.degree is degree_prop
                and degree_prop.fget.__code__ is degree_code
                and _native.polynomial_basis is _BASIS
            ):
                d = vars(args[0]).get("_degree")
                if type(d) is int and 1 <= d <= 16 and args[1].size <= (1 << 25) // (d + 1):
                    out = _BASIS(args[1], kind, d)
                    if out is not None:
                        self.bases += 1
                        record_dispatch("modeling.polynomial_fit", "rust", "polynomial basis")
                        return out.T
            return deriv(*args, **kwargs)

        binding = staticmethod(value)
        self._originals[cls, name] = slot
        self._originals[cls, "fit_deriv"] = deriv
        self.descriptors[cls, name] = binding
        self.descriptors[cls, "fit_deriv"] = basis

    def __enter__(self):
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Polynomial fitting requires main-thread entry")
        if self.used or vars(_Fitter).get(_NAME) is not _SLOT or _METHODS is None:
            raise RuntimeError("Polynomial fitter already in use or noncanonical")
        original = _METHODS[0]

        @wraps(original)
        def wrapper(*args, **kwargs):
            if (
                self.active
                and _CONTEXT.get() is self
                and threading.current_thread() is threading.main_thread()
                and vars(_Fitter).get(_NAME) is self.binding
                and acceleration_enabled()
                and astropy.__version__ == "7.2.4"
                and np.__version__ == "2.5.5"
                and _native.polynomial_jacobian is _KERNEL
                and _native.ephemeris_rounding_nearest is _ROUND
                and _ROUND()
                and np.geterr() == _ERRORS
                and len(args) == 5
                and (
                    not kwargs
                    or (
                        kwargs.keys() == {"fit_param_indices"}
                        and kwargs["fit_param_indices"] is None
                    )
                )
            ):
                matrix = _matrix(self, *args)
                if matrix is not None:
                    self.matrices += 1
                    self.weighted += int(args[2] is not None)
                    record_dispatch("modeling.polynomial_fit", "rust", "polynomial Jacobian")
                    return matrix
            self.fallbacks += 1
            return original(*args, **kwargs)

        self.binding = staticmethod(wrapper)
        if self.models and _SERIES is not None:
            for kind, cls in enumerate(_CLASSES):
                self._bind_model(kind, cls)
        self._originals[_Fitter, _NAME] = _SLOT
        self.descriptors[_Fitter, _NAME] = self.binding
        for (cls, name), binding in self.descriptors.items():
            setattr(cls, name, binding)
        self.token = _CONTEXT.set(self)
        self.used = self.active = True
        return self

    def __exit__(self, kind, value, tb):
        if not self.active or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Inactive or foreign polynomial scope")
        _CONTEXT.reset(self.token)
        del self.token
        self.active = False
        self.restored = True
        for key, binding in self.descriptors.items():
            cls, name = key
            if vars(cls).get(name) is binding:
                setattr(cls, name, self._originals[key])
            else:
                self.restored = False
        if not self.restored and kind is None:
            raise RuntimeError("Polynomial fitter replaced during scope")
        return False
