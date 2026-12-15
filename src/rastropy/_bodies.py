"""Run the original Sun and Moon light-time iteration on exact observing rows."""

from contextlib import contextmanager
from functools import wraps
from types import FunctionType

import erfa
import numpy as np
from astropy import units as u
from astropy.coordinates import CartesianRepresentation, EarthLocation
from astropy.coordinates import solar_system as solar
from astropy.time import Time
from astropy.utils.compat import COPY_IF_NEEDED

from . import _apparent as sky
from . import _observing as epochs
from ._config import record_dispatch

_POSITION = solar._get_apparent_body_position
_GET_BODY = solar.get_body
_CALLBACKS = tuple(
    (module, name, getattr(module, name))
    for module, names in (
        (
            solar,
            "erfa get_body get_body_barycentric _get_body_barycentric_posvel get_jd12 "
            "CartesianRepresentation speed_of_light GCRS ICRS SkyCoord",
        ),
        (erfa, "pvppv pvmpv dt_pv"),
        (erfa.ufunc, "pvppv pvmpv dat jd2cal"),
        (Time, "__getitem__ _apply replicate"),
        (CartesianRepresentation, "norm"),
    )
    for name in names.split()
)
_CODES = tuple((f, f.__code__) for _, _, f in _CALLBACKS if type(f) is FunctionType)


def _standard(owner):
    return (
        sky._standard(owner)
        and epochs._standard("moon98", epochs._ORIGINAL["moon98"])
        and erfa.moon98
        is (owner.get("moon98") if owner is not None else epochs._ORIGINAL["moon98"])
        and all(getattr(m, name, None) is f for m, name, f in _CALLBACKS)
        and all(f.__code__ is code for f, code in _CODES)
        and all(
            sky._function(getattr(solar, k), solar, k)
            for k in ("get_body", "get_body_barycentric", "_get_body_barycentric_posvel")
        )
        and solar.get_jd12 is sky.utils.get_jd12
        and solar.erfa is erfa
        and solar.CartesianRepresentation is CartesianRepresentation
        and erfa.pvppv is erfa.core.pvppv
        and erfa.pvmpv is erfa.core.pvmpv
    )


def _supported(body, ephemeris):
    return (
        type(body) is str
        and body.lower() in ("moon", "sun")
        and (ephemeris is None or type(ephemeris) is str and ephemeris == "builtin")
    )


def _match(t, compact, scale, first, labels):
    dates = solar.get_jd12(t, scale)
    plan = sky._dates(dates, t.shape)
    return (
        plan is not None
        and np.array_equal(labels, plan[1])
        and all(
            np.array_equal(full.ravel()[first].view(np.uint64), part.view(np.uint64))
            for full, part in zip(dates, solar.get_jd12(compact, scale), strict=True)
        )
    )


def _sample(t, position, *, transform=False):
    from .time import Time as LocalTime
    from .time._scales import _calendar

    if (
        type(t) not in (Time, LocalTime)
        or t.masked
        or t.scale not in ("utc", "tai", "tt", "tdb")
        or not 1 <= t.ndim <= 3
        or not 256 <= t.size <= 4194304
        or (transform and t.location is not None)
        or (t.location is not None and (type(t.location) is not EarthLocation or t.location.shape))
        or {"_delta_tdb_tt", "_delta_ut1_utc", "tdb", "replicate", "_apply"} & vars(t).keys()
    ):
        return None
    plan = sky._dates((t.jd1, t.jd2), t.shape)
    if plan is None:
        return None
    first, labels = plan
    # Keep the original warning path for dates outside the modern UTC interval,
    # including emission times up to one Sun-Earth light time earlier.
    if first.size > t.size // 2 or _calendar(t.jd1.ravel()[first]) is None:
        return None
    if position is not None:
        if (
            type(position) is not CartesianRepresentation
            or position.shape != t.shape
            or position.differentials
            or any(
                type(q) is not u.Quantity or q.unit is not u.m
                for q in (position.x, position.y, position.z)
            )
            or sky._observer_vector(position, t.shape, plan, 1e8) is None
        ):
            return None
        position = position.reshape(-1)[first]

    # The first Earth lookup accesses the original clock's TDB scale. Preserve
    # that cache entry and independently check all four date words. Slicing Time
    # normally drops derived scales, so compare the recomputed representatives too.
    compact = t[np.unravel_index(first, t.shape)]
    if not _match(t, compact, "tdb", first, labels):
        return None
    if transform and not _match(t, compact, "tt", first, labels):
        return None
    return compact, position, labels.reshape(t.shape)


def _expand(rep, labels):
    # The original returns a view on the position field of a packed ERFA
    # position/velocity array. Keep the whole record, including its strides.
    records = rep.x
    while isinstance(records.base, np.ndarray):
        records = records.base
    if records.dtype != erfa.dt_pv or records.shape != rep.shape:
        return None
    pv = np.take(records, labels, axis=0)
    return CartesianRepresentation(pv["p"], unit=u.au, xyz_axis=-1, copy=COPY_IF_NEEDED)


def direct(body, time, location, ephemeris):
    """Geocentric GCRS results with the original frame and time-copy semantics."""
    if (
        location is None
        and _supported(body, ephemeris)
        and solar._get_apparent_body_position is _POSITION
        and sky._function(_POSITION, solar, "_get_apparent_body_position")
        and _standard(None)
        and sky._edge() is not None
    ):
        sample = _sample(time, None, transform=True)
        if sample is not None:
            clock, _, labels = sample
            result = _GET_BODY(body, clock, ephemeris=ephemeris)
            frame = solar.GCRS(result.data[labels], obstime=time, obsgeoloc=None, obsgeovel=None)
            out = solar.SkyCoord(frame)
            record_dispatch("coordinates.get_body", "rust", "geocentric")
            return out
    return _GET_BODY(body, time, location, ephemeris)


@contextmanager
def attach(owner):
    if solar._get_apparent_body_position is not _POSITION or not sky._function(
        _POSITION, solar, "_get_apparent_body_position"
    ):
        yield
        return

    @wraps(_POSITION)
    def position(body, time, ephemeris, obsgeoloc=None):
        if (
            solar._get_apparent_body_position is position
            and _supported(body, ephemeris)
            and _standard(owner)
        ):
            sample = _sample(time, obsgeoloc)
            if sample is not None:
                clock, observer, labels = sample
                result = _expand(_POSITION(body, clock, ephemeris, observer), labels)
                if result is not None:
                    record_dispatch("coordinates.get_body", "rust", "light time")
                    return result
        return _POSITION(body, time, ephemeris, obsgeoloc)

    solar._get_apparent_body_position = position
    try:
        yield
    finally:
        if solar._get_apparent_body_position is position:
            solar._get_apparent_body_position = _POSITION
