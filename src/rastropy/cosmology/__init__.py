"""Astropy cosmology with a bounded vector accelerator for flat constant-w models.

FlatwCDM and radiation-aware FlatLambdaCDM use bounded vector quadrature.
Other classes use Astropy; top-level Planck/WMAP realizations use FlatLambdaCDM.
There is no interpolation table or persistent result cache.
"""

from __future__ import annotations

from copy import deepcopy as _deepcopy
from functools import cached_property as _cached_property
from functools import wraps as _wraps
from struct import pack as _pack

import astropy.cosmology as _reference
import numpy as np
from astropy.cosmology import *  # noqa: F403
from astropy.cosmology import FlatLambdaCDM as _ReferenceFlatLambdaCDM
from astropy.cosmology import FlatwCDM as _ReferenceFlatwCDM
from astropy.cosmology._src.utils import aszarr as _aszarr
from astropy.units import Quantity as _Quantity
from scipy.special import roots_legendre as _roots_legendre

from rastropy._compat import cache_loaded_aliases
from rastropy._config import acceleration_enabled, record_dispatch
from rastropy._density import local_density as _local_density

cache_loaded_aliases(_reference)
__all__ = list(_reference.__all__)

# log(1+z) makes the integrand much smoother at large redshift. Fixed-order
# quadrature is deliberately limited to the parameter box tested in our suite.
_NODES, _WEIGHTS = _roots_legendre(48)
_MIN_SIZE = 32

# Byte-exact Source38 physics keys. Names/meta/Ob0 do not enter this integrand.
# No approximation certificate is inferred beyond the bounded validated corpus.
_REALIZATION_MIN_SIZE = 4096
_REALIZATION_INTEGRAL_KEYS = frozenset(
    _pack("!7d", *key)
    for key in (
        (67.77, 0.30712, 2.7255, 3.046, 0.0, 0.0, 0.06),
        (67.74, 0.3075, 2.7255, 3.046, 0.0, 0.0, 0.06),
        (67.66, 0.30966, 2.7255, 3.046, 0.0, 0.0, 0.06),
        (72.0, 0.257, 2.725, 3.04, 0.0, 0.0, 0.0),
        (70.1, 0.276, 2.725, 3.04, 0.0, 0.0, 0.0),
        (70.2, 0.277, 2.725, 3.04, 0.0, 0.0, 0.0),
        (70.4, 0.272, 2.725, 3.04, 0.0, 0.0, 0.0),
        (69.32, 0.2865, 2.725, 3.04, 0.0, 0.0, 0.0),
    )
)


def _realization_integral_key(model):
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


class FlatwCDM(_ReferenceFlatwCDM):
    """FlatwCDM with accelerated, bounded numerical vector distance integrals.

    Units, construction, scalar operations, unsupported parameter values and
    redshifts, and errors are delegated to Astropy 7.2. Floating point distance
    results in the fast domain are empirically validated at rtol=2e-11 and
    atol=2e-8 Mpc; they are not claimed to be bitwise identical or formally proven.
    """

    @classmethod
    def _register_cls(cls):
        # Astropy registers classes by unqualified name. Registering our class
        # would silently change deserialization of reference Astropy cosmologies.
        # YAML gets a separate rastropy tag while reference class lookup stays intact.
        from astropy.cosmology._src.io.builtin.yaml import yaml_representer
        from astropy.io.misc.yaml import AstropyDumper, AstropyLoader

        tag = f"!{cls.__module__}.{cls.__qualname__}"

        def construct(loader, node):
            mapping = loader.construct_mapping(node, deep=True)
            mapping["meta"] = dict(mapping["meta"])
            return cls(**mapping)

        AstropyDumper.add_representer(cls, yaml_representer(tag))
        AstropyLoader.add_constructor(tag, construct)

    def __eq__(self, other, /):
        # Reference __eq__ requires exact class identity. Support comparisons
        # with its unaccelerated counterpart without equating custom models.
        if type(self) is FlatwCDM and type(other) is _ReferenceFlatwCDM:
            return self.name == other.name and self.__equiv__(other)
        return super().__eq__(other)

    def __equiv__(self, other, /):
        if type(self) is FlatwCDM and type(other) is _ReferenceFlatwCDM:
            return self._parameters_all == other._parameters_all and all(
                np.all(getattr(self, key) == getattr(other, key)) for key in self._parameters_all
            )
        return super().__equiv__(other)

    def _integral_comoving_distance_z1z2(self, z1, z2, /):
        if (
            not acceleration_enabled()
            or np.geterr()
            != {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
            or type(self) is not FlatwCDM
            or self.Tcmb0.value != 0
            or not 0.1 <= self.Om0 <= 1.0
            or not -1.5 <= self.w0 <= -0.3
        ):
            return self._fallback_integral(z1, z2)

        try:
            left, right = _aszarr(z1), _aszarr(z2)
            if np.ma.isMaskedArray(left) or np.ma.isMaskedArray(right):
                return self._fallback_integral(z1, z2)
            left, right = np.broadcast_arrays(left, right)
            if (
                left.ndim != 1
                or left.size < _MIN_SIZE
                or left.dtype.kind not in "iuf"
                or right.dtype.kind not in "iuf"
            ):
                return self._fallback_integral(z1, z2)
            if not (
                np.all(np.isfinite(left))
                and np.all(np.isfinite(right))
                and np.all((left >= 0) & (left <= 4))
                and np.all((right >= 0) & (right <= 4))
            ):
                return self._fallback_integral(z1, z2)
        except (TypeError, ValueError):
            # Preserve Astropy's original exception/warning and broadcast rules.
            return self._fallback_integral(z1, z2)

        from rastropy import _native

        shape = left.shape
        left = np.require(left.reshape(-1), dtype=np.float64, requirements=["C", "A"])
        right = np.require(right.reshape(-1), dtype=np.float64, requirements=["C", "A"])
        record_dispatch("cosmology.FlatwCDM.comoving_distance", "rust")
        integral = _native.wcdm_interval_integrals(left, right, self.Om0, self.w0, _NODES, _WEIGHTS)
        integral[left == right] = 0.0
        return self.hubble_distance * integral.reshape(shape)

    def _fallback_integral(self, z1, z2):
        record_dispatch("cosmology.FlatwCDM.comoving_distance", "astropy", "outside fast domain")
        return super()._integral_comoving_distance_z1z2(z1, z2)


class FlatLambdaCDM(_ReferenceFlatLambdaCDM):
    """Flat Lambda-CDM with bounded Rust distance and lookback quadrature.

    Radiation and massive-neutrino models accelerate large vector integrals.
    Radiation-free models retain Astropy's existing analytical optimizations.
    See docs/cosmology.md for supported domains and numerical tolerances.
    """

    @_wraps(_ReferenceFlatLambdaCDM.absorption_distance)
    def absorption_distance(self, *args, **kwargs):
        from rastropy._flat_distance import local_absorption

        return local_absorption(self, FlatLambdaCDM, args, kwargs)

    @_cached_property
    def critical_density0(self) -> _Quantity:
        """Critical mass density at z=0, with a reusable CGS unit conversion."""
        return _local_density(self, FlatLambdaCDM)

    @classmethod
    def _register_cls(cls):
        # Use a separate YAML tag without replacing Astropy's class registry.
        from astropy.cosmology._src.io.builtin.yaml import yaml_representer
        from astropy.io.misc.yaml import AstropyDumper, AstropyLoader

        tag = f"!{cls.__module__}.{cls.__qualname__}"

        def construct(loader, node):
            mapping = loader.construct_mapping(node, deep=True)
            mapping["meta"] = dict(mapping["meta"])
            return cls(**mapping)

        AstropyDumper.add_representer(cls, yaml_representer(tag))
        AstropyLoader.add_constructor(tag, construct)

    def __eq__(self, other, /):
        if type(self) is FlatLambdaCDM and type(other) is _ReferenceFlatLambdaCDM:
            return self.name == other.name and self.__equiv__(other)
        return super().__eq__(other)

    def __equiv__(self, other, /):
        if type(self) is FlatLambdaCDM and type(other) is _ReferenceFlatLambdaCDM:
            return self._parameters_all == other._parameters_all and all(
                np.all(getattr(self, key) == getattr(other, key)) for key in self._parameters_all
            )
        return super().__equiv__(other)

    def _native_model_eligible(self):
        return (
            acceleration_enabled()
            and np.geterr()
            == {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
            and type(self) is FlatLambdaCDM
            and 0.1 <= self.Om0 <= 1.0
            and 0.0 <= self.Ode0 <= 1.0
            and 50.0 <= self.H0.value <= 100.0
            and 1.0 <= self.Tcmb0.value <= 4.0
            and 0.0 <= self.Neff <= 6.0
            and (self.m_nu is None or np.all((self.m_nu.value >= 0) & (self.m_nu.value <= 2.0)))
        )

    @staticmethod
    def _native_redshifts(z1, z2):
        try:
            left, right = _aszarr(z1), _aszarr(z2)
            if np.ma.isMaskedArray(left) or np.ma.isMaskedArray(right):
                return None
            left, right = np.broadcast_arrays(left, right)
            if (
                left.ndim != 1
                or left.size < _MIN_SIZE
                or left.dtype.kind not in "iuf"
                or right.dtype.kind not in "iuf"
                or not np.all(np.isfinite(left))
                or not np.all(np.isfinite(right))
                or not np.all((left >= 0) & (left <= 4))
                or not np.all((right >= 0) & (right <= 4))
            ):
                return None
        except (TypeError, ValueError):
            return None
        shape = left.shape
        left = np.require(left.reshape(-1), dtype=np.float64, requirements=["C", "A"])
        right = np.require(right.reshape(-1), dtype=np.float64, requirements=["C", "A"])
        return left, right, shape

    def _native_integrals(self, endpoints, lookback):
        from rastropy import _native

        left, right, shape = endpoints
        info = self._nu_info
        if info.has_massive_nu:
            gamma = self.Ogamma0
            neff = info.neff_per_nu
            massless = info.n_massless_nu
            nu_y = np.require(info.nu_y, dtype=np.float64, requirements=["C", "A"])
        else:
            # The reference massless integrand uses this total radiation
            # coefficient, including fractional Neff below one species.
            gamma = self.Ogamma0 + self.Onu0
            neff, massless = 0.0, 0
            nu_y = np.empty(0, dtype=np.float64)
        key = _realization_integral_key(self)
        if (
            left.size >= _REALIZATION_MIN_SIZE
            and self._native_model_eligible()
            and key
            and _pack("!7d", *key) in _REALIZATION_INTEGRAL_KEYS
        ):
            integral, _counts = _native.flcdm_realization_integrals(
                left,
                right,
                self.Om0,
                self.Ode0,
                float(gamma),
                float(neff),
                massless,
                nu_y,
                _NODES,
                _WEIGHTS,
                lookback,
                list(key),
                True,
            )
        else:
            integral = _native.flcdm_integrals(
                left,
                right,
                self.Om0,
                self.Ode0,
                float(gamma),
                float(neff),
                massless,
                nu_y,
                _NODES,
                _WEIGHTS,
                lookback,
            )
        integral[left == right] = 0.0
        return integral.reshape(shape)

    @staticmethod
    def _native_redshifts_tail67(z1, z2):
        """One conversion pass; exact old low guard plus bounded high admission."""
        try:
            left, right = _aszarr(z1), _aszarr(z2)
            if np.ma.isMaskedArray(left) or np.ma.isMaskedArray(right):
                return None
            left, right = np.broadcast_arrays(left, right)
            if (
                left.ndim != 1
                or left.size < _MIN_SIZE
                or left.dtype.kind not in "iuf"
                or right.dtype.kind not in "iuf"
                or not np.all(np.isfinite(left))
                or not np.all(np.isfinite(right))
            ):
                return None
            # Preserve the order and expressions of the existing low-domain checks.
            low = np.all((left >= 0) & (left <= 4)) and np.all((right >= 0) & (right <= 4))
            if not low:
                if (
                    left.size < _REALIZATION_MIN_SIZE
                    or not np.all((left >= 0) & (left <= 6))
                    or not np.all((right >= 0) & (right <= 6))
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
        return (left, right, shape), not bool(low)

    def _native_endpoints_tail67(self, z1, z2):
        # Selection uses ordinary immutable Astropy parameter fields. See the
        # documented early-key-read constraint for arbitrarily monkeypatched models.
        key = _realization_integral_key(self)
        if not key or _pack("!7d", *key) not in _REALIZATION_INTEGRAL_KEYS:
            return self._native_redshifts(z1, z2), ()
        prepared = self._native_redshifts_tail67(z1, z2)
        if prepared is None:
            return None, ()
        endpoints, extended = prepared
        return endpoints, key if extended else ()

    def _native_tail_integrals67(self, endpoints, lookback, key):
        """Separate ABI: None requests whole-public-method reference fallback."""
        from rastropy import _native

        left, right, shape = endpoints
        info = self._nu_info
        if info.has_massive_nu:
            gamma = self.Ogamma0
            neff = info.neff_per_nu
            massless = info.n_massless_nu
            nu_y = np.require(info.nu_y, dtype=np.float64, requirements=["C", "A"])
        else:
            gamma = self.Ogamma0 + self.Onu0
            neff, massless = 0.0, 0
            nu_y = np.empty(0, dtype=np.float64)
        result = _native.flcdm_zero_tail_integrals(
            left,
            right,
            self.Om0,
            self.Ode0,
            float(gamma),
            float(neff),
            massless,
            nu_y,
            _NODES,
            _WEIGHTS,
            lookback,
            list(key),
            True,
        )
        # Structural/native exceptions propagate. Only this explicit sentinel
        # declines acceleration; no catch/retry or partial array is exposed.
        if result is None:
            return None
        integral, _counts = result
        integral[left == right] = 0.0
        return integral.reshape(shape)

    def _integral_comoving_distance_z1z2(self, z1, z2, /):
        endpoints, tail_key = (
            self._native_endpoints_tail67(z1, z2) if self._native_model_eligible() else (None, ())
        )
        if endpoints is None:
            record_dispatch(
                "cosmology.FlatLambdaCDM.comoving_distance", "astropy", "outside fast domain"
            )
            return super()._integral_comoving_distance_z1z2(z1, z2)
        if tail_key:
            integral = self._native_tail_integrals67(endpoints, False, tail_key)
            if integral is None:
                record_dispatch(
                    "cosmology.FlatLambdaCDM.comoving_distance", "astropy", "outside fast domain"
                )
                return super()._integral_comoving_distance_z1z2(z1, z2)
            record_dispatch(
                "cosmology.FlatLambdaCDM.comoving_distance",
                "rust",
                "zero-anchor extension through z=6",
            )
            return self.hubble_distance * integral
        # Original <=4 dispatch/property/native ordering is unchanged.
        record_dispatch("cosmology.FlatLambdaCDM.comoving_distance", "rust")
        return self.hubble_distance * self._native_integrals(endpoints, False)

    def _integral_lookback_time(self, z, /):
        endpoints, tail_key = (
            self._native_endpoints_tail67(0.0, z) if self._native_model_eligible() else (None, ())
        )
        if endpoints is None:
            record_dispatch(
                "cosmology.FlatLambdaCDM.lookback_time", "astropy", "outside fast domain"
            )
            return super()._integral_lookback_time(z)
        if tail_key:
            integral = self._native_tail_integrals67(endpoints, True, tail_key)
            if integral is None:
                record_dispatch(
                    "cosmology.FlatLambdaCDM.lookback_time", "astropy", "outside fast domain"
                )
                return super()._integral_lookback_time(z)
            record_dispatch(
                "cosmology.FlatLambdaCDM.lookback_time", "rust", "zero-anchor extension through z=6"
            )
            return integral
        record_dispatch("cosmology.FlatLambdaCDM.lookback_time", "rust")
        return self._native_integrals(endpoints, True)

    def _integral_age(self, z, /):
        endpoints, tail_key = (
            self._native_endpoints_tail67(0.0, z)
            if self._native_model_eligible() and _lambda_physics_key(self) in _REALIZATION_AGE_KEYS
            else (None, ())
        )
        if endpoints is None:
            record_dispatch(
                "cosmology.FlatLambdaCDM.age", "astropy", "outside validated age domain"
            )
            return super()._integral_age(z)
        if tail_key:
            integral = self._native_tail_integrals67(endpoints, True, tail_key)
            if integral is None:
                record_dispatch(
                    "cosmology.FlatLambdaCDM.age", "astropy", "outside validated age domain"
                )
                return super()._integral_age(z)
            # The tentative native call must succeed before an anchor is requested.
            # Preserve dimensionless anchor subtraction; the public method scales.
            anchor = super()._integral_age(0.0)
            record_dispatch(
                "cosmology.FlatLambdaCDM.age.anchor", "astropy", "reference scalar age(0)"
            )
            record_dispatch(
                "cosmology.FlatLambdaCDM.age",
                "rust",
                "Astropy scalar age(0) anchor; tail through z=6",
            )
            return anchor - integral
        # Original <=4 anchor/dispatch/native ordering remains literal.
        anchor = super()._integral_age(0.0)
        record_dispatch("cosmology.FlatLambdaCDM.age.anchor", "astropy", "reference scalar age(0)")
        record_dispatch("cosmology.FlatLambdaCDM.age", "rust", "Astropy scalar age(0) anchor")
        return anchor - self._native_integrals(endpoints, True)


def _lambda_physics_key(model):
    return (
        model.H0.value,
        model.Om0,
        model.Tcmb0.value,
        model.Neff,
        None if model.m_nu is None else tuple(model.m_nu.value),
    )


_REALIZATION_AGE_KEYS = frozenset(
    _lambda_physics_key(getattr(_reference, name))
    for name in _reference.available
    if type(getattr(_reference, name)) is _ReferenceFlatLambdaCDM
)


# These are independent objects with the same validated parameters and copied
# metadata. Astropy realizations and its default-cosmology registry stay intact.
for _realization_name in _reference.available:
    _original_realization = getattr(_reference, _realization_name)
    if type(_original_realization) is _ReferenceFlatLambdaCDM:
        globals()[_realization_name] = FlatLambdaCDM(
            **dict(_original_realization.parameters),
            name=_original_realization.name,
            meta=_deepcopy(_original_realization.meta),
        )


from ._inverse import z_at_value_batch as z_at_value_batch  # noqa: E402
from ._inverse_brent import z_at_value as z_at_value  # noqa: E402

__all__.append("z_at_value_batch")


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
