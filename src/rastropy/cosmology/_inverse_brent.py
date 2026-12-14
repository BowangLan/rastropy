"""Guarded batched reference Brent inversion for canonical cosmology methods.

The scalar reference algorithm is retained. Only independent evaluations of
ordinary, unmodified canonical cosmology methods are batched. Approximate
forward integrals still require a separate numerical parity budget; matching
the minimizer algorithm alone is not a floating-point equivalence proof.
"""

from __future__ import annotations

import warnings
from functools import wraps

import numpy as np
from astropy.cosmology import units as cu
from astropy.cosmology import z_at_value as _reference

from rastropy._config import record_dispatch

from ._brent_batch import _minimize_scalar_brent_batch
from ._brent_excursions import ScalarExcursions, scalar_query_budget
from ._brent_forward import resolve_forward
from ._inverse import _prepare

_CHUNK_ROWS = 65_536


def _try_brent(func, fval, zmin, zmax, ztol, maxfun, method, bracket, verbose):
    from . import _REALIZATION_AGE_KEYS, FlatLambdaCDM, _lambda_physics_key
    from ._brent_reference import reference_ready

    batch_func = resolve_forward(func)
    if batch_func is None:
        return None

    # Keep the ordinary public defaults, including zmax=1000. The root guard
    # restricts targets; it does not substitute a new solver search bound.
    if type(zmax) not in (int, float, np.float64) or zmax not in (4, 6, 1000):
        return None
    prepared = _prepare(batch_func, fval, zmin, 4, ztol, maxfun, method, bracket, verbose)
    if prepared is None:
        return None
    if fval.dtype.metadata is not None:
        return None
    model = batch_func.__self__
    if type(model) is not FlatLambdaCDM or _lambda_physics_key(model) not in _REALIZATION_AGE_KEYS:
        return None
    if not reference_ready():
        return None
    values, left, right, decreasing, unit = prepared
    left = max(1e-6, zmin + 4 * (1e-8 + 1e-5 * abs(zmin)))
    if zmax in (6, 1000):
        right = 5.99
    output_values = np.empty(values.shape, dtype=np.float64)

    # A declined trial must not add endpoint or arithmetic warnings. The
    # reference fallback runs under the caller's original filters, including
    # error-promoted warnings. Arbitrary mutable descriptors/concurrency are
    # outside the ordinary-model assumptions, not proven safe by this guard.
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            low = func(np.asarray(left)).to_value(unit)
            high = func(np.asarray(right)).to_value(unit)
            if decreasing:
                low, high = high, low

            # Astropy's nditer supplies zero-dimensional endpoint operands.
            # These calls retain the original upper endpoint and reference
            # scalar quadrature, even when its redshift is above the native fit.
            at_lower = func(np.asarray(zmin)).to_value(unit)
            at_upper = func(np.asarray(zmax)).to_value(unit)
            if not np.all(np.isfinite([at_lower, at_upper])):
                return None
            if caught:
                return None
            excursions = ScalarExcursions(
                lambda value: func(value).to_value(unit),
                max_queries=scalar_query_budget(len(values)),
            )

            def domain(points):
                if not np.all(np.isfinite(points)) or not np.all(np.abs(points) <= 1e6):
                    return False
                inside = (points >= zmin) & (points <= zmax)
                # Bracket expansion commonly requests 9.47 even for roots<4.
                # Shared requests outside the fit use exact scalar reference
                # values with a finite per-call budget, never extrapolation.
                return excursions.can_evaluate(points[inside & (points > 6)])

            def evaluate(points):
                inside = (points >= zmin) & (points <= zmax)
                native = inside & (points <= 6)
                safe = np.full(points.shape, 0.5, dtype=np.float64)
                safe[native] = points[native]
                prediction = np.array(batch_func(safe).to_value(unit), copy=True)
                extra = inside & ~native
                if np.any(extra):
                    prediction[extra] = excursions.evaluate(points[extra])
                output = np.abs(prediction - targets)
                above, below = points > zmax, points < zmin
                output[above] = 1e300 * (1.0 + points[above] - zmax)
                output[below] = 1e300 * (1.0 + zmin - points[below])
                return output

            start = 0
            while start < len(values):
                stop = min(start + _CHUNK_ROWS, len(values))
                # Merge a short final tail so large inputs keep the native
                # forward fit, with solver workspace bounded by 69,631 rows.
                if 0 < len(values) - stop < min(4096, _CHUNK_ROWS):
                    stop = len(values)
                targets = values[start:stop]
                if not np.all((targets > low) & (targets < high)):
                    return None
                if not np.all(np.sign(targets - at_lower) == np.sign(at_upper - targets)):
                    return None
                result = _minimize_scalar_brent_batch(
                    evaluate, len(targets), domain=domain, xtol=ztol, maxiter=maxfun
                )
                if caught or result is None or not np.all(result.success):
                    return None
                # Let the reference reproduce its first bound failure/warning.
                if np.any(np.isclose(result.x, zmin)) or np.any(np.isclose(result.x, zmax)):
                    return None
                output_values[start:stop] = result.x
                start = stop
        except (ArithmeticError, TypeError, ValueError):
            return None
    if caught:
        return None
    record_dispatch("cosmology.z_at_value", "rust", "batched reference Brent algorithm")
    return output_values << cu.redshift


@wraps(_reference)
def z_at_value(
    func,
    fval,
    zmin=1e-8,
    zmax=1000,
    ztol=1e-8,
    maxfun=500,
    method="Brent",
    bracket=None,
    *,
    verbose=False,
):
    """Reference-shaped inversion with a guarded batched Brent implementation."""
    result = _try_brent(func, fval, zmin, zmax, ztol, maxfun, method, bracket, verbose)
    if result is not None:
        return result
    record_dispatch("cosmology.z_at_value", "astropy", "outside batched Brent domain")
    return _reference(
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


z_at_value.__doc__ = (
    (_reference.__doc__ or "")
    + """

Rastropy acceleration
--------------------
Ordinary canonical Planck/WMAP methods can use batched reference Brent steps
for one-dimensional float64 Quantity targets with at least 32 elements. Original
defaults and bounds are retained. Roots must be strictly inside (1e-6, 5.99),
the scalar upper bound must be 4, 6 or 1000, and direct ordinary unit conversion,
default solver options/error policy and the audited dependency sources are
required. A declined trial runs the original Astropy call. The identical Brent
algorithm is validated separately from numerical forward-integral agreement;
the declared empirical redshift comparison budget is 2e-10 + 2e-8*abs(reference).
This is not bitwise, uniform-error, reflection or all-state equivalence proof.
"""
)
