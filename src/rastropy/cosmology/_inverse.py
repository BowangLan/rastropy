"""Opt-in batched cosmology inversion with an explicit root-error contract.

Astropy's ``z_at_value`` returns the result of a scalar minimizer. This module
does not replace that function: a root found by bisection need not have the same
last digits as the minimizer, even when both meet their stopping tolerances.
"""

from __future__ import annotations

from types import MethodType

import numpy as np
from astropy import units as u
from astropy.cosmology import FlatLambdaCDM as _ReferenceFlatLambdaCDM
from astropy.cosmology import units as cu
from astropy.cosmology import z_at_value as _reference_z_at_value

from rastropy._config import acceleration_enabled, record_dispatch

_DISTANCE_METHODS = frozenset(
    {"comoving_distance", "luminosity_distance", "distmod", "comoving_volume"}
)
_STANDARD_METHODS = {
    name: getattr(_ReferenceFlatLambdaCDM, name)
    for name in (*_DISTANCE_METHODS, "lookback_time", "age")
}
_DEFAULT_ERRSTATE = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
_STANDARD_UNIT_TYPES = (u.Unit, u.PrefixUnit, u.IrreducibleUnit, u.CompositeUnit, type(u.mag))


def _prepare(func, fval, zmin, zmax, ztol, maxfun, method, bracket, verbose):
    # Import lazily: the public classes are defined before this helper is exported.
    from . import _REALIZATION_AGE_KEYS, FlatLambdaCDM, FlatwCDM, _lambda_physics_key

    if (
        not acceleration_enabled()
        or np.geterr() != _DEFAULT_ERRSTATE
        or not isinstance(func, MethodType)
        or type(method) is not str
        or method.lower() != "brent"
        or type(maxfun) is not int
        or maxfun != 500
        or bracket is not None
        or verbose is not False
        or type(fval) is not u.Quantity
        or fval.ndim != 1
        or fval.size < 32
        or fval.dtype != np.dtype(np.float64)
        or type(fval.unit) not in _STANDARD_UNIT_TYPES
    ):
        return None

    model, name = func.__self__, func.__name__
    if name not in _STANDARD_METHODS or func.__func__ is not _STANDARD_METHODS[name]:
        return None
    if type(model) is FlatLambdaCDM:
        if not model._native_model_eligible():
            return None
        if name == "age" and _lambda_physics_key(model) not in _REALIZATION_AGE_KEYS:
            return None
    elif type(model) is FlatwCDM:
        if (
            name not in _DISTANCE_METHODS
            or model.Tcmb0.value != 0
            or not 50 <= model.H0.value <= 100
            or not 0.1 <= model.Om0 <= 1.0
            or not -1.5 <= model.w0 <= -0.3
        ):
            return None
    else:
        return None

    # Array controls, quantities, custom numeric types, and invalid values retain
    # the complete Astropy broadcasting, validation, warning, and error behavior.
    if any(type(value) not in (int, float, np.float64) for value in (zmin, zmax, ztol)):
        return None
    if not (1e-8 <= zmin < zmax <= 4 and 1e-8 <= ztol <= 1e-4):
        return None

    # Astropy raises when its minimizer is np.allclose to a bound. Stay well
    # outside that region and keep the empirically tested inverse domain away
    # from the poorly conditioned relative-redshift limit at z=0.
    left = max(0.01, zmin + 4 * (1e-8 + 1e-5 * abs(zmin)))
    right = min(3.99, zmax - 4 * (1e-8 + 1e-5 * abs(zmax)))
    if left >= right:
        return None

    # Unit conversion can fail; let Astropy produce its original public error.
    unit = u.mag if name == "distmod" else u.Gyr if name in {"age", "lookback_time"} else u.Mpc
    if name == "comoving_volume":
        unit = u.Mpc**3
    try:
        # Admission must not add warnings before a reference fallback. A finite
        # target can overflow when changing units; that failure belongs to the
        # original solver, which preserves its own scalar conversion ordering.
        with np.errstate(all="ignore"):
            # Direct linear units only: admission must not invoke global
            # equivalency callbacks in a different order than Astropy.
            scale = fval.unit.to(unit, 1.0, equivalencies=None)
            if not np.isfinite(scale) or not 1e-12 <= scale <= 1e12:
                return None
            # This scale bound also keeps ordinary reference endpoint values
            # representable in the target unit throughout our bounded domain.
            values = fval.to_value(unit, equivalencies=None)
    except (TypeError, ValueError, u.UnitConversionError):
        return None
    if not np.all(np.isfinite(values)):
        return None
    return values, left, right, name == "age", unit


def z_at_value_batch(
    func,
    fval,
    zmin=1e-8,
    zmax=4,
    ztol=1e-8,
    maxfun=500,
    method="Brent",
    bracket=None,
    *,
    verbose=False,
):
    """Opt in to vectorized inversion of bounded, monotonic cosmology methods.

    The default upper bound is **4**, unlike Astropy's ``z_at_value`` default
    of 1000. The accelerated path uses bisection of vectorized Rust forward
    evaluations, with no interpolation table or persistent result cache.
    ``rastropy.cosmology.z_at_value`` itself remains the Astropy function.

    Acceleration requires a one-dimensional, float64 ``Quantity`` with at least
    32 values; scalar numeric bounds within [1e-8, 4]; 1e-8 <= ``ztol`` <= 1e-4;
    and default solver options. Supported methods are ``comoving_distance``,
    ``luminosity_distance``, ``distmod``, and ``comoving_volume`` on the existing
    bounded FlatwCDM and FlatLambdaCDM forward domains, with H0 in [50, 100]
    km/s/Mpc; FlatLambdaCDM also supports
    ``lookback_time`` and the validated Planck/WMAP realization ``age`` models.
    Standard, unmodified model methods and the default NumPy error policy are
    required. Units must use standard Astropy classes and direct linear
    conversion to the forward method's unit with scale in [1e-12, 1e12]; global
    unit equivalencies retain the reference path when needed for conversion.
    Roots must lie strictly inside [0.01, 3.99] and away from the
    supplied bounds. All other calls delegate to Astropy with these arguments,
    including this helper's ``zmax=4`` default.

    This is a root-accuracy API, not reproduction of SciPy's minimizer output.
    Bisection stops with half-width <= ``ztol * z / 8``; the forward quadrature
    contributes additional numerical error. Differential tests empirically
    validate absolute root error <= ``ztol * abs(z) + 2e-10`` in the supported
    domain. This is not a formal bound or a bitwise-equivalence claim. Astropy's
    scalar minimizer can differ by its own stopping error, including a 1e-11
    absolute floor. Use ``z_at_value`` when those exact optimizer semantics are
    needed. Unsupported inputs preserve Astropy warnings and exceptions.
    """
    prepared = _prepare(func, fval, zmin, zmax, ztol, maxfun, method, bracket, verbose)

    def fallback():
        record_dispatch("cosmology.z_at_value_batch", "astropy", "outside batch inverse domain")
        return _reference_z_at_value(
            func,
            fval,
            zmin=zmin,
            zmax=zmax,
            ztol=ztol,
            maxfun=maxfun,
            method=method,
            bracket=bracket,
            verbose=verbose,
        )

    if prepared is None:
        return fallback()
    values, left, right, decreasing, unit = prepared
    lo, hi = np.full(values.shape, left), np.full(values.shape, right)
    low_values, high_values = func(lo).to_value(unit), func(hi).to_value(unit)
    if decreasing:
        low_values, high_values = high_values, low_values
    if not np.all((values > low_values) & (values < high_values)):
        return fallback()

    # Keep every evaluation at the original vector size, including converged
    # lanes, so short tails never switch back to scalar reference quadrature.
    for _ in range(64):
        mid = lo + 0.5 * (hi - lo)
        active = 0.5 * (hi - lo) > ztol * mid / 8
        if not np.any(active):
            record_dispatch("cosmology.z_at_value_batch", "rust", "batched bisection")
            return mid * cu.redshift
        at_mid = func(mid).to_value(unit)
        if not np.all(np.isfinite(at_mid)):
            return fallback()
        move_lo = at_mid > values if decreasing else at_mid < values
        lo = np.where(active & move_lo, mid, lo)
        hi = np.where(active & ~move_lo, mid, hi)
    # Defensive fallback; the admitted bounds/tolerances need fewer than 40 steps.
    return fallback()
