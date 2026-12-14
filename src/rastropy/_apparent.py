"""Compact exact TT and TDB exposure rows for ordinary ICRS directions."""

import threading
from contextlib import contextmanager
from functools import wraps
from types import BuiltinFunctionType, FunctionType

import erfa
import numpy as np
from astropy import units as u
from astropy.coordinates import (
    GCRS,
    ICRS,
    CartesianRepresentation,
    Latitude,
    Longitude,
    SphericalRepresentation,
    UnitSphericalRepresentation,
    solar_system,
    solar_system_ephemeris,
)
from astropy.coordinates import (
    erfa_astrom as astrometry,
)
from astropy.coordinates import (
    frame_transform_graph as graph,
)
from astropy.coordinates.baseframe import GenericFrame
from astropy.coordinates.builtin_frames import icrs_cirs_transforms as frames
from astropy.coordinates.builtin_frames import utils
from astropy.coordinates.transformations import (
    CompositeTransform,
    FunctionTransformWithFiniteDifference,
)
from astropy.time import Time
from astropy.utils.compat import COPY_IF_NEEDED
from astropy.utils.state import ScienceState

from . import _native
from . import _observing as epochs
from ._config import record_dispatch

_KERNEL = getattr(_native, "apparent_directions", None)
_TRANSFORM = frames.icrs_to_gcrs
_ERFA = "apcs s2c ld ab rxp c2s anp".split()
_PROVIDER = astrometry.ErfaAstrom
_CALLBACKS = tuple(
    (owner, name, getattr(owner, name))
    for owner, names in (
        (astrometry, "erfa get_jd12 pav2pv prepare_earth_position_vel ErfaAstrom erfa_astrom"),
        (_PROVIDER, "apcs"),
        (solar_system, "solar_system_ephemeris _get_kernel"),
        (
            frames,
            "atciqz icrs_to_gcrs erfa_astrom SphericalRepresentation UnitSphericalRepresentation",
        ),
        (utils, "erfa get_jd12 prepare_earth_position_vel atciqz pav2pv"),
        (CartesianRepresentation, "get_xyz"),
        (ICRS, "represent_as"),
        (GCRS, "realize_frame"),
        (Time, "jd1 jd2 __getattr__"),
        (np, "concatenate array_equal isfinite"),
        (erfa.core, " ".join(_ERFA)),
        (erfa.ufunc, " ".join(_ERFA)),
        (erfa, " ".join(_ERFA)),
    )
    for name in names.split()
)
_CODES = tuple((f, f.__code__) for _, _, f in _CALLBACKS if type(f) is FunctionType)


def _function(f, module, name):
    return type(f) is FunctionType and f.__globals__ is vars(module) and f.__qualname__ == name


def _state(cls, module):
    return getattr(cls.get, "__func__", None) is ScienceState.get.__func__ and _function(
        getattr(cls.validate, "__func__", None), module, cls.__name__ + ".validate"
    )


def _edge():
    # Consult the registered edge without registering a new transform or
    # evicting user-created graph or composite objects.
    edge = graph._graph.get(ICRS, {}).get(GCRS)
    if (
        type(edge) is FunctionTransformWithFiniteDifference
        and edge.fromsys is ICRS
        and edge.tosys is GCRS
        and edge.func is _TRANSFORM
        and type(_TRANSFORM) is FunctionType
        and _TRANSFORM.__globals__ is vars(frames)
        and _TRANSFORM.__name__ == "icrs_to_gcrs"
    ):
        return edge
    return None


def _standard(owner):
    epv = epochs._ORIGINAL["epv00"]
    return (
        threading.current_thread() is threading.main_thread()
        and epochs._ACTIVE.get() is owner
        and type(_KERNEL) is BuiltinFunctionType
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "apparent_directions"
        and getattr(_native, "apparent_directions", None) is _KERNEL
        and epochs._ready()
        and epochs._standard("epv00", epv)
        and getattr(erfa, "epv00", None) is (owner.get("epv00") if owner is not None else epv)
        and all(getattr(module, name, None) is obj for module, name, obj in _CALLBACKS)
        and all(f.__code__ is code for f, code in _CODES)
        and all(
            getattr(erfa, k) is getattr(erfa.core, k)
            and _function(getattr(erfa, k), erfa.core, k)
            and type(getattr(erfa.ufunc, k)) is np.ufunc
            and getattr(erfa.ufunc, k).__name__ == k
            for k in _ERFA
        )
        and astrometry.erfa is utils.erfa is erfa
        and all(
            getattr(module, name) is getattr(utils, name)
            and _function(getattr(module, name), utils, name)
            for module, name in (
                (frames, "atciqz"),
                (astrometry, "get_jd12"),
                (astrometry, "pav2pv"),
                (astrometry, "prepare_earth_position_vel"),
            )
        )
        and _function(_PROVIDER.apcs, astrometry, "ErfaAstrom.apcs")
        and frames.erfa_astrom is astrometry.erfa_astrom
        and _state(frames.erfa_astrom, astrometry)
        and type(frames.erfa_astrom._value) is _PROVIDER
        and not vars(frames.erfa_astrom._value)
        and solar_system.solar_system_ephemeris is solar_system_ephemeris
        and _state(solar_system_ephemeris, solar_system)
        and _function(
            getattr(solar_system_ephemeris.get_kernel, "__func__", None),
            solar_system,
            "solar_system_ephemeris.get_kernel",
        )
        and _function(solar_system._get_kernel, solar_system, "_get_kernel")
        and type(solar_system_ephemeris._value) is str
        and solar_system_ephemeris._value == "builtin"
        and solar_system_ephemeris._kernel is None
    )


def _dates(pair, shape):
    a, b = pair
    if not epochs._array(a) or not epochs._array(b) or a.shape != shape or b.shape != shape:
        return None
    return epochs._INDEX(a.ravel(), b.ravel(), epochs._EMPTY, epochs._EMPTY)


def _observer_vector(vector, shape, plan, limit):
    xyz = vector.get_xyz(xyz_axis=-1).value
    if not vector.shape:
        return xyz if np.all(np.abs(xyz) <= limit) else None
    if (
        type(xyz) is not np.ndarray
        or xyz.dtype != np.float64
        or xyz.dtype.metadata is not None
        or xyz.shape != (*shape, 3)
        or not xyz.flags.aligned
    ):
        return None
    first, labels = plan
    # A terrestrial site moves in GCRS. Require the actual components to
    # agree bit for bit inside each TT group, even for signed zeros. Bound
    # the temporary gather rather than expanding a second observer array.
    rows = xyz.reshape(-1, 3)
    representatives = rows[first]
    if not np.all(np.abs(representatives) <= limit):
        return None
    bits = rows.view(np.uint64)
    packed = representatives.view(np.uint64)
    for start in range(0, len(labels), 65536):
        block = slice(start, start + 65536)
        if not np.array_equal(bits[block], packed[labels[block]]):
            return None
    return representatives


def _compact(frame, cache):
    # Request the original time scales in ErfaAstrom.apcs order. In particular
    # two equal TT rows can carry different user-supplied TDB corrections.
    t = frame.obstime
    tt = astrometry.get_jd12(t, "tt")
    tt_plan = _dates(tt, t.shape)
    if tt_plan is None or tt_plan[0].size > t.size // 2:
        return None
    xyz = _observer_vector(frame.obsgeoloc, t.shape, tt_plan, 1e8)
    velocity = _observer_vector(frame.obsgeovel, t.shape, tt_plan, 1e5)
    if xyz is None or velocity is None:
        return None
    observer = astrometry.pav2pv(xyz, velocity)
    solar_system_ephemeris.get()
    tdb = utils.get_jd12(t, "tdb")
    plan = _dates(tdb, t.shape)
    if plan is None or not np.array_equal(plan[1], tt_plan[1]):
        return None
    first, labels = plan
    # The two first-occurrence labellings agree, so a single gather is
    # valid for all four date words. ERFA still evaluates every new epoch.
    h, b = epochs._projected_epv(tdb[0].ravel()[first], tdb[1].ravel()[first], cache)
    a = erfa.apcs(tt[0].ravel()[first], tt[1].ravel()[first], observer, b, h["p"])
    if not np.all(a["bpn"] == np.eye(3)):
        return None
    context = np.column_stack((a["eh"], a["em"], a["v"], a["bm1"]))
    return labels, context.ravel()


def _calculate(source, frame, owner, cache):
    if (
        type(source) is not ICRS
        or type(frame) is not GCRS
        or not source.has_data
        or "represent_as" in vars(source)
        or "realize_frame" in vars(frame)
        or type(source.data) is not UnitSphericalRepresentation
        or source.data.differentials
        or source.shape != frame.shape
        or not 1 <= source.ndim <= 3
        or not 256 <= source.size <= 4194304
        or not _standard(owner)
    ):
        return None
    from .time import Time as LocalTime

    t = frame.obstime
    if (
        (type(t) is not Time and type(t) is not LocalTime)
        or t.masked
        or t.shape != source.shape
        or t.scale not in ("utc", "tai", "tt", "tdb")
        or t.location is not None
    ):
        return None
    for vector in (frame.obsgeoloc, frame.obsgeovel):
        if (
            type(vector) is not CartesianRepresentation
            or vector.shape not in ((), t.shape)
            or vector.differentials
        ):
            return None
        if any(type(getattr(vector, k)) is not u.Quantity for k in vector.components):
            return None
    for angle, cls in ((source.data.lon, Longitude), (source.data.lat, Latitude)):
        if (
            type(angle) is not cls
            or (angle.unit is not u.rad and angle.unit is not u.deg)
            or not epochs._array(angle.value)
            or not np.all(np.isfinite(angle.value))
        ):
            return None
    compact = _compact(frame, cache)
    if compact is None:
        return None
    labels, context = compact
    # Use the real representation conversion for units, state and caches.
    representation = source.represent_as(SphericalRepresentation).without_differentials()
    if (
        type(representation) is not SphericalRepresentation
        or representation.distance.unit is not u.one
    ):
        return None
    vectors = erfa.s2c(representation.lon.radian, representation.lat.radian)
    result = _KERNEL(vectors.ravel(), labels, context)
    if result is None:
        return None
    lon, lat = erfa.c2s(result.reshape((*source.shape, 3)))
    rep = UnitSphericalRepresentation(
        lat=u.Quantity(lat, u.radian, copy=COPY_IF_NEEDED),
        lon=u.Quantity(erfa.anp(lon), u.radian, copy=COPY_IF_NEEDED),
        copy=False,
    )
    out = frame.realize_frame(rep)
    record_dispatch("coordinates.icrs_to_gcrs", "rust", "exposures")
    return out


def direct(source, target):
    """Local SkyCoord can use the single canonical edge without patching it."""
    if (
        epochs._ACTIVE.get() is not None
        or source._extra_frameattr_names
        or any(k in vars(source) or k in vars(source.frame) for k in graph.frame_attributes)
        or target.has_data
        or type(source.frame) is not ICRS
        or type(source.frame.data) is not UnitSphericalRepresentation
        or source.frame.data.differentials
        or source.shape != target.shape
        or tuple(GCRS.frame_attributes) != ("obstime", "obsgeoloc", "obsgeovel")
        or not _standard(None)
    ):
        return None
    edge = _edge()
    if edge is None:
        return None
    route = graph.get_transform(ICRS, GCRS)
    if (
        type(route) is not CompositeTransform
        or len(route.transforms) != 1
        or route.transforms[0] is not edge
    ):
        return None
    # ICRS has no frame attributes or extras to merge here. GenericFrame
    # formats the defaults, populating the original obstime's format cache.
    # Do that exactly once even if the scientific calculation delegates.
    generic = GenericFrame(
        {k: getattr(target, k) for k in graph.frame_attributes if k in GCRS.frame_attributes}
    )
    dest = GCRS(**{k: getattr(generic, k) for k in GCRS.frame_attributes})
    out = _calculate(source.frame, dest, None, None)
    if out is None:
        record_dispatch("coordinates.SkyCoord.transform_to", "astropy", "outside fast domain")
        out = edge(source.frame, dest)
    return source.__class__(out)


@contextmanager
def attach(owner, cache):
    edge = _edge()
    if edge is None or _KERNEL is None:
        yield
        return

    @wraps(_TRANSFORM)
    def transform(icrs_coo, gcrs_frame):
        if edge.func is transform and epochs._ACTIVE.get() is owner:
            out = _calculate(icrs_coo, gcrs_frame, owner, cache)
            if out is not None:
                return out
        return _TRANSFORM(icrs_coo, gcrs_frame)

    edge.func = transform
    try:
        yield
    finally:
        if edge.func is transform:
            edge.func = _TRANSFORM
