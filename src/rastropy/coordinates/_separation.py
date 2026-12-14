"""Vincenty separation after Astropy has prepared the spherical components."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy import units as u
from astropy.coordinates import Angle, Latitude, Longitude, angular_separation, baseframe

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_TILE = 65536
_RAD = np.pi / 180
_KERNELS = {n: getattr(_native, "vincenty_f" + str(8 * n), None) for n in (4, 8)}
_NORMALIZE = Angle._convert_unit_to_angle_unit
_ACTIVE = ContextVar("rastropy_degree_separation", default=None)
_BINDINGS = tuple(
    (owner, name, getattr(owner, name))
    for owner, names in [
        (np, ("sin", "cos", "arctan2", "hypot", "subtract", "multiply")),
        (Angle, ("_convert_unit_to_angle_unit", "_set_unit")),
        (Longitude, ("__array_ufunc__", "__sub__", "__array_finalize__", "info")),
        (Latitude, ("__array_ufunc__", "__array_finalize__", "info")),
        (u.Quantity, ("to_value", "__array_ufunc__")),
        (u.UnitBase, ("_to", "get_converter")),
    ]
    for name in names
)


def _pair(lon, lat):
    from ._batch import _plain_metadata, _validated

    if type(lon) is not Longitude or type(lat) is not Latitude:
        return None
    for component in (lon, lat):
        if component.unit is not u.deg:
            return None
        info = vars(component).get("info")
        if info is not None and (
            type(info) is not type(type(component).info) or not _plain_metadata(info._attrs)
        ):
            return None
    x, y = np.asarray(lon), np.asarray(lat)
    if _validated(x, y, False) is None:
        return None
    return x, y


def _terms(lon1, lat1, lon2, lat2, dtype, kernel):
    # Subtract in degrees before converting. The input latitude ufuncs
    # must run at their own precision even when the eventual result is f64.
    delta = (lon2 - lon1) * _RAD
    b1 = lat1 * _RAD
    b2 = lat2 * _RAD
    return kernel(
        np.ascontiguousarray(np.sin(delta), dtype=dtype),
        np.ascontiguousarray(np.cos(delta), dtype=dtype),
        np.ascontiguousarray(np.sin(b1), dtype=dtype),
        np.ascontiguousarray(np.cos(b1), dtype=dtype),
        np.ascontiguousarray(np.sin(b2), dtype=dtype),
        np.ascontiguousarray(np.cos(b2), dtype=dtype),
    )


def degrees(lon1, lat1, lon2, lat2):
    """Return a radian Quantity, or None to run the original implementation."""
    if (
        not acceleration_enabled()
        or (
            baseframe.angular_separation is not angular_separation
            and baseframe.angular_separation is not _ACTIVE.get()
        )
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or np.geterr() != dict(divide="warn", over="warn", under="ignore", invalid="warn")
        or any(getattr(owner, name, None) is not value for owner, name, value in _BINDINGS)
    ):
        return None
    # Cosmology adds a redshift-only equivalency which cannot act on these
    # quantities. Other equivalencies can affect the dimensionless terms.
    registry = u.get_current_unit_registry()
    if registry.equivalencies:
        module = sys.modules.get("astropy.cosmology.units")
        redshift = getattr(module, "redshift", None)
        if redshift is None or any(
            src is not redshift or dst is not None or forward is not inverse
            for src, dst, forward, inverse in registry.equivalencies
        ):
            return None
    if u.deg._to(u.rad) != _RAD:
        return None
    left = _pair(lon1, lat1)
    if left is None:
        return None
    right = _pair(lon2, lat2)
    if right is None:
        return None
    x, y = left
    a, b = right
    if x.shape != a.shape and x.ndim and a.ndim:
        return None
    width = max(x.itemsize, a.itemsize)
    kernel = _KERNELS[width]
    if kernel is None or getattr(_native, kernel.__name__, None) is not kernel:
        return None
    dtype = np.float64 if width == 8 else np.float32
    out = np.empty(x.shape or a.shape, dtype=dtype)
    flat = out.reshape(-1)
    x, y, a, b = (v.reshape(-1) for v in (x, y, a, b))
    for lo in range(0, flat.size, _TILE):
        tile = slice(lo, lo + _TILE)
        first = slice(None) if x.size == 1 else tile
        second = slice(None) if a.size == 1 else tile
        v, w, z = _terms(x[first], y[first], a[second], b[second], dtype, kernel)
        np.hypot(v, w, out=v)
        np.arctan2(v, z, out=flat[tile])
    # Each of the two longitude subtractions normalizes the degree unit twice.
    for _ in range(4):
        _NORMALIZE(u.deg)
    record_dispatch("coordinates.SkyCoord.separation", "rust", "degree Vincenty")
    return u.Quantity(out, unit=u.rad, copy=False)


@contextmanager
def scope():
    # SkyCoord forwards to its frame. Replace only the numerical helper
    # reached after transformations and origin-mismatch policy have run.
    if baseframe.angular_separation is not angular_separation:
        yield
        return

    @wraps(angular_separation)
    def dispatch(lon1, lat1, lon2, lat2):
        if (
            _ACTIVE.get() is dispatch
            and threading.current_thread() is threading.main_thread()
            and baseframe.angular_separation is dispatch
        ):
            result = degrees(lon1, lat1, lon2, lat2)
            if result is not None:
                return result
        return angular_separation(lon1, lat1, lon2, lat2)

    token = _ACTIVE.set(dispatch)
    try:
        baseframe.angular_separation = dispatch
        yield
    finally:
        if baseframe.angular_separation is dispatch:
            baseframe.angular_separation = angular_separation
        _ACTIVE.reset(token)
