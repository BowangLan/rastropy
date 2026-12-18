"""Astropy coordinates with guarded fused Rust spherical catalog operations."""

import sys as _sys
from pathlib import Path as _Path

import astropy.coordinates as _reference
import numpy as np
from astropy import units as _u
from astropy.coordinates import *  # noqa: F403
from astropy.coordinates import (
    ICRS as _ICRS,
)
from astropy.coordinates import (
    Angle as _Angle,
)
from astropy.coordinates import (
    CartesianRepresentation as _Cartesian,
)
from astropy.coordinates import (
    Galactic as _Galactic,
)
from astropy.coordinates import (
    Latitude as _Latitude,
)
from astropy.coordinates import (
    Longitude as _Longitude,
)
from astropy.coordinates import (
    SkyCoord as _SkyCoord,
)
from astropy.coordinates import (
    SphericalRepresentation as _Spherical,
)
from astropy.coordinates import (
    UnitSphericalRepresentation as _UnitSpherical,
)
from astropy.coordinates import (
    frame_transform_graph as _graph,
)
from astropy.coordinates.sky_coordinate import SkyCoordInfo as _SkyCoordInfo
from astropy.coordinates.transformations import DynamicMatrixTransform as _DynamicMatrix

from rastropy import _native
from rastropy._compat import bind_local_exports as _bind_exports
from rastropy._compat import cache_loaded_aliases as _cache_aliases
from rastropy._config import acceleration_enabled as _enabled
from rastropy._config import record_dispatch as _record

from . import _batch, _format, _separation
from ._batch import concatenate as concatenate
from ._solar import get_body as get_body
from ._solar import get_sun as get_sun
from .matching import match_coordinates_sky, search_around_3d, search_around_sky

_cache_aliases(_reference)
__all__ = [name for name in dir(_reference) if not name.startswith("_")]
_DEFAULT_ERR = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
_FRAMES = {"icrs": _ICRS, "galactic": _Galactic}
# Accept only the reference's ordinary, data-independent matrix paths. Inspect
# the graph before evaluating any basis so custom nonlinear paths are untouched.
# Snapshot identities only. Evaluating either basis here would touch the
# angle unit cache before the caller has even constructed a coordinate.
_TRANSFORMS, _FINGERPRINTS = {}, {}
_KNOWN_NAMES = {"icrs_to_fk5", "fk5_to_icrs", "fk5_to_gal", "_gal_to_fk5"}


def _fingerprint(transform):
    if transform is None or len(transform.transforms) != 2:
        return None
    result = []
    for step in transform.transforms:
        if type(step) is not _DynamicMatrix:
            return None
        fn = step.matrix_func
        code = getattr(fn, "__code__", None)
        module = _sys.modules.get(getattr(fn, "__module__", ""))
        if (
            code is None
            or fn.__name__ not in _KNOWN_NAMES
            or code.co_name != fn.__name__
            or module is None
            or not fn.__module__.startswith("astropy.coordinates.builtin_frames.")
            or getattr(module, fn.__name__, None) is not fn
            or _Path(code.co_filename).resolve() != _Path(module.__file__).resolve()
        ):
            return None
        result.append((step, fn, code))
    return tuple(result)


def _matrix_for(source, dest):
    basis = source(_Cartesian(np.eye(3), unit=_u.one)).transform_to(dest())
    return np.ascontiguousarray(basis.cartesian.xyz.value).reshape(-1)


for _source, _dest in ((_ICRS, _Galactic), (_Galactic, _ICRS)):
    _key = (_source, _dest)
    _transform = _graph.get_transform(*_key)
    _finger = _fingerprint(_transform)
    if _finger is not None:
        _TRANSFORMS[_key] = _transform
        _FINGERPRINTS[_key] = _finger


def _trusted_rotation(key):
    current = _graph.get_transform(*key)
    return (
        current is not None
        and key in _TRANSFORMS
        and getattr(_TRANSFORMS[key], "transforms", None) == current.transforms
        and _fingerprint(current) == _FINGERPRINTS.get(key)
    )


def _identity_self_transform(frame):
    transform = _graph.get_transform(type(frame), type(frame))
    return transform is not None and not transform.transforms


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))


def _angles(values, maximum=None):
    if not _enabled() or np.geterr() != _DEFAULT_ERR:
        return None
    allowed = (np.ndarray, float, np.float64, _u.Quantity, _Angle, _Longitude, _Latitude)
    if any(type(v) not in allowed for v in values):
        return None
    if maximum is not None and any(getattr(v, "size", 1) > maximum for v in values):
        return None
    units = [isinstance(v, _u.Quantity) for v in values]
    if any(units) and not all(units):
        return None
    arrays = []
    for value in values:
        if isinstance(value, _u.Quantity):
            if type(value) not in (_u.Quantity, _Angle, _Longitude, _Latitude):
                return None
            if not value.unit.is_equivalent(_u.rad, equivalencies=None):
                return None
            # Dispatch probing must not duplicate reference overflow warnings.
            with np.errstate(all="ignore"):
                value = value.to_value(_u.rad, equivalencies=None)
        if type(value) not in (np.ndarray, float, np.float64):
            return None
        value = np.asarray(value)
        if value.dtype != np.dtype("float64"):
            return None
        arrays.append(value)
    try:
        arrays = np.broadcast_arrays(*arrays)
    except ValueError:
        return None
    if arrays[0].size < 256 or (maximum is not None and arrays[0].size > maximum):
        return None
    if any(not np.isfinite(v).all() or np.max(np.abs(v)) > 4 * np.pi for v in arrays):
        return None
    if any(np.max(np.abs(arrays[i])) > np.pi / 2 for i in range(1, len(arrays), 2)):
        return None
    return arrays, all(units)


def _angle_operation(lon1, lat1, lon2, lat2, position):
    inputs = _angles((lon1, lat1, lon2, lat2), maximum=32768 if position else 131072)
    if inputs is None:
        return None
    arrays, quantity = inputs
    result = _native.angle_pairs(
        *(np.require(v.reshape(-1), dtype=np.float64, requirements=["C", "A"]) for v in arrays),
        position,
    )
    if result is None:
        return None
    result = result.reshape(arrays[0].shape)
    if position:
        result = _Angle(result, _u.rad).wrap_at(360 * _u.deg)
    elif quantity:
        result = _u.Quantity(result, _u.rad, copy=False)
    return result


def angular_separation(lon1, lat1, lon2, lat2):
    """Vincenty separation with fused native arithmetic on finite float64 catalogs."""
    result = _angle_operation(lon1, lat1, lon2, lat2, False)
    if result is not None:
        _record("coordinates.angular_separation", "rust")
        return result
    _record("coordinates.angular_separation", "astropy", "outside fast domain")
    return _reference.angular_separation(lon1, lat1, lon2, lat2)


def position_angle(lon1, lat1, lon2, lat2):
    """Position angle; poorly conditioned orientations retain reference arithmetic."""
    result = _angle_operation(lon1, lat1, lon2, lat2, True)
    if result is not None:
        _record("coordinates.position_angle", "rust")
        return result
    _record("coordinates.position_angle", "astropy", "outside fast domain")
    return _reference.position_angle(lon1, lat1, lon2, lat2)


def _unit_data(coord):
    if type(coord) not in (_SkyCoord, SkyCoord):
        return None
    data = coord.data
    if (
        type(coord.frame) not in (_ICRS, _Galactic)
        or type(data) is not _UnitSpherical
        or data.differentials
        or coord._extra_frameattr_names
        or type(data.lon) is not _Longitude
        or type(data.lat) is not _Latitude
    ):
        return None
    return data.lon, data.lat


class _CompatibleSkyCoordInfo(_SkyCoordInfo):
    def _represent_as_dict(self):
        result = super()._represent_as_dict()
        if type(self._parent) is SkyCoord:
            # Write the reference class tag so vanilla Astropy can deserialize
            # these files without changing its secure class allowlist.
            result["__class__"] = "astropy.coordinates.sky_coordinate.SkyCoord"
        return result


class SkyCoord(_SkyCoord):
    """SkyCoord subclass accelerating plain ICRS/Galactic direction catalogs.

    Supports degree columns, direction batches and ICRS decimal or sexagesimal text.
    Distances, motions, auxiliary frame attributes, masks, other frames and
    custom transform graphs retain the reference transformation methods.
    """

    info = _CompatibleSkyCoordInfo()

    def __init__(self, *args, copy=True, **kwargs):
        if type(self) is SkyCoord and copy is True:
            combined = _batch.construct(args, kwargs)
            if combined is not None:
                super().__init__(combined, copy=False)
                return
        if (
            type(self) is SkyCoord
            and copy is True
            and len(args) == 1
            and "unit" in kwargs
            and type(args[0]) in (list, tuple, np.ndarray)
            and _enabled()
        ):
            from rastropy._coordinate_text import prepare

            columns = prepare(args[0], kwargs)
            if columns is not None:
                args = columns
        super().__init__(*args, copy=copy, **kwargs)

    def to_string(self, style="decimal", **kwargs):
        """Format a catalog in decimal, dms or hmsdms style."""
        if type(self) is SkyCoord:
            return _format.sky_string(self, style, kwargs)
        return super().to_string(style, **kwargs)

    def __array_function__(self, function, types, args, kwargs):
        if type(self) is SkyCoord:
            result = _batch.combine(self, function, args, kwargs)
            if result is not None:
                return result
        return super().__array_function__(function, types, args, kwargs)

    def match_to_catalog_sky(self, catalogcoord, nthneighbor=1):
        """Match positions on the sky, reusing Astropy's cached catalogue tree."""
        if type(catalogcoord) not in (SkyCoord, _SkyCoord):
            return super().match_to_catalog_sky(catalogcoord, nthneighbor)
        return match_coordinates_sky(self, catalogcoord, nthneighbor, storekdtree="_kdtree_sky")

    def search_around_sky(self, searcharoundcoords, seplimit):
        """Find sky neighbours with scalar or per-source angular limits."""
        return search_around_sky(searcharoundcoords, self, seplimit, storekdtree="_kdtree_sky")

    def search_around_3d(self, searcharoundcoords, distlimit):
        """Find neighbours with scalar or per-source physical distance limits."""
        return search_around_3d(searcharoundcoords, self, distlimit, storekdtree="_kdtree_3d")

    def __setitem__(self, item, value):
        if type(self) is SkyCoord and type(value) is _SkyCoord:
            # Reference-tagged ECSV and forwarded APIs return Astropy SkyCoord.
            # Normalize only that exact counterpart; retain subclass failures.
            value = SkyCoord(value)
        return super().__setitem__(item, value)

    def transform_to(self, frame, merge_attributes=True):
        original_frame = frame
        if (
            type(self) is SkyCoord
            and type(frame) is _reference.GCRS
            and type(merge_attributes) is bool
            and self.size >= 256
            and _enabled()
        ):
            from rastropy import _apparent

            result = _apparent.direct(self, frame)
            if result is not None:
                return result
        target = _FRAMES.get(frame) if type(frame) is str else frame
        if target is _ICRS or target is _Galactic:
            target = target()
        data = _unit_data(self) if type(self) is SkyCoord else None
        if (
            type(merge_attributes) is bool
            and data is not None
            and self.size >= 8192
            and type(target) in (_ICRS, _Galactic)
            and target.representation_type is _Spherical
            and not target.has_data
            and (_key := (type(self.frame), type(target))) in _TRANSFORMS
            and _trusted_rotation(_key)
        ):
            inputs = _angles(data)
            if inputs is not None:
                arrays, _ = inputs
                rotated = _native.rotate_spherical(
                    *(
                        np.require(v.reshape(-1), dtype=np.float64, requirements=["C", "A"])
                        for v in arrays
                    ),
                    _matrix_for(*_key),
                )
                if rotated is not None:
                    lon, lat, near_pole = rotated
                    if near_pole.any():
                        # Built-in rotations are pointwise. Use Astropy only for
                        # poorly conditioned or wrap-boundary longitudes, retaining bulk speed.
                        subset = self.reshape(-1)[near_pole]
                        reference = _SkyCoord.transform_to(
                            subset, original_frame, merge_attributes=merge_attributes
                        )
                        lon[near_pole] = reference.spherical.lon.to_value(_u.rad)
                        lat[near_pole] = reference.spherical.lat.to_value(_u.rad)
                        _record(
                            "coordinates.SkyCoord.transform_to",
                            "astropy",
                            "sensitive output subset",
                        )
                    lon, lat = lon.reshape(arrays[0].shape), lat.reshape(arrays[0].shape)
                    representation = _UnitSpherical(lon * _u.rad, lat * _u.rad)
                    _record("coordinates.SkyCoord.transform_to", "rust")
                    return self.__class__(type(target)(representation))
        _record("coordinates.SkyCoord.transform_to", "astropy", "outside fast domain")
        return super().transform_to(original_frame, merge_attributes=merge_attributes)

    def spherical_offsets_to(self, tocoord):
        """Return angular offsets from a fixed direction or matching directions."""
        from rastropy import _sky_offsets

        if _SkyCoord.spherical_offsets_to is _sky_offsets._ORIGINAL:
            result = _sky_offsets.run(self, tocoord)
            if result is not None:
                return result
        return super().spherical_offsets_to(tocoord)

    def separation(self, other, *, origin_mismatch="warn"):
        left, right = _unit_data(self), _unit_data(other)
        if (
            type(self) is SkyCoord
            and left is not None
            and right is not None
            and type(self.frame) is type(other.frame)
            and _identity_self_transform(self.frame)
            and type(origin_mismatch) is str
            and origin_mismatch in ("warn", "error", "ignore")
        ):
            if all(component.unit is _u.deg for component in (*left, *right)):
                args = self.frame._prepare_unit_sphere_coords(other, origin_mismatch)
                result = _separation.degrees(*args)
                if result is None:
                    _record("coordinates.SkyCoord.separation", "astropy", "outside fast domain")
                    result = _reference.baseframe.angular_separation(*args)
                return _Angle(result, unit=_u.deg)
            result = _angle_operation(*left, *right, False)
            if result is not None:
                _record("coordinates.SkyCoord.separation", "rust")
                return _Angle(result, unit=_u.deg)
        _record("coordinates.SkyCoord.separation", "astropy", "outside fast domain")
        return self.frame.separation(other, origin_mismatch=origin_mismatch)

    def position_angle(self, other):
        left, right = _unit_data(self), _unit_data(other)
        if (
            left is not None
            and right is not None
            and type(self.frame) is type(other.frame)
            and _identity_self_transform(self.frame)
        ):
            result = _angle_operation(*left, *right, True)
            if result is not None:
                _record("coordinates.SkyCoord.position_angle", "rust")
                return result
        _record("coordinates.SkyCoord.position_angle", "astropy", "outside fast domain")
        return self.frame.position_angle(other)


_bind_exports(__name__, "sky_coordinate", ("SkyCoord",))

_bind_exports(__name__, "funcs", ("concatenate", "get_sun"))
_bind_exports(__name__, "solar_system", ("get_body",))
