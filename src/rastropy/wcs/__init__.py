"""Astropy WCS with bounded ordinary TAN vector transforms in Rust."""

import astropy.wcs as _reference
import numpy as np
from astropy import __version__ as _ASTROPY_VERSION
from astropy.wcs import *  # noqa: F403
from astropy.wcs import WCS as _ReferenceWCS

from rastropy import _native
from rastropy._compat import bind_local_exports as _bind_exports
from rastropy._compat import cache_loaded_aliases as _cache_aliases
from rastropy._config import acceleration_enabled as _enabled
from rastropy._config import record_dispatch as _record

from . import _header

_cache_aliases(_reference)
__all__ = [name for name in dir(_reference) if not name.startswith("_")]
_DEFAULT_ERR = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
_MIN_ROWS = 8192
_WCS_TO_HEADER = _reference.Wcsprm.to_header
_WCS_SET = _reference.Wcsprm.set
_WCS_GET_CDELT = _reference.Wcsprm.get_cdelt
# Astropy7.2.4 pyutil.c:wcsprm_fix_values normalizes these values during
# serialization, even when a clean transform would preserve their raw bits.
_SERIALIZATION_ARRAYS = (
    "cdelt",
    "crder",
    "crpix",
    "crval",
    "csyer",
    "obsgeo",
    "czphs",
    "cperi",
    "mjdref",
)
_SERIALIZATION_SCALARS = (
    "equinox",
    "latpole",
    "lonpole",
    "mjdavg",
    "mjdobs",
    "restfrq",
    "restwav",
    "velangl",
    "velosys",
    "zsource",
    "mjdbeg",
    "mjdend",
    "jepoch",
    "bepoch",
    "tstart",
    "tstop",
    "xposure",
    "timsyer",
    "timrder",
    "timedel",
    "timepixr",
    "timeoffs",
    "telapse",
)
_CANONICAL_NAN_BITS = 0x7FF8000000000000
_UNDEFINED_BITS = 0x565AEA1D6E56E1C8  # WCSLIB987654321.0e99
_DISTORTION_KEY_PREFIXES = (
    "CPDIS",
    "CQDIS",
    "CPERR",
    "CQERR",
    "DP",
    "DQ",
    "DVERR",
    "D2IM",
    "A_",
    "B_",
    "AP_",
    "BP_",
    "PV",
    "PS",
)


def _serialization_value_is_safe(value):
    bits = np.asarray(value, dtype=np.float64).view(np.uint64)
    finite = (bits & 0x7FF0000000000000) != 0x7FF0000000000000
    return bool(np.all((finite & (bits != _UNDEFINED_BITS)) | (bits == _CANONICAL_NAN_BITS)))


def _serialization_is_state_safe(parameter):
    # After the reference C initialization stage, this reads the same raw
    # cdelt without the property getter's CD warning. Avoid catch_warnings:
    # even restored filters invalidate callers' existing warning registries.
    arrays = [
        _WCS_GET_CDELT(parameter) if name == "cdelt" else getattr(parameter, name)
        for name in _SERIALIZATION_ARRAYS
    ]
    if parameter.has_cd():
        arrays.append(parameter.cd)
    if parameter.has_crota():
        arrays.append(parameter.crota)
    return (
        all(_serialization_value_is_safe(value) for value in arrays)
        and all(
            _serialization_value_is_safe(getattr(parameter, name))
            for name in _SERIALIZATION_SCALARS
        )
        and _serialization_value_is_safe(parameter.cel.phi0)
        and _serialization_value_is_safe(parameter.cel.theta0)
    )


def _serialized_model_has_no_distortion(header):
    if type(header) is not str or not header or len(header) % 80:
        return False
    return not any(
        header[start : start + 8].strip().startswith(_DISTORTION_KEY_PREFIXES)
        for start in range(0, len(header), 80)
    )


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))


class WCS(_ReferenceWCS):
    """WCS subclass retaining WCSLIB parsing/state and guarded TAN operations.

    Supported image and SIP headers use Rust card preparation. WCSLIB
    retains the projection and Astropy retains distortion iteration.
    """

    __init__ = _header.local_init

    def __deepcopy__(self, memo):
        from rastropy._frame_copy import copy_wcs

        return copy_wcs(self, memo, WCS)

    @property
    def celestial(self):
        """A copy of the current WCS with only the celestial axes included."""
        from ._axes import local_celestial

        return local_celestial(self, WCS)

    def _tan_snapshot(self, coordinates, origin, inverse):
        if (
            not _enabled()
            or _ASTROPY_VERSION != "7.2.4"
            or type(self) is not WCS
            or np.geterr() != _DEFAULT_ERR
            or type(origin) is not int
            or origin not in (0, 1)
            or type(coordinates) is not np.ndarray
            or coordinates.ndim != 2
            or coordinates.shape[1] != 2
            or len(coordinates) < _MIN_ROWS
            or coordinates.dtype.kind != "f"
            or coordinates.dtype.itemsize != 8
            or not np.isfinite(coordinates).all()
            or self.wcs is None
            or type(self.wcs) is not _reference.Wcsprm
            or self.naxis != 2
            or self.has_distortion
            or list(self.wcs.ctype) != ["RA---TAN", "DEC--TAN"]
        ):
            return None
        # This is the same captured C initialization stage as the reference
        # transform. Propagate its failure once, preserving its state/error.
        _WCS_SET(self.wcs)
        try:
            if not _serialization_is_state_safe(self.wcs):
                return None
            if (
                self.wcs.lng != 0
                or self.wcs.lat != 1
                or [str(unit) for unit in self.wcs.cunit] != ["deg", "deg"]
                or self.wcs.get_pv()
                or self.wcs.get_ps()
                or self.wcs.cel.offset
                or self.wcs.cel.phi0 != 0
                or self.wcs.cel.theta0 != 90
                or self.wcs.lonpole != 180
                or not 0 <= self.wcs.cel.euler[0] <= 360
                or abs(self.wcs.crval[1]) > 80
            ):
                return None
            # WCSLIB can hide DSS/WAT/TPD models behind plain TAN ctype and
            # empty PV/PS lists. Its serialization includes active distortion
            # records; inspect keyword slots rather than value/comment text.
            if not _serialized_model_has_no_distortion(_WCS_TO_HEADER(self.wcs, relax=True)):
                return None
            with np.errstate(all="ignore"):
                matrix = self.wcs.get_cdelt()[:, None] * self.wcs.get_pc()
            maximum = np.max(np.abs(matrix))
            if not np.isfinite(matrix).all() or maximum > 1:
                return None
            determinant = matrix[0, 0] * matrix[1, 1] - matrix[0, 1] * matrix[1, 0]
            minimum_scale = abs(determinant) / (2 * maximum) if maximum else 0
            if (
                not np.isfinite(matrix).all()
                or maximum > 1
                or minimum_scale < (1e-4 if inverse else 1e-5)
                or maximum * maximum / abs(determinant) > 100
                or np.max(np.abs(self.wcs.crpix)) > 1e8
                or abs(self.wcs.cel.prj.r0 - 180 / np.pi) > 1e-12
            ):
                return None
            state = np.concatenate(
                (
                    matrix.ravel(),
                    self.wcs.crpix,
                    [
                        self.wcs.cel.euler[0],
                        self.wcs.cel.euler[3],
                        self.wcs.cel.euler[4],
                        self.wcs.cel.prj.r0,
                    ],
                )
            )
            if not np.isfinite(state).all():
                return None
        except Exception:
            return None
        return np.require(coordinates, dtype=np.float64, requirements=["C", "A"]), state

    def _all_pix2world(self, pixcrd, origin):
        snapshot = self._tan_snapshot(pixcrd, origin, False)
        if snapshot is not None:
            result = _native.tan_transform(*snapshot, origin, False)
            if result is not None:
                # WCSBase temporarily shifts an origin-0 C input in place and
                # shifts it back. The roundtrip can alter low floating bits.
                # Preserve that observable state only for buffers the reference
                # uses directly; its conversion copies the other forms.
                if (
                    origin == 0
                    and pixcrd.flags.c_contiguous
                    and pixcrd.flags.aligned
                    and pixcrd.flags.writeable
                    and pixcrd.dtype == np.dtype("float64")
                ):
                    pixcrd += 1.0
                    pixcrd -= 1.0
                _record("wcs.WCS.all_pix2world", "rust")
                return np.array(result, dtype=np.float64, order="C", copy=True)
        _record("wcs.WCS.all_pix2world", "astropy", "outside fast domain")
        return super()._all_pix2world(pixcrd, origin)

    def _all_world2pix(self, world, origin, tolerance, maxiter, adaptive, detect_divergence, quiet):
        snapshot = self._tan_snapshot(world, origin, True)
        if snapshot is not None:
            result = _native.tan_transform(*snapshot, origin, True)
            if result is not None:
                _record("wcs.WCS.all_world2pix", "rust")
                return np.array(result, dtype=np.float64, order="C", copy=True)
        _record("wcs.WCS.all_world2pix", "astropy", "outside fast domain")
        return super()._all_world2pix(
            world, origin, tolerance, maxiter, adaptive, detect_divergence, quiet
        )


_bind_exports(__name__, "wcs", ("WCS",))
_bind_exports(__name__, "utils", ())
