"""Share observer positions across simultaneous measurements at a fixed site."""

import sys

import astropy.coordinates as coord
import erfa
import numpy as np
from astropy import constants as const
from astropy import units as u
from astropy.coordinates import (
    CIRS,
    GCRS,
    HCRS,
    ICRS,
    ITRS,
    CartesianRepresentation,
    EarthLocation,
    SkyCoord,
    UnitSphericalRepresentation,
    frame_transform_graph,
    solar_system_ephemeris,
)
from astropy.coordinates.builtin_frames import icrs_cirs_transforms as ic
from astropy.coordinates.builtin_frames import intermediate_rotation_transforms as rotation
from astropy.coordinates.erfa_astrom import ErfaAstrom, erfa_astrom
from astropy.coordinates.transformations import (
    AffineTransform,
    FunctionTransformWithFiniteDifference,
)
from astropy.time import Time, TimeDelta, formats

from rastropy._config import record_dispatch

from . import _scales as scale

_SITE = EarthLocation.get_itrs
_METHODS = (ErfaAstrom.apco, ErfaAstrom.apcs, Time._get_delta_ut1_utc)
_CONSTANTS = (coord.ICRS, coord.HCRS, coord.GCRS, coord.UnitSphericalRepresentation)
_REQUIRED = ("epv00", "c2i06a", "sp00", "pom00", "era00", "apcs", "apco", "pnm06a")
_ERFA = tuple((getattr(erfa, k), getattr(erfa.ufunc, k)) for k in _REQUIRED)
_COMMON = (ITRS, CIRS, rotation.itrs_to_cirs)
_CHAINS = {
    "barycentric": (
        (ITRS, GCRS, (_COMMON, (CIRS, GCRS, rotation.cirs_to_gcrs))),
        (GCRS, ICRS, ((GCRS, ICRS, ic.gcrs_to_icrs),)),
    ),
    "heliocentric": (
        (ITRS, HCRS, (_COMMON, (CIRS, ICRS, ic.cirs_to_icrs), (ICRS, HCRS, ic.icrs_to_hcrs))),
    ),
}


def _standard_graph(kind):
    for start, end, required in _CHAINS[kind]:
        transform = frame_transform_graph.get_transform(start, end)
        if transform is None or len(transform.transforms) != len(required):
            return False
        for part, (a, b, fn) in zip(transform.transforms, required, strict=True):
            if part.fromsys is not a or part.tosys is not b:
                return False
            if b is HCRS:
                if type(part) is not AffineTransform or part.transform_func is not fn:
                    return False
            elif type(part) is not FunctionTransformWithFiniteDifference or part.func is not fn:
                return False
    return True


def _standard_dependencies():
    return (
        EarthLocation.get_itrs is _SITE
        and _SITE.__module__ == "astropy.coordinates.earth"
        and coord.solar_system_ephemeris is solar_system_ephemeris
        and type(solar_system_ephemeris._value) is str
        and solar_system_ephemeris._value == "builtin"
        and (coord.ICRS, coord.HCRS, coord.GCRS, coord.UnitSphericalRepresentation) == _CONSTANTS
        and type(erfa_astrom.get()) is ErfaAstrom
        and not vars(erfa_astrom.get())
        and (ErfaAstrom.apco, ErfaAstrom.apcs, Time._get_delta_ut1_utc) == _METHODS
        and all(
            getattr(erfa, k, None) is f and getattr(erfa.ufunc, k, None) is uf
            for k, (f, uf) in zip(_REQUIRED, _ERFA, strict=True)
        )
        and Time.FORMATS.get("jd") is scale._FORMATS["jd"]
        and formats.TimeJD is scale._FORMATS["jd"]
        and Time.location is scale._LOCATION
    )


def _site(location):
    if type(location) is not EarthLocation or location.ndim or location.unit is not u.m:
        return False
    if "get_itrs" in vars(location):
        return False
    x, y, z = location.to_geocentric()
    return all(np.isfinite(v.value) and abs(v.value) <= 7e6 for v in (x, y, z))


def _compact(obj, name, days, fractions):
    # Never combine jd1 and jd2. The full public scale objects and all their
    # replicas stay on the caller. These short-lived dates are private.
    result = object.__new__(Time)
    result._location = obj.location
    result._format = "jd"
    result._time = formats.TimeJD(days, fractions, name, 3, "*", "*", from_jd=True)
    return result


def _observer_time(obj, first, labels, days, fractions):
    compact = _compact(obj, obj.scale, days, fractions)
    # get_polar_motion consults .utc, even if the supplied scale is UTC.
    # get_jd12 avoids a scale access if already on the requested scale.
    for name in ("utc", "tt", "ut1", "tdb"):
        if name == obj.scale and name != "utc":
            continue
        actual = getattr(obj, name)
        if actual is obj:
            compact.cache["scale"][name] = compact
            continue
        a, b = actual.jd1, actual.jd2
        if (
            not scale._array(a)
            or not scale._array(b)
            or a.shape != obj.shape
            or b.shape != obj.shape
        ):
            return None
        pair = scale._SUBSET(first, labels, a, b)
        if pair is None:
            return None
        compact.cache["scale"][name] = _compact(obj, name, *pair)
    return compact


def correction(obj, skycoord, kind, location, ephemeris):
    local = sys.modules.get("rastropy.coordinates")
    if type(skycoord) is not SkyCoord and (
        local is None or type(skycoord) is not vars(local).get("SkyCoord")
    ):
        return None
    site = obj.location if location is None else location
    if (
        type(skycoord.frame) is not ICRS
        or not _site(site)
        or (obj.location is not None and not _site(obj.location))
        or type(obj.scale) is not str
        or obj.scale not in ("utc", "tt", "tai", "tdb")
        or obj.shape != skycoord.shape
        and not skycoord.isscalar
        or not _standard_dependencies()
        or any(k in vars(obj) for k in ("_delta_ut1_utc", "_delta_tdb_tt"))
        or any(k in vars(skycoord) for k in ("is_transformable_to", "icrs"))
    ):
        return None
    a, b = obj.jd1, obj.jd2
    if not scale._array(b) or b.shape != a.shape:
        return None
    plan = scale._EXPOSURES(a, b)
    if plan is None:
        return None
    first, labels = plan
    days = a.ravel()[first]
    calendar = scale._calendar(days)
    if (
        calendar is None
        or not np.all((calendar[1] >= 0) & (calendar[1] <= 100))
        or not _standard_graph(kind)
        or not skycoord.is_transformable_to(ICRS())
        or not scale._covered(days)
    ):
        return None

    # EarthLocation.get_itrs sets the caller's obstime read-only via the
    # TimeAttribute descriptor, including when the time was already cached.
    ITRS.obstime.convert_input(obj)
    compact = _observer_time(obj, first, labels, days, b.ravel()[first])
    if compact is None:
        return None
    itrs = site.get_itrs(obstime=compact)
    with solar_system_ephemeris.set(ephemeris):
        if kind == "heliocentric":
            frame = itrs.transform_to(HCRS(obstime=compact))
        else:
            frame = itrs.transform_to(GCRS(obstime=compact)).transform_to(ICRS())
    projected = frame.cartesian
    xyz = scale._EXPAND(
        labels.reshape(a.shape),
        *(np.ascontiguousarray(v.value) for v in (projected.x, projected.y, projected.z)),
    )
    observer = CartesianRepresentation(*xyz, unit=projected.x.unit, copy=False)
    # A different direction per row is normal. Even equal timestamps can
    # have very different corrections. Leave the projection and units intact.
    position = skycoord.icrs.represent_as(UnitSphericalRepresentation).to_cartesian()
    result = TimeDelta(observer.dot(position) / const.c, scale="tdb")
    record_dispatch("time.light_travel_time", "rust", kind)
    return result
