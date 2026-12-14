"""Shared bounded Lambda-CDM arithmetic; no subclasses, registries or realizations.

The local class retains its integral wrapper/order and helper surface. Dependency
arguments preserve its original conversion and method-observation hooks. This
module owns no per-model, result or polynomial cache.
"""

from struct import pack as _pack

import numpy as np
from scipy.special import roots_legendre as _roots_legendre

_NODES, _WEIGHTS = _roots_legendre(48)
# Configuration fingerprints only; not a model, result or polynomial cache.
_NODE_BYTES = _NODES.tobytes(), _WEIGHTS.tobytes()
_MIN_SIZE = 32
_REALIZATION_MIN_SIZE = 4096
_PHYSICS_ROWS = (
    (67.77, 0.30712, 2.7255, 3.046, 0.0, 0.0, 0.06),
    (67.74, 0.3075, 2.7255, 3.046, 0.0, 0.0, 0.06),
    (67.66, 0.30966, 2.7255, 3.046, 0.0, 0.0, 0.06),
    (72.0, 0.257, 2.725, 3.04, 0.0, 0.0, 0.0),
    (70.1, 0.276, 2.725, 3.04, 0.0, 0.0, 0.0),
    (70.2, 0.277, 2.725, 3.04, 0.0, 0.0, 0.0),
    (70.4, 0.272, 2.725, 3.04, 0.0, 0.0, 0.0),
    (69.32, 0.2865, 2.725, 3.04, 0.0, 0.0, 0.0),
)
_INTEGRAL_KEYS = frozenset(_pack("!7d", *key) for key in _PHYSICS_ROWS)
_AGE_KEYS = frozenset((*key[:4], tuple(key[4:])) for key in _PHYSICS_ROWS)


def redshifts(z1, z2, aszarr, min_size):
    try:
        left, right = (aszarr(z1), aszarr(z2))
        if np.ma.isMaskedArray(left) or np.ma.isMaskedArray(right):
            return None
        left, right = np.broadcast_arrays(left, right)
        if (
            left.ndim != 1
            or left.size < min_size
            or left.dtype.kind not in "iuf"
            or (right.dtype.kind not in "iuf")
            or (not np.all(np.isfinite(left)))
            or (not np.all(np.isfinite(right)))
            or (not np.all((left >= 0) & (left <= 4)))
            or (not np.all((right >= 0) & (right <= 4)))
        ):
            return None
    except (TypeError, ValueError):
        return None
    shape = left.shape
    left = np.require(left.reshape(-1), dtype=np.float64, requirements=["C", "A"])
    right = np.require(right.reshape(-1), dtype=np.float64, requirements=["C", "A"])
    return (left, right, shape)


def redshifts_tail(z1, z2, aszarr, min_size, realization_min_size):
    """One conversion pass; exact old low guard plus bounded high admission."""
    try:
        left, right = (aszarr(z1), aszarr(z2))
        if np.ma.isMaskedArray(left) or np.ma.isMaskedArray(right):
            return None
        left, right = np.broadcast_arrays(left, right)
        if (
            left.ndim != 1
            or left.size < min_size
            or left.dtype.kind not in "iuf"
            or (right.dtype.kind not in "iuf")
            or (not np.all(np.isfinite(left)))
            or (not np.all(np.isfinite(right)))
        ):
            return None
        low = np.all((left >= 0) & (left <= 4)) and np.all((right >= 0) & (right <= 4))
        if not low:
            if (
                left.size < realization_min_size
                or not np.all((left >= 0) & (left <= 6))
                or (not np.all((right >= 0) & (right <= 6)))
            ):
                return None
            high = (left > 4) | (right > 4)
            if not np.all(~high | (left == 0) | (right == 0)):
                return None
    except (TypeError, ValueError):
        return None
    shape = left.shape
    left = np.require(left.reshape(-1), dtype=np.float64, requirements=["C", "A"])
    right = np.require(right.reshape(-1), dtype=np.float64, requirements=["C", "A"])
    return ((left, right, shape), not bool(low))


def integrals(
    model, endpoints, lookback, eligible, key_function, realization_min_size, keys, nodes, weights
):
    from rastropy import _native

    left, right, shape = endpoints
    info = model._nu_info
    if info.has_massive_nu:
        gamma = model.Ogamma0
        neff = info.neff_per_nu
        massless = info.n_massless_nu
        nu_y = np.require(info.nu_y, dtype=np.float64, requirements=["C", "A"])
    else:
        gamma = model.Ogamma0 + model.Onu0
        neff, massless = (0.0, 0)
        nu_y = np.empty(0, dtype=np.float64)
    key = key_function(model)
    if left.size >= realization_min_size and eligible() and key and (_pack("!7d", *key) in keys):
        integral, _counts = _native.flcdm_realization_integrals(
            left,
            right,
            model.Om0,
            model.Ode0,
            float(gamma),
            float(neff),
            massless,
            nu_y,
            nodes,
            weights,
            lookback,
            list(key),
            True,
        )
    else:
        integral = _native.flcdm_integrals(
            left,
            right,
            model.Om0,
            model.Ode0,
            float(gamma),
            float(neff),
            massless,
            nu_y,
            nodes,
            weights,
            lookback,
        )
    integral[left == right] = 0.0
    return integral.reshape(shape)


def tail_integrals(model, endpoints, lookback, key, nodes, weights):
    """Separate ABI: None requests whole-public-method reference fallback."""
    from rastropy import _native

    left, right, shape = endpoints
    info = model._nu_info
    if info.has_massive_nu:
        gamma = model.Ogamma0
        neff = info.neff_per_nu
        massless = info.n_massless_nu
        nu_y = np.require(info.nu_y, dtype=np.float64, requirements=["C", "A"])
    else:
        gamma = model.Ogamma0 + model.Onu0
        neff, massless = (0.0, 0)
        nu_y = np.empty(0, dtype=np.float64)
    result = _native.flcdm_zero_tail_integrals(
        left,
        right,
        model.Om0,
        model.Ode0,
        float(gamma),
        float(neff),
        massless,
        nu_y,
        nodes,
        weights,
        lookback,
        list(key),
        True,
    )
    if result is None:
        return None
    integral, _counts = result
    integral[left == right] = 0.0
    return integral.reshape(shape)


def realization_key(model):
    masses = model.m_nu
    if masses is None or len(masses.value) != 3:
        return ()
    return (
        float(model.H0.value),
        float(model.Om0),
        float(model.Tcmb0.value),
        float(model.Neff),
        *(float(value) for value in masses.value),
    )


def physics_key(model):
    return (
        model.H0.value,
        model.Om0,
        model.Tcmb0.value,
        model.Neff,
        None if model.m_nu is None else tuple(model.m_nu.value),
    )


def model_eligible(model, exact_class, enabled):
    return (
        enabled()
        and np.geterr() == {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
        and (type(model) is exact_class)
        and (0.1 <= model.Om0 <= 1.0)
        and (0.0 <= model.Ode0 <= 1.0)
        and (50.0 <= model.H0.value <= 100.0)
        and (1.0 <= model.Tcmb0.value <= 4.0)
        and (0.0 <= model.Neff <= 6.0)
        and (model.m_nu is None or np.all((model.m_nu.value >= 0) & (model.m_nu.value <= 2.0)))
    )
