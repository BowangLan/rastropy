"""Batch modern time scales and two-part date arithmetic on ordinary arrays."""

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import erfa
import numpy as np
from astropy import units as u
from astropy.time import Time, TimeDelta, core, formats, utils
from astropy.utils import iers

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

from . import _julian

_ORIGINAL = Time._set_scale
_OPERATORS = (Time.__add__, Time.__sub__)
_DELTA = (TimeDelta.__new__, TimeDelta.__init__, TimeDelta._get_time_fmt)
_DELTA_FORMATS = tuple(TimeDelta.FORMATS.items())
_QDAY = utils.quantity_day_frac
_DURATIONS = ((u.s, 86400), (u.d, 0), (u.ms, 86400000), (u.min, 1440), (u.h, 24))
_SPLIT = utils.day_frac
_MATH = (utils.two_sum, utils.two_product, utils.split)
_OWNER = ContextVar("rastropy_time_scale", default=None)
_ROUTES = ("utctai", "taiutc", "utctt", "ttutc", "taitt", "tttai")
_EXPOSURES = getattr(_native, "exposure_index", None)
_EXPAND = getattr(_native, "exposure_values", None)
_SUBSET = getattr(_native, "exposure_subset", None)
_LIGHT = Time.light_travel_time
_CALL_ERFA = Time._call_erfa
_APPARENT = tuple(
    (name, getattr(erfa, name), getattr(erfa.ufunc, name), scales)
    for name, scales in (
        ("gst06a", ("ut1", "tt")),
        ("gst00a", ("ut1", "tt")),
        ("gst00b", ("ut1",)),
        ("gst94", ("ut1",)),
    )
)
_MJD_PARTS = getattr(_native, "mjd_parts", None)
_MJD_VALUES = getattr(_native, "mjd_values", None)
_TO_VALUE = Time.to_value
_REPLICATE = Time.replicate
_MJD_METHOD = formats.TimeMJD.to_value
_NUMERIC_METHOD = formats.TimeNumeric.to_value
_SELECT = formats.TimeMJD._select_subfmts.__func__
_ALLOWED = formats.TimeMJD._get_allowed_subfmt.__func__
_TDB_DELTA = Time._get_delta_tdb_tt
_LOCATION = Time.location
_UT1_HOPS = {("ut1", "utc"): (), ("tai", "ut1"): ("utc",), ("tt", "ut1"): ("tai", "utc")}
_UT1_GET = Time._get_delta_ut1_utc
_UT1_SET = Time._set_delta_ut1_utc
_UT1_DEPS = tuple(
    (name, getattr(erfa, name), getattr(erfa.ufunc, name)) for name in ("ut1utc", "utcut1")
)
_IERS_METHODS = {
    cls: (cls.ut1_utc, cls.pm_xy, cls._interpolate)
    for cls in (iers.IERS_Auto, iers.IERS_A, iers.IERS_B)
}
_EXPOSURE_HOPS = {
    **_UT1_HOPS,
    ("tdb", "tt"): (),
    ("tai", "tdb"): ("tt",),
    ("tdb", "utc"): ("tt", "tai"),
    ("tcg", "tdb"): ("tt",),
    ("tcb", "tt"): ("tdb",),
    ("tai", "tcb"): ("tt", "tdb"),
    ("tcb", "utc"): ("tdb", "tt", "tai"),
    ("tcb", "tcg"): ("tdb", "tt"),
}
_FORMATS = {
    cls.name: cls
    for cls in (
        formats.TimeMJD,
        formats.TimeJD,
        formats.TimeUnix,
        formats.TimeUnixTai,
        formats.TimeGPS,
        formats.TimeISOT,
        formats.TimeISO,
        formats.TimeYearDayTime,
        formats.TimeDatetime64,
        formats.TimeFITS,
        formats.TimeDatetime,
        formats.TimeCxcSec,
    )
}
_ERR = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_DAY = getattr(_native, "day_parts", None)
_SCALAR = getattr(_native, "day_scalar", None)
_SCALED = getattr(_native, "day_scaled", None)
_NUMERIC = (np.round, np.sign, np.where, np.asarray, np.float64, np.ndarray)
_ARITHMETIC = ("add", "multiply", "divide")
_OFFSETS = getattr(_native, "epoch_offsets", None)
_SHIFT = getattr(_native, "shift_epochs", None)
_SCALE = getattr(_native, "time_scale", None)
_EMPTY = np.empty(0, dtype=np.float64)
_ZERO = np.asarray(0.0)
_GET_FORMAT = Time._get_time_fmt
_JULIAN_METHODS = {
    cls: (cls._check_val_type, cls._check_scale, cls.set_jds, cls.subfmts)
    for cls in (formats.TimeJD, formats.TimeMJD)
}
_MIN = 4096


def _dependencies():
    return (
        erfa.utctai,
        erfa.taiutc,
        erfa.taitt,
        erfa.tttai,
        erfa.ufunc.utctai,
        erfa.ufunc.taiutc,
        erfa.ufunc.taitt,
        erfa.ufunc.tttai,
        erfa.ufunc.dat,
        erfa.ufunc.jd2cal,
        erfa.core.check_errwarn,
    )


_ERFA = _dependencies()
_TDB_FUNCS = ("dtdb", "tttdb", "tdbtt", "tdbtcb", "tcbtdb", "tttcg", "tcgtt")
_TDB_DEPS = tuple((getattr(erfa, k), getattr(erfa.ufunc, k)) for k in _TDB_FUNCS)


def _enabled():
    return (
        _SCALE is not None
        and _DAY is not None
        and threading.current_thread() is threading.main_thread()
        and acceleration_enabled()
        and sys.version_info[:2] == (3, 12)
        and astropy.__version__ == "7.2.4"
        and erfa.__version__ == "2.0.1.5"
        and erfa.version.erfa_version == "2.0.1"
        and np.__version__ == "2.5.5"
        and np.geterr() == _ERR
        and _native.short_stack_fp_supported()
        and _native.time_scale is _SCALE
        and _native.day_parts is _DAY
        and utils.two_sum is _MATH[0]
        and utils.two_product is _MATH[1]
        and utils.split is _MATH[2]
    )


def _array(a):
    return (
        type(a) is np.ndarray
        and a.dtype == np.float64
        and a.dtype.metadata is None
        and a.flags.c_contiguous
        and a.flags.aligned
    )


def _batch(a):
    return _array(a) and 1 <= a.ndim <= 6 and _MIN <= a.size <= 1 << 26


def _calendar(noons):
    # Include both sides of every midnight that can be reached by the
    # inverse iteration. Query the current ERFA library on every call.
    lo, hi = noons.min(), noons.max()
    if not (2441319 <= lo <= hi <= 2500000) or hi - lo >= 32768:
        return None
    first = int(lo) - 1
    days = np.arange(first, int(hi) + 3, dtype=np.float64)
    year, month, day, _, status = erfa.ufunc.jd2cal(days, -0.5)
    if status.any():
        return None
    midnight, status = erfa.ufunc.dat(year, month, day, 0.0)
    if status.any():
        return None
    noon, status = erfa.ufunc.dat(year, month, day, 0.5)
    if status.any() or not np.array_equal(midnight, noon):
        return None
    return first, midnight


def _active_split():
    owner = _OWNER.get()
    if owner is not None and Time._set_scale is owner[0]:
        return owner[1]
    return _SPLIT


def _format_split():
    # Accept our own temporary wrapper in the datetime64 input guard.
    if formats.day_frac is _active_split():
        return _SPLIT
    return formats.day_frac


def julian_input(a, b, name, scale, precision, in_subfmt, out_subfmt, mask):
    """Normal single-column JD/MJD input after Astropy's array and mask handling."""
    owner = _OWNER.get()
    text = type(a) is np.ndarray and a.dtype.kind in "SU"
    if (
        type(name) is not str
        or name not in ("jd", "mjd")
        or b is not None
        or mask is not False
        or (text and not (1 <= a.ndim <= 6 and a.size >= _MIN))
        or (not text and not _batch(a))
        or (scale is not None and (type(scale) is not str or scale not in formats.TIME_SCALES))
        or (precision is not None and (type(precision) is not int or not 0 <= precision <= 9))
        or type(in_subfmt) is not str
        or type(out_subfmt) is not str
        or (not text and (in_subfmt != "*" or out_subfmt != "*"))
        or not _enabled()
        or (
            Time._get_time_fmt is not _GET_FORMAT
            and (owner is None or Time._get_time_fmt is not owner[4])
        )
        or Time.FORMATS.get(name) is not _FORMATS[name]
        or formats.day_frac is not _active_split()
        or formats.erfa is not erfa
        or erfa.DJM0 != 2400000.5
    ):
        return None
    cls = _FORMATS[name]
    current = (cls._check_val_type, cls._check_scale, cls.set_jds, cls.subfmts)
    if any(x is not y for x, y in zip(current, _JULIAN_METHODS[cls], strict=True)):
        return None
    if text:
        if getattr(cls._select_subfmts, "__func__", None) is not _SELECT:
            return None
        parts = _julian.parts(a, name, in_subfmt, out_subfmt)
        if parts is None:
            return None
        result = cls(*parts, scale, precision, in_subfmt, out_subfmt, from_jd=True)
        record_dispatch("time.input", "rust", name + ".text")
        return result
    if (
        name == "mjd"
        and _MJD_PARTS is not None
        and getattr(_native, "mjd_parts", None) is _MJD_PARTS
    ):
        parts = _MJD_PARTS(a)
        if parts is not None:
            result = cls(*parts, scale, precision, in_subfmt, out_subfmt, from_jd=True)
            record_dispatch("time.input", "rust", name)
            return result
    # Outside the direct MJD range, retain both rounding steps. Nonfinite
    # values must reach the original format's validation and wrapped error.
    parts = _DAY(a, _ZERO, 0)
    if parts is None:
        return None
    if name == "mjd":
        day, frac = parts
        day += erfa.DJM0
        parts = _DAY(day, frac, 0)
        if parts is None:
            return None
    result = cls(*parts, scale, precision, in_subfmt, out_subfmt, from_jd=True)
    record_dispatch("time.input", "rust", name)
    return result


def julian_output(obj, name, subfmt):
    """Match text JD/MJD and float MJD in TimeBase.to_value, including cache keys."""
    if (
        name == "jd"
        and subfmt is not None
        and type(subfmt) is str
        and subfmt not in ("str", "bytes")
    ):
        return None
    source = vars(obj).get("_time")
    cls = _FORMATS[name]
    method = _MJD_METHOD if name == "mjd" else _NUMERIC_METHOD
    owner = _OWNER.get()
    if (
        _MJD_VALUES is None
        or type(source) not in _FORMATS.values()
        or (subfmt is not None and type(subfmt) is not str)
        or not _batch(a := vars(source).get("_jd1"))
        or not _array(b := vars(source).get("_jd2"))
        or a.shape != b.shape
        or not _enabled()
        or getattr(_native, "mjd_values", None) is not _MJD_VALUES
        or (Time.to_value is not _TO_VALUE and (owner is None or Time.to_value is not owner[5]))
        or Time.replicate is not _REPLICATE
        or "replicate" in vars(obj)
        or "to_value" in vars(source)
        or type(obj.format) is not str
        or Time.FORMATS.get(obj.format) is not type(source)
        or Time.FORMATS.get(name) is not cls
        or cls is not (formats.TimeMJD if name == "mjd" else formats.TimeJD)
        or cls.to_value is not method
        or getattr(cls.value, "fget", None) is not method
        or formats.TimeNumeric.to_value is not _NUMERIC_METHOD
        or cls.subfmts is not _JULIAN_METHODS[cls][3]
        or getattr(cls._select_subfmts, "__func__", None) is not _SELECT
        or getattr(cls._get_allowed_subfmt, "__func__", None) is not _ALLOWED
        or formats.erfa is not erfa
        or erfa.DJM0 != 2400000.5
    ):
        return None
    if subfmt is None:
        subfmt = obj.out_subfmt
        if type(subfmt) is not str:
            return None
        if obj.format != name:
            subfmt = cls._get_allowed_subfmt(subfmt)
    text = subfmt in ("str", "bytes")
    if text and (
        hasattr(cls, "unit") or "unit" in vars(source) or "_select_subfmts" in vars(source)
    ):
        return None
    if not text and (name != "mjd" or subfmt not in ("*", "float")):
        return None
    cache = obj.cache["format"]
    key = (name, subfmt, core.conf.masked_array_type)
    cached = cache.get(key)
    if cached is not None:
        return cached
    result = _julian.render(a, b, name, subfmt) if text else _MJD_VALUES(a, b)
    if result is None:
        return None
    # Cross-format access links the source to a temporary replica even
    # when no computation on that replica is necessary.
    tm = obj if obj.format == name else obj.replicate(format=name)
    value = tm._shaped_like_input(result)
    cache[key] = value
    record_dispatch("time.output", "rust", name + ".text" if text else name)
    return value


def _covered(days):
    # Require an ordinary Earth orientation table with finalized entries.
    # The ordinary path consults this science state for polar motion.
    # Use the current table on every call. No orientation values persist.
    table = iers.earth_orientation_table.get()
    cls = type(table)
    if (
        cls not in _IERS_METHODS
        or (cls.ut1_utc, cls.pm_xy, cls._interpolate) != _IERS_METHODS[cls]
        or "_interpolate" in vars(table)
    ):
        return False
    if (
        "pm_xy" in vars(table)
        or "ut1_utc" in vars(table)
        or len(table) < 8
        or not {"MJD", "PM_x", "PM_y", "UT1_UTC"}.issubset(table.colnames)
    ):
        return False
    mjd = table["MJD"].value
    predictive = table.meta.get("predictive_mjd")
    last = mjd[-1] if predictive is None else min(mjd[-1], predictive)
    return days.min() - 2400000 >= mjd[0] + 3 and days.max() - 2400000 < last - 3


def _exposure_scale(obj, start, scale, a, b):
    """Evaluate Astropy's entire scale chain once per distinct exposure."""
    if (
        _EXPOSURES is None
        or getattr(_native, "exposure_index", None) is not _EXPOSURES
        or _EXPAND is None
        or getattr(_native, "exposure_values", None) is not _EXPAND
        or Time.FORMATS.get("jd") is not _FORMATS["jd"]
        or formats.TimeJD is not _FORMATS["jd"]
        or type(obj).location is not _LOCATION
        or type(obj)._get_delta_tdb_tt is not _TDB_DELTA
        or "_get_delta_tdb_tt" in vars(obj)
        or hasattr(obj, "_delta_tdb_tt")
        or any(
            getattr(erfa, k) is not fn or getattr(erfa.ufunc, k) is not ufunc
            for k, (fn, ufunc) in zip(_TDB_FUNCS, _TDB_DEPS, strict=True)
        )
        or any(
            method in vars(obj) or any(method in vars(cls) for cls in type(obj).__mro__)
            for method in (
                "_get_delta_tt_tdb",
                "_get_delta_tcb_tdb",
                "_get_delta_tdb_tcb",
                "_get_delta_tt_tcg",
                "_get_delta_tcg_tt",
            )
        )
    ):
        return False
    ut1 = start == "ut1" or scale == "ut1"
    if ut1 and (
        type(obj)._get_delta_ut1_utc is not _UT1_GET
        or type(obj)._set_delta_ut1_utc is not _UT1_SET
        or any(
            k in vars(obj) for k in ("_delta_ut1_utc", "_get_delta_ut1_utc", "_set_delta_ut1_utc")
        )
        or hasattr(obj, "_get_delta_utc_ut1")
        or any(
            getattr(erfa, k, None) is not fn or getattr(erfa.ufunc, k, None) is not uf
            for k, fn, uf in _UT1_DEPS
        )
    ):
        return False
    location = obj.location
    if location is not None:
        from astropy.coordinates import EarthLocation

        if type(location) is not EarthLocation or location.ndim:
            return False
    plan = _EXPOSURES(a, b)
    if plan is None:
        return False
    first, labels = plan
    days = a.ravel()[first]
    # Even TT -> TDB consults the live UTC table to approximate UT1.
    calendar = _calendar(days)
    if calendar is None or not np.all((calendar[1] >= 0) & (calendar[1] <= 100)):
        return False

    if ut1 and not _covered(days):
        return False
    # Bypass public input normalization: these are already the two exact JD
    # words. An independent scratch object keeps replica/cache links untouched.
    scratch = object.__new__(Time)
    scratch._location = location
    scratch._format = "jd"
    scratch._time = formats.TimeJD(days, b.ravel()[first], start, 3, "*", "*", from_jd=True)
    _ORIGINAL(scratch, scale)
    jd1, jd2, delta = _EXPAND(
        labels.reshape(a.shape),
        scratch._time.jd1,
        scratch._time.jd2,
        scratch._delta_ut1_utc if ut1 else scratch._delta_tdb_tt,
    )
    result = obj.FORMATS[obj.format](
        jd1,
        jd2,
        scale,
        obj.precision,
        obj.in_subfmt,
        obj.out_subfmt,
        from_jd=True,
    )
    if ut1:
        # The reference setter invalidates linked format caches.
        obj._set_delta_ut1_utc(delta)
    else:
        obj._delta_tdb_tt = delta
    obj._time = result
    record_dispatch("time.scale", "rust", start + scale)
    return True


def convert(obj, scale):
    """Install the new time format only after the entire conversion succeeds."""
    from . import _OVERRIDES
    from . import Time as LocalTime

    if type(obj) not in (Time, LocalTime) or type(scale) is not str:
        return False
    source = vars(obj).get("_time")
    if type(source) not in _FORMATS.values() and all(
        type(source) is not pair[1] for pair in _OVERRIDES.values()
    ):
        return False
    fields = vars(source)
    start = fields.get("_scale")
    a, b = fields.get("_jd1"), fields.get("_jd2")
    if type(start) is not str or not _batch(a):
        return False
    name = type(source).name
    key = tuple(sorted((start, scale)))
    if start + scale not in _ROUTES and key not in _EXPOSURE_HOPS:
        return False
    if (
        not _array(b)
        or b.shape != a.shape
        or not _enabled()
        or core.day_frac is not _active_split()
        or core.erfa is not erfa
        or any(x is not y for x, y in zip(_ERFA, _dependencies(), strict=True))
        or core.MULTI_HOPS.get(key, ())
        != _EXPOSURE_HOPS.get(key, ("tai",) if key == ("tt", "utc") else ())
        or scale not in obj.SCALES
        or type(name) is not str
        or name not in _FORMATS
        or Time.FORMATS.get(name) is not _FORMATS[name]
        or type(source) not in (_FORMATS[name], _OVERRIDES.get(name, (None, None))[1])
        or any(
            method in vars(obj) or any(method in vars(cls) for cls in type(obj).__mro__)
            for method in (
                "_get_delta_utc_tai",
                "_get_delta_tai_utc",
                "_get_delta_tt_tai",
                "_get_delta_tai_tt",
            )
        )
    ):
        return False
    owner = _OWNER.get()
    if Time._set_scale is not _ORIGINAL and (owner is None or Time._set_scale is not owner[0]):
        return False
    if key in _EXPOSURE_HOPS:
        return _exposure_scale(obj, start, scale, a, b)
    calendar = _calendar(a) if "utc" in key else (0, _EMPTY)
    if calendar is None:
        return False
    result = _SCALE(a, b, *calendar, start + scale)
    if result is None:
        return False
    obj._time = obj.FORMATS[obj.format](
        *result, scale, obj.precision, obj.in_subfmt, obj.out_subfmt, from_jd=True
    )
    record_dispatch("time.scale", "rust", start + scale)
    return True


def _parts(val1, val2, divisor):
    if type(val2) is float:
        val2 = np.asarray(val2)
    if not _array(val2) or (val2.ndim != 0 and val2.shape != val1.shape):
        return None
    if divisor is None:
        code = 0
    elif type(divisor) is float and divisor in (1.0, 86400.0):
        code = int(divisor)
    else:
        return None
    result = _DAY(val1, val2, code)
    if result is not None:
        record_dispatch("time.day_frac", "rust", str(code))
    return result


def _arithmetic(a, b, factor, divisor):
    # Called only by the active wrapper, after checking the arithmetic
    # helpers, versions, rounding mode, context and NumPy error policy.
    if (
        _SCALAR is None
        or _SCALED is None
        or getattr(_native, "day_scalar", None) is not _SCALAR
        or getattr(_native, "day_scaled", None) is not _SCALED
        or utils.np is not np
        or np.round is not _NUMERIC[0]
        or np.sign is not _NUMERIC[1]
        or np.where is not _NUMERIC[2]
        or np.asarray is not _NUMERIC[3]
        or np.float64 is not _NUMERIC[4]
        or np.ndarray is not _NUMERIC[5]
        or np.geterrcall() is not None
        or np.getbufsize() != 8192
    ):
        return None
    if factor is not None:
        if divisor is not None:
            return None
        scale, code = factor, 1
    elif divisor is not None:
        scale, code = divisor, 2
    else:
        scale, code = 1.0, 0
    scalar = True
    for x in (a, b, scale):
        if type(x) is np.float64 or type(x) is float:
            continue
        if not _array(x) or x.ndim > 6 or not 1 <= x.size <= 1 << 26:
            return None
        if x.ndim:
            scalar = False
    if scalar:
        result = _SCALAR(a, b, scale, code)
        if result is None:
            return None
        # A zero-dimensional array also yields NumPy scalars after addition.
        record_dispatch("time.day_scalar", "rust", _ARITHMETIC[code])
        return np.float64(result[0]), np.float64(result[1])

    result = _SCALED(np.asarray(a), np.asarray(b), np.asarray(scale), code)
    if result is not None:
        record_dispatch("time.day_array", "rust", _ARITHMETIC[code])
    return result


def _utc_hop(first, second, to_tai):
    """Translate one endpoint. Decline any leap-table diagnostic."""
    if first.size >= _MIN:
        calendar = _calendar(first)
        if calendar is None:
            return None
        return _SCALE(first, second, *calendar, "utctai" if to_tai else "taiutc")

    # ERFA scalar and short-array calls use the live leap-second table.
    # Check before calling ERFA, in particular before it converts to int.
    if first.ndim == 0:
        if not (2441319 <= first.item() <= 2500000 and abs(second.item()) <= 0.5):
            return None
    elif not (2441319 <= first.min() <= first.max() <= 2500000 and np.max(np.abs(second)) <= 0.5):
        return None
    fn = erfa.ufunc.utctai if to_tai else erfa.ufunc.taiutc
    a, b, status = fn(first, second)
    if status.any():
        return None
    return _DAY(np.asarray(a), np.asarray(b), 0)


def _utc_standard(obj):
    if (
        core.erfa is not erfa
        or core.MULTI_HOPS.get(("tai", "utc"), ())
        or any(x is not y for x, y in zip(_ERFA, _dependencies(), strict=True))
        or Time.replicate is not _REPLICATE
        or "replicate" in vars(obj)
        or "_set_scale" in vars(obj)
        or "utc" in TimeDelta.SCALES
        or "tai" not in obj.SCALES
        or "utc" not in obj.SCALES
    ):
        return False
    for key in ("_get_delta_utc_tai", "_get_delta_tai_utc"):
        if key in vars(obj) or any(key in vars(cls) for cls in type(obj).__mro__):
            return False
    return True


def _grid_ok(first, other):
    if first.ndim > 6 or not 1 <= first.size <= 1 << 26:
        return False
    if first.ndim == 0 or other.ndim == 0 or first.shape == other.shape:
        return True
    return (
        first.ndim == 2
        and first.shape[1] == 1
        and other.ndim == 1
        and first.size * other.size <= 1 << 26
    )


def offset(obj, other, subtract):
    """Shift epochs on a continuous scale without materializing a TimeDelta."""
    if type(other) is not u.Quantity or _OFFSETS is None:
        return None
    unit = vars(other).get("_unit")
    divisor = next((d for candidate, d in _DURATIONS if unit is candidate), None)
    if (
        divisor is None
        or other.dtype.kind != "f"
        or other.dtype.itemsize != 8
        or other.dtype.metadata is not None
        or not other.flags.c_contiguous
        or not other.flags.aligned
        or other.ndim > 6
        or not 1 <= other.size <= 1 << 26
        or _SHIFT is None
        or getattr(_native, "shift_epochs", None) is not _SHIFT
        or not _enabled()
        or getattr(_native, "epoch_offsets", None) is not _OFFSETS
    ):
        return None
    source = vars(obj).get("_time")
    if type(source) not in _FORMATS.values():
        return None
    first, second = vars(source).get("_jd1"), vars(source).get("_jd2")
    scale = vars(source).get("_scale")
    owner = _OWNER.get()
    ops = _OPERATORS if owner is None else owner[2:4]
    if (
        not _array(first)
        or not _array(second)
        or first.shape != second.shape
        or not _grid_ok(first, other)
        or type(scale) is not str
        or scale not in ("utc", "tai", "tt", "tcg", "tdb", "tcb", "ut1")
        or (scale != "utc" and scale not in TimeDelta.SCALES)
        or vars(obj).get("_location") is not None
        or Time.FORMATS.get(source.name) is not type(source)
        or Time._set_scale is not (_ORIGINAL if owner is None else owner[0])
        or Time.__add__ is not ops[0]
        or Time.__sub__ is not ops[1]
        or core.TimeDelta is not TimeDelta
        or (TimeDelta.__new__, TimeDelta.__init__, TimeDelta._get_time_fmt) != _DELTA
        or tuple(TimeDelta.FORMATS.items()) != _DELTA_FORMATS
        or utils.quantity_day_frac is not _QDAY
        or formats.quantity_day_frac is not _QDAY
        or any(m.day_frac is not _active_split() for m in (core, formats, utils))
    ):
        return None

    # The native integer view keeps the original byte order of a FITS column.
    values = np.asarray(other).view(np.uint64)
    args = (divisor, not other.dtype.isnative, subtract)
    utc = scale == "utc"
    if utc:
        if not _utc_standard(obj):
            return None
        atomic = _utc_hop(first, second, True)
        if atomic is None:
            return None
        first, second = atomic
    if not utc and not first.ndim and other.size >= _MIN:
        operation = "time.offset"
        result = _OFFSETS(values, (first.item(), second.item()), *args)
    else:
        operation = "time.utc_offset" if utc else "time.grid_offset"
        result = _SHIFT(first, second, values, *args)
    if result is None:
        return None
    if utc:
        result = _utc_hop(*result, False)
        if result is None:
            return None

    # Use the original replica, including formatting, info and cache links.
    # The reference drops both time-dependent corrections. Returning from
    # TAI recreates the format object, while a continuous scale keeps it.
    out = obj.replicate()
    for attr in ("_delta_ut1_utc", "_delta_tdb_tt"):
        if hasattr(out, attr):
            delattr(out, attr)
    if utc:
        out._time = out.FORMATS[out.format](
            *result, scale, out.precision, out.in_subfmt, out.out_subfmt, from_jd=True
        )
    else:
        out._time.jd1, out._time.jd2 = result
        out._set_scale(obj.scale)
    record_dispatch(operation, "rust", "subtract" if subtract else "add")
    return out


def _grouping_enabled():
    return (
        _EXPOSURES is not None
        and _SUBSET is not None
        and _EXPAND is not None
        and getattr(_native, "exposure_index", None) is _EXPOSURES
        and getattr(_native, "exposure_subset", None) is _SUBSET
        and getattr(_native, "exposure_values", None) is _EXPAND
        and _enabled()
    )


def _sidereal(function, name, *args):
    a, b = args[:2]
    if not _batch(a) or not all(_array(x) and x.shape == a.shape for x in args[1:]):
        return function(*args)
    plan = _EXPOSURES(a, b)
    if plan is None:
        return function(*args)
    first, labels = plan
    second = () if len(args) == 2 else _SUBSET(first, labels, *args[2:])
    if second is None:
        return function(*args)
    compact = function(a.ravel()[first], b.ravel()[first], *second)
    out = compact[labels.reshape(a.shape)]
    record_dispatch("time.sidereal_time", "rust", name)
    return out


def call_erfa(obj, function, scales):
    # Keep the original sequence of scale accesses and the original polar
    # motion, longitude and mask handling. Reduce only the ERFA arguments.
    if type(scales) is tuple and all(type(s) is str for s in scales):
        for name, original, ufunc, required in _APPARENT:
            if (
                function is original
                and scales == required
                and getattr(erfa, name, None) is original
                and getattr(erfa.ufunc, name, None) is ufunc
                and _grouping_enabled()
            ):
                return _CALL_ERFA(obj, lambda *args: _sidereal(original, name, *args), scales)
    return _CALL_ERFA(obj, function, scales)


def light_travel(obj, skycoord, kind, location, ephemeris):
    if (
        type(kind) is str
        and kind.lower() in ("barycentric", "heliocentric")
        and (ephemeris is None or type(ephemeris) is str and ephemeris == "builtin")
        and type(source := vars(obj).get("_time")) in _FORMATS.values()
        and _batch(vars(source).get("_jd1"))
        and _grouping_enabled()
    ):
        from . import _observer

        out = _observer.correction(obj, skycoord, kind.lower(), location, ephemeris)
        if out is not None:
            return out
    return _LIGHT(obj, skycoord, kind=kind, location=location, ephemeris=ephemeris)


@contextmanager
def scope():
    """Accelerate ordinary time scales and observer operations on the original class."""
    modules = (core, formats, utils)
    if (
        _OWNER.get() is not None
        or not _enabled()
        or Time._set_scale is not _ORIGINAL
        or "_set_scale" in vars(Time)
        or any(module.day_frac is not _SPLIT for module in modules)
    ):
        yield
        return

    @wraps(_SPLIT)
    def split(val1, val2, factor=None, divisor=None):
        # A standalone TimeDelta or a UTC epoch still goes through the
        # ordinary constructor. Decode nonnative quantity seconds once.
        if (
            type(val1) is np.ndarray
            and val1.dtype.kind == "f"
            and val1.dtype.itemsize == 8
            and not val1.dtype.isnative
            and val1.dtype.metadata is None
            and val1.flags.c_contiguous
            and val1.flags.aligned
            and 1 <= val1.ndim <= 6
            and _MIN <= val1.size <= 1 << 26
            and type(val2) is float
            and factor is None
            and _active_split() is split
            and _enabled()
        ):
            result = _parts(val1.byteswap().view(np.float64), val2, divisor)
            if result is not None:
                return result
        if _active_split() is split and _enabled():
            if factor is None and _batch(val1):
                result = _parts(val1, val2, divisor)
                if result is not None:
                    return result
            result = _arithmetic(val1, val2, factor, divisor)
            if result is not None:
                return result
        return _SPLIT(val1, val2, factor, divisor)

    @wraps(_ORIGINAL)
    def change(self, scale):
        if type(self) is Time and _active_split() is split and convert(self, scale):
            return
        return _ORIGINAL(self, scale)

    @wraps(_OPERATORS[0])
    def add(self, other):
        if type(self) is Time and _active_split() is split:
            result = offset(self, other, False)
            if result is not None:
                return result
        return _OPERATORS[0](self, other)

    @wraps(_OPERATORS[1])
    def sub(self, other):
        if type(self) is Time and _active_split() is split:
            result = offset(self, other, True)
            if result is not None:
                return result
        return _OPERATORS[1](self, other)

    @wraps(_GET_FORMAT)
    def parse(self, *args, **kwargs):
        if type(self) is Time and len(args) == 8 and not kwargs and _active_split() is split:
            result = julian_input(*args)
            if result is not None:
                return result
        return _GET_FORMAT(self, *args, **kwargs)

    @wraps(_TO_VALUE)
    def output(self, format, subfmt="*"):
        if (
            type(self) is Time
            and type(format) is str
            and format in ("mjd", "jd")
            and _active_split() is split
        ):
            result = julian_output(self, format, subfmt)
            if result is not None:
                return result
        return _TO_VALUE(self, format, subfmt)

    @wraps(_CALL_ERFA)
    def sidereal(self, function, scales):
        if type(self) is Time and Time._call_erfa is sidereal and _active_split() is split:
            return call_erfa(self, function, scales)
        return _CALL_ERFA(self, function, scales)

    @wraps(_LIGHT)
    def delay(self, skycoord, kind="barycentric", location=None, ephemeris=None):
        if type(self) is Time and Time.light_travel_time is delay and _active_split() is split:
            return light_travel(self, skycoord, kind, location, ephemeris)
        return _LIGHT(self, skycoord, kind, location, ephemeris)

    token = _OWNER.set((change, split, add, sub, parse, output, sidereal, delay))
    try:
        Time._set_scale = change
        if Time._call_erfa is _CALL_ERFA:
            Time._call_erfa = sidereal
        if Time.light_travel_time is _LIGHT:
            Time.light_travel_time = delay
        if Time._get_time_fmt is _GET_FORMAT and "_get_time_fmt" not in vars(Time):
            Time._get_time_fmt = parse
        if Time.to_value is _TO_VALUE and "to_value" not in vars(Time):
            Time.to_value = output
        if Time.__add__ is _OPERATORS[0] and Time.__sub__ is _OPERATORS[1]:
            Time.__add__, Time.__sub__ = add, sub
        for module in modules:
            module.day_frac = split
        yield
    finally:
        if Time.light_travel_time is delay:
            Time.light_travel_time = _LIGHT
        if Time._call_erfa is sidereal:
            Time._call_erfa = _CALL_ERFA
        if vars(Time).get("_get_time_fmt") is parse:
            del Time._get_time_fmt
        if vars(Time).get("to_value") is output:
            del Time.to_value
        if Time.__add__ is add:
            Time.__add__ = _OPERATORS[0]
        if Time.__sub__ is sub:
            Time.__sub__ = _OPERATORS[1]
        for module in modules:
            if module.day_frac is split:
                module.day_frac = _SPLIT
        if vars(Time).get("_set_scale") is change:
            del Time._set_scale
        _OWNER.reset(token)
