"""Cached nearest matches and sparse radius searches with Astropy's frames and units.

Preparation and result conventions follow Astropy 7.2.4 coordinates/matching.py.
See LICENSE for attribution. The spatial hash is local to one call.
"""

import functools
import weakref

import astropy
import erfa
import numpy as np
import scipy
from astropy import units as u
from astropy.coordinates import (
    ICRS,
    Angle,
    Distance,
    Galactic,
    Latitude,
    Longitude,
    SphericalRepresentation,
    UnitSphericalRepresentation,
)
from astropy.coordinates import (
    SkyCoord as _Original,
)
from astropy.coordinates import (
    angular_separation as _separation,
)
from astropy.coordinates import (
    matching as _reference,
)
from astropy.coordinates.matching import (
    CoordinateMatchResult,
    CoordinateSearchResult,
    match_coordinates_3d,
)
from scipy.spatial import KDTree

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch, use_backend

__all__ = [
    "CoordinateMatchResult",
    "CoordinateSearchResult",
    "match_coordinates_3d",
    "match_coordinates_sky",
    "search_around_3d",
    "search_around_sky",
]
_ANGULAR = (u.rad, u.deg, u.arcmin, u.arcsec, u.mas)
_LENGTH = (u.m, u.km, u.au, u.pc, u.kpc, u.Mpc, u.Gpc)
_SKY = _reference.search_around_sky
_SPACE = _reference.search_around_3d
_TREE = _reference._get_cartesian_kdtree
_POINT = KDTree.query_ball_point
_BALL = KDTree.query_ball_tree
_KERNEL = _native.sparse_radius_pairs
_MATCH = _reference.match_coordinates_sky
_QUERY = KDTree.query
_FINITE = _native.finite_sky_catalog
_DIRECTION_UNITS = (*_ANGULAR, u.hourangle)
_IMMUTABLE = weakref.WeakKeyDictionary()


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))


def _unit_in(unit, choices):
    return any(unit is standard for standard in choices)


def _bytes_owner(angle):
    # A read-only view of mutable storage is insufficient. Require full,
    # contiguous coverage of one immutable bytes object, with no re-offset.
    owner = angle.base
    if type(owner) is np.ndarray and type(owner.base) is bytes and len(owner.base) == angle.nbytes:
        return owner.base
    return None


def _cached_sky_tree(query, catalog, k, key):
    from . import SkyCoord, _identity_self_transform, _unit_data

    if (
        not acceleration_enabled()
        or type(key) is not str
        or not key
        or type(k) is not int
        or not 1 <= k <= 8
        or type(query) not in (SkyCoord, _Original)
        or type(catalog) not in (SkyCoord, _Original)
    ):
        return None
    # Look without creating a cache on a miss. Astropy owns the entire first
    # call, including any failure before the tree is installed.
    tree = catalog.frame.__dict__.get("cache", {}).get(key)
    if (
        type(tree) is not KDTree
        or tree.m != 3
        or tree.n != catalog.size
        or tree.boxsize is not None
        or tree.__dict__
        or catalog.ndim != 1
        or catalog.size < 2048
        or query.ndim > 1
        or type(query.frame) is not type(catalog.frame)
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or scipy.__version__ != "1.18.1"
        or np.geterr() != dict(divide="warn", over="warn", under="ignore", invalid="warn")
        or _reference.match_coordinates_sky is not _MATCH
        or _reference.match_coordinates_3d is not match_coordinates_3d
        or _reference._get_cartesian_kdtree is not _TREE
        or KDTree.query is not _QUERY
        or getattr(_native, "finite_sky_catalog", None) is not _FINITE
    ):
        return None
    columns = _unit_data(catalog)
    source = _unit_data(query)
    if columns is None or source is None or not _identity_self_transform(catalog.frame):
        return None
    for angle in (*columns, *source):
        if (
            angle.dtype != np.float64
            or angle.dtype.metadata is not None
            or not angle.flags.aligned
            or not angle.flags.c_contiguous
            or not _unit_in(angle.unit, _DIRECTION_UNITS)
        ):
            return None
    lon, lat = columns
    x, y = _bytes_owner(lon), _bytes_owner(lat)
    if x is not None and y is not None:
        previous = _IMMUTABLE.get(tree)
        if previous is not None and previous[0] is x and previous[1] is y:
            return tree, "cache"
    if not _FINITE(lon.view(np.ndarray), lat.view(np.ndarray)):
        return None
    if x is not None and y is not None:
        # Retain neither coordinates nor tree. Replacing either backing
        # object invalidates the proof even if a stale tree is reused.
        _IMMUTABLE[tree] = (x, y)
    return tree, "rust"


@functools.wraps(_MATCH, assigned=("__doc__", "__annotations__"))
def match_coordinates_sky(matchcoord, catalogcoord, nthneighbor=1, storekdtree="kdtree_sky"):
    name = "coordinates.match_coordinates_sky"
    cached = _cached_sky_tree(matchcoord, catalogcoord, nthneighbor, storekdtree)
    if cached is None:
        record_dispatch(name, "astropy", "reference sky match")
        with use_backend("astropy"):
            return _reference.match_coordinates_sky(
                matchcoord, catalogcoord, nthneighbor, storekdtree
            )

    tree, backend = cached
    record_dispatch(name, backend, "finite unit sphere with cached KDTree")
    # Same-frame transforms are identities. Use the original unit-sphere
    # ufunc and separation function without populating either caller's cache.
    query, catalog = matchcoord.data, catalogcoord.data
    # For UnitSphericalRepresentation, catalog.cartesian.x.unit is u.one.
    # Do not materialize the entire catalogue just to discover this unit.
    flat = erfa.ufunc.s2c(query.lon, query.lat).reshape(-1, 3)
    if np.isnan(flat.value).any():
        raise ValueError("Matching coordinates cannot contain NaN entries.")
    distance, idx = tree.query(flat, nthneighbor)
    if nthneighbor > 1:
        distance, idx = distance[:, -1], idx[:, -1]
    angle = Angle(_separation(catalog.lon[idx], catalog.lat[idx], query.lon, query.lat), unit=u.deg)
    shape = query.shape
    return CoordinateMatchResult(idx.reshape(shape), angle, distance.reshape(shape) * u.one)


def _eligible(c1, c2, limit, store, sky):
    from . import SkyCoord, _identity_self_transform

    if (
        not acceleration_enabled()
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or scipy.__version__ != "1.18.1"
        or np.dtype(int).itemsize != 8
        or np.geterr() != dict(divide="warn", over="warn", under="ignore", invalid="warn")
        or type(store) not in (str, bool)
        or store == ""
        or type(limit) not in (u.Quantity, Angle, Distance)
        or limit.dtype != np.float64
        or limit.dtype.metadata is not None
        or not _unit_in(limit.unit, _ANGULAR if sky else _LENGTH)
        or type(c1) not in (SkyCoord, _Original)
        or type(c2) not in (SkyCoord, _Original)
        or type(c1.frame) not in (ICRS, Galactic)
        or type(c2.frame) is not type(c1.frame)
        or c1.ndim != 1
        or c2.ndim != 1
        or not 32 <= c1.size <= 5_000_000
        or not 1 <= c2.size <= 5_000_000
        or limit.shape not in ((), c1.shape)
        or not _identity_self_transform(c1.frame)
        or _reference._get_cartesian_kdtree is not _TREE
        or KDTree.query_ball_point is not _POINT
        or KDTree.query_ball_tree is not _BALL
        or getattr(_native, "sparse_radius_pairs", None) is not _KERNEL
    ):
        return False
    for c in (c1, c2):
        data = c.frame.data
        if (
            type(data) not in (UnitSphericalRepresentation, SphericalRepresentation)
            or data.differentials
            or c._extra_frameattr_names
            or type(data.lon) is not Longitude
            or type(data.lat) is not Latitude
            or data.lon.dtype != np.float64
            or data.lat.dtype != np.float64
            or not np.isfinite(data.lon.value).all()
            or not np.isfinite(data.lat.value).all()
        ):
            return False
        if type(data) is SphericalRepresentation:
            if (
                type(data.distance) not in (Distance, u.Quantity)
                or data.distance.dtype != np.float64
                or not _unit_in(data.distance.unit, _LENGTH)
                or not np.isfinite(data.distance.value).all()
                or not (np.abs(data.distance.value) <= 1e60).all()
            ):
                return False
        elif not sky:
            return False
    if store:
        cached = c2.frame.__dict__.get("cache", {}).get(
            store if sky or store is not True else "kdtree"
        )
        if cached is not None and (
            type(cached) is not KDTree
            or cached.m != 3
            or cached.n != c2.size
            or cached.boxsize is not None
            or cached.__dict__
        ):
            return False
    values = limit.view(np.ndarray)
    return np.isfinite(values).all() and (values >= 0.0).all() and (values <= 1e90).all()


def _positions(frame, unit=None):
    xyz = frame.cartesian.xyz
    if unit is not None:
        xyz = xyz.to(unit)
    return np.ascontiguousarray(xyz.value.T, dtype=np.float64)


def _prepare(a, b, store, sky):
    if sky:
        a = a.transform_to(b)
        query = a.realize_frame(a.data.represent_as(UnitSphericalRepresentation))
        points = _positions(query)
        if store and b.cache.get(store):
            tree = b.cache[store]
        else:
            catalog = b.realize_frame(b.data.represent_as(UnitSphericalRepresentation))
            tree = _TREE(catalog, store)
            if store:
                b.cache["kdtree" if store is True else store] = tree
        return a, tree, points, u.rad
    tree = _TREE(b, store)
    unit = b.cartesian.x.unit
    a = a.transform_to(b)
    return a, tree, _positions(a, unit), unit


def _radius(item, sky, unit):
    if sky:
        return (2 * np.sin(Angle(0.5 * item))).value
    return item.to_value(unit)


def _indices(points, tree, limit, unit, sky):
    radii = np.ascontiguousarray(limit.to_value(unit))
    # Same-unit Quantity conversion can preserve a contiguous view starting
    # at an odd byte offset. Rust requires alignment before forming a slice.
    if not radii.flags.aligned:
        radii = radii.copy()
    order = tree.indices if not limit.isscalar else np.empty(0, dtype=np.int64)
    result = _KERNEL(points.reshape(-1), tree.data.reshape(-1), radii, order, sky)
    # Delegate the entire original call when no grid was built or a
    # scalar tree-to-tree comparison is too close to decide.
    if result is None:
        return None
    left, right, uncertain = result
    if len(uncertain):
        if limit.isscalar or len(uncertain) == len(points):
            return None
        # Recompute the precise scalar conversion and preserve SciPy's
        # unsorted traversal order. Replace each ambiguous row in full.
        more_left = []
        more_right = []
        for i in uncertain:
            matches = tree.query_ball_point(points[i], _radius(limit[i], sky, unit))
            more_left.extend([i] * len(matches))
            more_right.extend(matches)
        if more_left:
            left = np.concatenate((left, np.asarray(more_left, dtype=int)))
            right = np.concatenate((right, np.asarray(more_right, dtype=int)))
            permutation = left.argsort(kind="stable")
            return left[permutation], right[permutation], len(uncertain)
    return left.copy(), right.copy(), len(uncertain)


def _search(a, b, limit, store, sky):
    name = "coordinates.search_around_sky" if sky else "coordinates.search_around_3d"
    reference = _reference.search_around_sky if sky else _reference.search_around_3d
    if reference is (_SKY if sky else _SPACE) and _eligible(a, b, limit, store, sky):
        transformed, tree, points, unit = _prepare(a, b, store, sky)
        result = _indices(points, tree, limit, unit, sky)
        if result is not None:
            i, j, repairs = result
            record_dispatch(name, "rust", "boundary repair" if repairs else "sparse radius pairs")
            first, second = transformed[i], b[j]
            # Use the original frame method for the same output bits as
            # Astropy, even for a Rastropy SkyCoord with fused separation.
            angular = first.frame.separation(second)
            try:
                physical = first.frame.separation_3d(second)
            except ValueError:
                if not sky:
                    raise
                physical = 2 * np.sin(0.5 * angular)
            return CoordinateSearchResult(i, j, angular, physical)
    record_dispatch(name, "astropy", "reference radius search")
    # The reference indexes SkyCoord objects and then calls separation on
    # the slices. A Rastropy subclass must not re-enter the fused angular
    # kernel here, since the fallback promises reference rounding.
    from . import SkyCoord

    if type(a) is SkyCoord or type(b) is SkyCoord:
        with use_backend("astropy"):
            return reference(a, b, limit, store)
    return reference(a, b, limit, store)


@functools.wraps(_SKY, assigned=("__doc__", "__annotations__"))
def search_around_sky(coords1, coords2, seplimit, storekdtree="kdtree_sky"):
    return _search(coords1, coords2, seplimit, storekdtree, True)


@functools.wraps(_SPACE, assigned=("__doc__", "__annotations__"))
def search_around_3d(coords1, coords2, distlimit, storekdtree="kdtree_3d"):
    return _search(coords1, coords2, distlimit, storekdtree, False)
