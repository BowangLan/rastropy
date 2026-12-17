"""Guarded two-part Time searches for original, unsliced Astropy indices."""

from collections import defaultdict
from types import BuiltinFunctionType
from weakref import WeakValueDictionary

import numpy as np
from astropy.table import Column
from astropy.table import index as ix
from astropy.table import sorted_array as sa
from astropy.time import Time, formats
from astropy.time.core import TimeInfo

from rastropy import _native
from rastropy._config import record_dispatch

_SEARCH = getattr(_native, "time_index_bounds", None)
_FORMATS = {
    f.name: f
    for f in (
        formats.TimeJD,
        formats.TimeMJD,
        formats.TimeISO,
        formats.TimeISOT,
        formats.TimeUnix,
        formats.TimeUnixTai,
        formats.TimeGPS,
        formats.TimeCxcSec,
        formats.TimeJulianEpoch,
        formats.TimeBesselianEpoch,
        formats.TimeJulianEpochString,
        formats.TimeBesselianEpochString,
        formats.TimeDatetime,
        formats.TimeDatetime64,
        formats.TimeFITS,
    )
}
_OPERATIONS = (
    "__getitem__ __getattr__ __lt__ __gt__ __ne__ _time_comparison _apply "
    "_shaped_like_input jd1 jd2 scale masked cache _id_cache"
).split()
_TIME = tuple((name, getattr(Time, name)) for name in _OPERATIONS)
_BINDINGS = tuple(
    (cls, name, getattr(cls, name))
    for cls, names in (
        (ix.SlicedIndex, "range"),
        (ix.Index, "range"),
        (sa.SortedArray, "range find_pos"),
        (formats.TimeFormat, "jd1 jd2 scale"),
    )
    for name in names.split()
)
_FIELDS = frozenset(("_time", "_location", "_format", "SCALES", "info", "cache", "_id_cache"))
_PARTS = frozenset(("_jd1", "_jd2", "_precision", "_scale", "_in_subfmt", "_out_subfmt"))
_SCALES = ("tai", "tcb", "tcg", "tdb", "tt", "ut1", "utc")
_F64 = np.dtype("f8")


def _ready(cls):
    return (
        type(_SEARCH) is BuiltinFunctionType
        and _SEARCH.__self__ is _native
        and _SEARCH.__name__ == "time_index_bounds"
        and getattr(_native, "time_index_bounds", None) is _SEARCH
        and all(getattr(cls, name, None) is old for name, old in _TIME)
        and all(getattr(obj, name, None) is old for obj, name, old in _BINDINGS)
        and not hasattr(cls, "searchsorted")
    )


def _parts(value, cls, ndim):
    if type(value) is not cls:
        return None
    state = vars(value)
    name = state.get("_format")
    fmt = state.get("_time")
    scales = state.get("SCALES")
    if (
        not state.keys() <= _FIELDS
        or state.get("_location") is not None
        or type(scales) is not tuple
        or scales != _SCALES
        or type(name) is not str
        or type(fmt) is not _FORMATS.get(name)
        or cls.FORMATS.get(name) is not type(fmt)
        or not vars(fmt).keys() == _PARTS
        or type(fmt._scale) is not str
        or fmt._scale not in _SCALES
        or type(fmt._precision) is not int
        or type(fmt._in_subfmt) is not str
        or type(fmt._out_subfmt) is not str
        or ("_id_cache" in state and type(state["_id_cache"]) is not WeakValueDictionary)
    ):
        return None
    a, b = fmt._jd1, fmt._jd2
    for part in (a, b):
        if (
            type(part) is not np.ndarray
            or part.ndim != ndim
            or part.dtype != _F64
            or part.dtype.metadata is not None
            or not part.flags.c_contiguous
            or not part.flags.aligned
        ):
            return None
    if a.shape != b.shape:
        return None
    if "cache" in state:
        cache = state["cache"]
        if type(cache) is not defaultdict or cache.default_factory is not dict:
            return None
        if "scale" in cache:
            converted = cache["scale"]
            if type(converted) is not dict or converted.get(fmt._scale, value) is not value:
                return None
    return fmt._scale, a, b


def _ordinary_info(column, info):
    # Slicing a Time copies its info. Do not suppress user metadata callbacks.
    if type(vars(column).get("info")) is not info:
        return False
    attrs = column.info._attrs
    methods = attrs.get("serialize_method")
    return (
        attrs.keys() <= {"serialize_method", "name", "parent_table", "indices"}
        and type(attrs.get("indices")) is list
        and not attrs["indices"]
        and type(attrs.get("name")) is str
        and type(methods) is dict
        and all((k is None or type(k) is str) and type(v) is str for k, v in methods.items())
    )


def _window(rows, item, spans):
    # SortedArray.find_pos breaks ties using the original row number. Use
    # the same secondary search, including slices with duplicate endpoints.
    start, stop = 0, len(rows)
    if item.start is not None:
        lo, hi = map(int, spans[0])
        start = lo + int(sa._searchsorted(rows[lo:hi], 0))
    if item.stop is not None:
        lo, hi = map(int, spans[-1])
        stop = lo + int(sa._searchsorted(rows[lo:hi], len(rows)))
    return rows[start:stop]


def lookup(proxy, index_id, item, sequence, cls):
    from . import _lookup

    if cls is Time:
        info = TimeInfo
    else:
        from rastropy.time import Time as LocalTime
        from rastropy.time import _CompatibleTimeInfo

        if cls is not LocalTime:
            return None
        info = _CompatibleTimeInfo
    if not _ready(cls):
        return None
    interval = type(item) is slice
    if interval:
        keys = [v for v in (item.start, item.stop) if v is not None]
    else:
        keys = item if sequence else (item,)
    if not 1 <= len(keys) <= _lookup._MAX_QUERIES:
        return None
    engine = _lookup._engine(proxy.indices, index_id, cls, info)
    if engine is None or engine.num_cols != 1 or (interval and engine.unique is not False):
        return None
    column = engine.cols[0]
    rows = engine.row_index
    source = _parts(column, cls, 1)
    if source is None or not _ordinary_info(column, info):
        return None
    scale, days, fractions = source
    if not len(days) or len(days) != len(rows):
        return None
    pairs = np.empty((len(keys), 2), dtype=np.float64)
    for i, key in enumerate(keys):
        parts = _parts(key, cls, 0)
        if parts is None or parts[0] != scale:
            return None
        pairs[i] = parts[1].item(), parts[2].item()
    found = _SEARCH(days, fractions, pairs)
    if found is None:
        return None
    spans = found.reshape(-1, 2)
    if not interval:
        widths = spans[:, 1] - spans[:, 0]
        if widths.min() == 0 or widths.sum() > 4_000_000:
            # Preserve first-miss errors and all earlier lazy cache effects.
            return None

    # Original SortedArray first takes a view of the time key. This links
    # the parent's weak ID cache. Only point searches compare column != key,
    # which populates each scalar query's same-scale cache.
    _ = column._id_cache
    if interval:
        result = _window(rows, item, spans)
        route = "window"
    else:
        for key in keys:
            getattr(key, scale)
        if type(rows) is Column and "_meta" not in vars(rows):
            rows[:1]
        labels = rows.view(np.ndarray)
        if widths.max() == 1:
            result = list(labels[spans[:, 0]])
        else:
            result = [label for lo, hi in spans for label in labels[lo:hi]]
        route = "points"
    record_dispatch("table.time_lookup", "rust", route)
    return result
