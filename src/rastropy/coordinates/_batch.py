"""Validate direction columns and assemble homogeneous coordinate batches."""

import threading
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from itertools import repeat, starmap

import astropy
import numpy as np
from astropy import units as u
from astropy.coordinates import (
    ICRS,
    Angle,
    Galactic,
    Latitude,
    Longitude,
    SkyCoord,
    SphericalCosLatDifferential,
    SphericalRepresentation,
    UnitSphericalRepresentation,
    frame_transform_graph,
    funcs,
    sky_coordinate,
    sky_coordinate_parsers,
)
from astropy.coordinates.sky_coordinate import SkyCoordInfo
from astropy.table import Column
from astropy.table.column import ColumnInfo
from astropy.utils import shapes
from astropy.utils.decorators import deprecated

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch
from rastropy._coordinate_text import _INIT

from . import _angle_lists, _separation

_ARRAY = SkyCoord.__array_function__
_CONCAT = funcs.concatenate
_COLLECT = getattr(_native, "sky_collect", None)
_NORMALIZE = Angle._convert_unit_to_angle_unit
_DEGREES = getattr(_native, "sky_degrees", None)
_WORDS = getattr(_native, "sky_degree_words", None)
_WORD_TYPES = {4: np.uint32, 8: np.uint64}
_COLUMN_KEYS = frozenset(
    ("_parent_table", "indices", "_name", "_unit", "_format", "description", "_meta")
)
_COLUMN_INFO = Column.info
_SPHERICAL_COMPONENTS = tuple(SphericalRepresentation.attr_classes.items())
_INFO = vars(SkyCoord)["info"]
_WRAP = Longitude._default_wrap_angle
_ACTIVE = ContextVar("rastropy_sky_batch", default=None)
_BINDINGS = (
    (SkyCoord, "__getattribute__"),
    (SkyCoord, "__getattr__"),
    (SkyCoord, "is_equivalent_frame"),
    (SkyCoord, "_apply"),
    (SkyCoord, "__setitem__"),
    (sky_coordinate, "_parse_coordinate_data"),
    (sky_coordinate, "_get_frame_without_data"),
    (sky_coordinate_parsers, "_parse_coordinate_arg"),
    (funcs, "concatenate_representations"),
    (funcs, "_concatenate_components"),
    (ICRS, "_apply"),
    (Galactic, "_apply"),
    (ICRS, "__setitem__"),
    (Galactic, "__setitem__"),
    (ICRS, "is_equivalent_frame"),
    (Galactic, "is_equivalent_frame"),
    (Longitude, "__setitem__"),
    (Latitude, "__setitem__"),
    (Longitude, "_wrap_at"),
    (Latitude, "_validate_angles"),
    (Longitude, "__new__"),
    (Latitude, "__new__"),
    (Angle, "_convert_unit_to_angle_unit"),
    (Angle, "_set_unit"),
    (Longitude, "__array_finalize__"),
    (Latitude, "__array_finalize__"),
    (Column, "__array_finalize__"),
    (Column, "_copy_attrs"),
    (Column, "view"),
    (ICRS, "__init__"),
    (Galactic, "__init__"),
    (ICRS, "get_representation_component_names"),
    (Galactic, "get_representation_component_names"),
    (ICRS, "_infer_data"),
    (Galactic, "_infer_data"),
    (UnitSphericalRepresentation, "__init__"),
    (sky_coordinate_parsers, "_get_representation_component_units"),
    (sky_coordinate_parsers, "_get_frame_class"),
)
_METHODS = (
    (Angle, "__new__", _angle_lists._NEW),
    *((cls, key, getattr(cls, key)) for cls, key in _BINDINGS),
)


def _contract(item_type, frame_type):
    from . import _CompatibleSkyCoordInfo

    return (
        item_type,
        frame_type,
        SphericalRepresentation,
        SphericalCosLatDifferential,
        UnitSphericalRepresentation,
        Longitude,
        Latitude,
        u.deg,
        _WRAP,
        SkyCoordInfo if item_type is SkyCoord else _CompatibleSkyCoordInfo,
    )


def _ordinary(entries, mode):
    if (
        type(entries) not in (list, tuple)
        or not 32 <= len(entries) <= 1_000_000
        or not acceleration_enabled()
        or _COLLECT is None
        or getattr(_native, "sky_collect", None) is not _COLLECT
        or vars(SkyCoord).get("info") is not _INFO
    ):
        return None
    from . import SkyCoord as Local

    first = entries[0]
    cls = type(first)
    if cls is SkyCoord or cls is Local:
        frame = type(vars(first).get("_sky_coord_frame"))
    elif mode == 0 and (cls is ICRS or cls is Galactic):
        frame = cls
    else:
        return None
    if frame is not ICRS and frame is not Galactic:
        return None
    if not _standard(frame):
        return None
    parts = _COLLECT(entries, _contract(cls, frame), mode)
    if parts is None:
        return None
    scalars = 0
    if mode == 0 and cls is not frame:
        # SkyCoord(coord) reads the lazy descriptor on each input. Keep
        # those state transitions even though the copies are unnecessary.
        for coord in entries:
            coord.info
            scalars += not coord._sky_coord_frame._shape
    elif mode == 0:
        scalars = sum(not item._shape for item in entries)
    return frame, parts, scalars


def _standard(frame):
    active = _ACTIVE.get()
    if (
        astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or frame.frame_attributes
        or vars(frame).get("_default_representation") is not SphericalRepresentation
        or vars(frame).get("_default_differential") is not SphericalCosLatDifferential
        or tuple(UnitSphericalRepresentation.attr_classes.items())
        != (("lon", Longitude), ("lat", Latitude))
        or tuple(SphericalRepresentation.attr_classes.items()) != _SPHERICAL_COMPONENTS
        or SphericalRepresentation._unit_representation is not UnitSphericalRepresentation
        or vars(SkyCoord).get("info") is not _INFO
        or (
            SkyCoord.__init__ is not _INIT
            and (active is None or SkyCoord.__init__ is not active[0])
        )
        or (
            SkyCoord.__array_function__ is not _ARRAY
            and (active is None or SkyCoord.__array_function__ is not active[1])
        )
        or Longitude._default_wrap_angle is not _WRAP
        or _WRAP.unit is not u.deg
        or _WRAP.value != 360.0
        or np.geterr() != dict(divide="warn", over="warn", under="ignore", invalid="warn")
        or any(getattr(owner, name, None) is not fn for owner, name, fn in _METHODS)
        or SkyCoord._CUSTOM_FUNCTIONS.get(np.stack) is not shapes.stack
        or SkyCoord._CUSTOM_FUNCTIONS.get(np.concatenate) is not shapes.concatenate
    ):
        return False
    return True


def _degree_unit(unit):
    if unit is u.deg:
        return True
    return (
        type(unit) is str
        and unit == "deg"
        and u.get_current_unit_registry().registry.get("deg") is u.deg
    )


def _plain_metadata(value, depth=0):
    # Do not call unknown __deepcopy__ or equality hooks during admission.
    if value is None or type(value) in (str, bytes, bool, int, float):
        return True
    if depth >= 4 or type(value) not in (dict, list, tuple) or len(value) > 32:
        return False
    if type(value) is dict:
        if not all(type(k) is str for k in value):
            return False
        value = value.values()
    return all(_plain_metadata(item, depth + 1) for item in value)


def _column(value, explicit):
    state = vars(value)
    if state.keys() != _COLUMN_KEYS and state.keys() != _COLUMN_KEYS | {"info"}:
        return False
    if "info" in state:
        info = state["info"]
        if type(info) is not ColumnInfo or info._attrs:
            return False
    return (
        (state["_unit"] is u.deg or (explicit and state["_unit"] is None))
        and type(state["indices"]) is list
        and not state["indices"]
        and all(
            state[k] is None or type(state[k]) is str for k in ("_name", "_format", "description")
        )
        and type(state["_meta"]) is dict
        and _plain_metadata(state["_meta"])
    )


def _validated(x, y, columns):
    """Return None on rejection, () for dense data or two packed angle buffers."""
    if (
        x.dtype.kind != "f"
        or x.dtype.itemsize not in _WORD_TYPES
        or x.dtype != y.dtype
        or x.dtype.metadata is not None
        or y.dtype.metadata is not None
        or x.shape != y.shape
        or x.ndim > 2
        or not 1 <= x.size <= 16_000_000
        or not x.flags.aligned
        or not y.flags.aligned
    ):
        return None
    contiguous = x.flags.c_contiguous and y.flags.c_contiguous
    if not contiguous and (not columns or x.ndim != 1):
        return None
    if contiguous and x.dtype is y.dtype and x.dtype is np.dtype(x.dtype.type):
        return () if _DEGREES(x, y) else None
    if _WORDS is None or getattr(_native, "sky_degree_words", None) is not _WORDS:
        return None
    packed = ()
    if not contiguous:
        # Each interleaved record is read once per field. Validate the final
        # owned bytes in contiguous order, before touching any unit or info.
        for a in (x, y):
            if a.strides[0] <= 0 or a.strides[0] % a.itemsize:
                return None
        packed = (
            np.ndarray.__new__(Longitude, x.shape, dtype=x.dtype),
            np.ndarray.__new__(Latitude, y.shape, dtype=y.dtype),
        )
        # Longitude.__array_finalize__(None) eagerly installs the default.
        # Let the real finalizer restore it in reference attribute order.
        del packed[0]._wrap_angle
        for target, source in zip(packed, (x, y), strict=True):
            np.copyto(target.view(np.ndarray), source.view(np.ndarray), casting="no")
        x, y = packed
    # A view changes neither the underlying bytes nor the column metadata.
    word = _WORD_TYPES[x.dtype.itemsize]
    valid = _WORDS(
        x.view(np.ndarray).view(word), y.view(np.ndarray).view(word), not x.dtype.isnative
    )
    return packed if valid else None


def _columns(args, kwargs):
    """Match only forms whose component binding is unambiguous."""
    frame = kwargs.get("frame", ICRS)
    if type(frame) is ICRS or type(frame) is Galactic:
        # guess_from_table supplies a fresh frame instance. An empty default
        # frame has no coordinate attributes or overrides to propagate.
        state = vars(frame)
        frame = type(frame)
        if (
            state.keys()
            != {
                "_attr_names_with_defaults",
                "_representation",
                "representation_info",
                "_shape",
                "_data",
            }
            or state["_data"] is not None
            or state["_shape"] != ()
            or state["_attr_names_with_defaults"] != []
            or state["_representation"]
            != {"base": SphericalRepresentation, "s": SphericalCosLatDifferential}
            or state["representation_info"]
            is not frame._frame_class_cache.get("representation_info")
        ):
            return None
    if type(frame) is str:
        if frame not in ("icrs", "galactic"):
            return None
        expected = ICRS if frame == "icrs" else Galactic
        if frame_transform_graph.lookup_name(frame) is not expected:
            return None
        frame = expected
    if frame is not ICRS and frame is not Galactic:
        return None
    # A user may have edited the cached component names or units on an
    # existing frame. Such edits are shared by every instance of this class.
    mapping = frame._frame_class_cache.get("representation_info")
    if mapping is not None:
        names = ("ra", "dec") if frame is ICRS else ("l", "b")
        for representation, fields in (
            (UnitSphericalRepresentation, names),
            (SphericalRepresentation, (*names, "distance")),
        ):
            info = mapping.get(representation)
            if (
                not info
                or info.get("names") != fields
                or info.get("units", ())[:2] != (u.deg, u.deg)
            ):
                return None
    if len(args) == 2 and kwargs.keys() <= {"unit", "frame"}:
        lon, lat = args
    elif not args:
        a, b = ("ra", "dec") if frame is ICRS else ("l", "b")
        if not {a, b} <= kwargs.keys() <= {a, b, "unit", "frame"}:
            return None
        lon, lat = kwargs[a], kwargs[b]
    else:
        return None
    if "unit" in kwargs:
        unit = kwargs["unit"]
        if type(unit) in (list, tuple):
            if len(unit) != 2 or not all(_degree_unit(k) for k in unit):
                return None
        elif not _degree_unit(unit):
            return None
    columns = type(lon) is Column and type(lat) is Column
    normalizations = 6
    if columns:
        if (
            Column.info is not _COLUMN_INFO
            or not _column(lon, "unit" in kwargs)
            or not _column(lat, "unit" in kwargs)
        ):
            return None
        x, y = lon, lat
    elif type(lon) is u.Quantity and type(lat) is u.Quantity:
        if (
            lon.unit is not u.deg
            or lat.unit is not u.deg
            or len(vars(lon)) != 1
            or len(vars(lat)) != 1
        ):
            return None
        x, y = lon.view(np.ndarray), lat.view(np.ndarray)
    elif "unit" not in kwargs:
        return None
    elif type(lon) is np.ndarray and type(lat) is np.ndarray:
        x, y = lon, lat
    elif type(lon) is list and type(lat) is list:
        pair = _angle_lists.degree_pair(lon, lat)
        if pair is None:
            return None
        x, y = pair
        # Two angle lists each take 3*n + 4 unit lookups, followed by
        # one per copied coordinate component.
        normalizations = 6 * len(lon) + 10
    elif type(lon) in (float, np.float64, np.float32) and type(lat) is type(lon):
        x, y = np.asarray(lon), np.asarray(lat)
    else:
        return None
    if not _standard(frame):
        return None
    packed = _validated(x, y, columns)
    if packed is None:
        return None
    return frame, x, y, packed, normalizations


def _column_data(x, y, explicit, packed):
    # Match np.array(..., subok=True).view(angle_type) including Column's
    # metadata finalizer. A view avoids the intermediate numeric copy.
    pair = []
    for values, cls in ((x, Longitude), (y, Latitude)):
        _NORMALIZE(u.deg if explicit else None)
        angle = values.view(Column).view(cls)
        angle._set_unit(u.deg)
        pair.append(angle)
    data = object.__new__(UnitSphericalRepresentation)
    if packed:
        for owned, prototype in zip(packed, pair, strict=True):
            owned.__array_finalize__(prototype)
        data._lon, data._lat = packed
    else:
        data._lon, data._lat = pair[0].copy(), pair[1].copy()
    data._differentials = {}
    return data


def _data(x, y, *, own):
    # Match UnitSphericalRepresentation._apply without re-running the angle
    # constructors. These exact type/degree checks precede every invocation.
    data = object.__new__(UnitSphericalRepresentation)
    for name, cls, values in (("_lon", Longitude, x), ("_lat", Latitude, y)):
        angle = values.view(cls)
        angle._unit = u.deg
        # .copy() creates the Astropy subclass as its own storage owner
        # and calls the genuine unit normalizer once per component.
        setattr(data, name, angle.copy() if own else angle)
    data._differentials = {}
    return data


def _frame(frame, x, y, normalizations):
    data = _data(x, y, own=True)
    # Preserve the observable cache_info of Angle._convert_unit_to_angle_unit.
    # Numeric input uses six degree lookups. A homogeneous list uses four
    # per object, two per scalar promotion and four for the result.
    deque(starmap(_NORMALIZE, repeat((u.deg,), normalizations - 2)), maxlen=0)
    return _realize(frame, data)


def _realize(frame, data):
    result = frame(data)
    # Supplying representation data bypasses the usual name lookup. Populate
    # the same cached property and retain the frame's dictionary order.
    result.representation_info
    state = vars(result)
    for name in ("_shape", "_data", "cache"):
        state[name] = state.pop(name)
    return result


def construct(args, kwargs):
    """Return a fully owned frame for the original single-frame initializer."""
    if len(args) == 1 and not kwargs:
        result = _ordinary(args[0], 0)
        if result is None:
            return None
        frame, (x, y), scalars = result
        bulk = _frame(frame, x, y, 4 * len(args[0]) + 2 * scalars + 4)
        record_dispatch("coordinates.SkyCoord.sequence", "rust", "homogeneous directions")
        return bulk
    if (
        len(args) not in (0, 2)
        or _DEGREES is None
        or not acceleration_enabled()
        or getattr(_native, "sky_degrees", None) is not _DEGREES
    ):
        return None
    columns = _columns(args, kwargs)
    if columns is None:
        return None
    frame, lon, lat, packed, normalizations = columns
    if type(lon) is Column:
        bulk = _realize(frame, _column_data(lon, lat, "unit" in kwargs, packed))
        record_dispatch("coordinates.SkyCoord.table", "rust", "degree columns")
        return bulk
    bulk = _frame(frame, lon, lat, normalizations)
    reason = "degree lists" if normalizations != 6 else "canonical degrees"
    record_dispatch("coordinates.SkyCoord.columns", "rust", reason)
    return bulk


def _legacy(entries):
    result = _ordinary(entries, 0)
    if result is None:
        return None
    frame, (x, y), scalars = result
    # The helper needs at least two inputs to np.atleast_1d. Slice the plain
    # arrays before attaching units so that temporary frames have zero extra
    # unit cache accesses. They never escape the original Astropy helper.
    parts = [frame(_data(x[index], y[index], own=False)) for index in (slice(1), slice(1, None))]
    record_dispatch("coordinates.concatenate", "rust", "homogeneous directions")
    return parts, scalars


def combine(self, function, args, kwargs):
    if (function is not np.stack and function is not np.concatenate) or not args:
        return None
    if len(args) > 2 or not kwargs.keys() <= {"axis"} or (len(args) == 2 and kwargs):
        return None
    axis = args[1] if len(args) == 2 else kwargs.get("axis", 0)
    if type(axis) is not int or axis != 0:
        return None
    seq = args[0]
    if type(seq) not in (list, tuple) or not seq or self is not seq[0]:
        return None
    stack = function is np.stack
    result = _ordinary(seq, 2 if stack else 1)
    if result is None:
        return None
    _, (lon, lat), _ = result
    # Longitude.__setitem__ may re-wrap all of Astropy's partly filled
    # output, changing earlier -0.0 to +0.0 depending on the unused tail.
    if np.any((lon == 0.0) & np.signbit(lon)):
        return None
    shape = (len(seq),) + self.shape if stack else (len(lon),)
    # Use the original shape factory and its metadata propagation. All
    # fields have the same units and canonical wrapping, so assignment is
    # a bitwise copy. Astropy clears the output cache on every assignment.
    out = self._apply(np.empty_like, shape=shape)
    out.frame.data.lon.view(np.ndarray)[...] = lon.reshape(shape)
    out.frame.data.lat.view(np.ndarray)[...] = lat.reshape(shape)
    out.frame.cache.clear()
    record_dispatch("coordinates.SkyCoord." + function.__name__, "rust", "homogeneous directions")
    return out


@deprecated("7.2", alternative="np.concatenate", pending=True)
@wraps(_CONCAT.__wrapped__)
def concatenate(coords):
    combined = _legacy(coords)
    if combined is None:
        return _CONCAT.__wrapped__(coords)
    parts, scalars = combined
    output = _CONCAT.__wrapped__(parts)
    # Promote scalar components only after the second warning has succeeded.
    deque(map(_NORMALIZE, repeat(u.deg, 2 * scalars)), maxlen=0)
    return output


@contextmanager
def scope():
    """Accelerate eligible degree columns, lists and NumPy operations on SkyCoords."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("coordinate batching requires the main thread")
    current = _ACTIVE.get()
    if (
        current is not None
        and SkyCoord.__init__ is current[0]
        and SkyCoord.__array_function__ is current[1]
    ):
        yield
        return
    if (
        SkyCoord.__init__ is not _INIT
        or "__array_function__" in vars(SkyCoord)
        or SkyCoord.__array_function__ is not _ARRAY
    ):
        raise RuntimeError("SkyCoord dispatch has already been replaced")

    def enabled(obj):
        return (
            type(obj) is SkyCoord
            and _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and SkyCoord.__init__ is initialize
            and SkyCoord.__array_function__ is array
        )

    @wraps(_INIT)
    def initialize(self, *args, copy=True, **kwargs):
        if copy is True and enabled(self):
            combined = construct(args, kwargs)
            if combined is not None:
                return _INIT(self, combined, copy=False)
        return _INIT(self, *args, copy=copy, **kwargs)

    @wraps(_ARRAY)
    def array(self, function, types, args, kwargs):
        if enabled(self):
            result = combine(self, function, args, kwargs)
            if result is not None:
                return result
        return _ARRAY(self, function, types, args, kwargs)

    owner = (initialize, array)
    token = _ACTIVE.set(owner)
    try:
        SkyCoord.__init__ = initialize
        SkyCoord.__array_function__ = array
        with _separation.scope():
            yield
    finally:
        if SkyCoord.__array_function__ is array:
            del SkyCoord.__array_function__
        if SkyCoord.__init__ is initialize:
            SkyCoord.__init__ = _INIT
        _ACTIVE.reset(token)
