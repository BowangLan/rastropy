"""Convert Python datetime and timedelta batches at Astropy's format boundary."""

import datetime as dt
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from zoneinfo import ZoneInfo

import erfa
import numpy as np
from astropy import units as u
from astropy.time import Time, TimeDelta, formats, utils

from rastropy import _native
from rastropy._config import record_dispatch

from . import _scales

_DATE = formats.TimeDatetime
_DELTA = formats.TimeDeltaDatetime
_DATE_IN = _DATE.set_jds
_DATE_OUT = _DATE.to_value
_DATE_VALUE = _DATE.value
_DELTA_IN = _DELTA.set_jds
_DELTA_VALUE = _DELTA.value
_TZ = formats.TimezoneInfo
_TZ_INIT = _TZ.__init__
_TZ_OFFSET = _TZ.utcoffset
_TZ_BODY = getattr(_TZ_INIT, "__wrapped__", None)
_CLOCK = np.dtype([(key, np.int32) for key in "hmsf"], align=True)
_ACTIVE = ContextVar("rastropy_time_objects", default=None)
_DATETIME, _TIMEDELTA, _TIMEZONE = dt.datetime, dt.timedelta, dt.timezone
_DTYPES = tuple(
    (cls, cls._check_val_type, cls._check_scale, cls.jd1, cls.jd2, cls.subfmts)
    for cls in (_DATE, _DELTA)
)
_TIME_FIELDS = getattr(_native, "time_fields", None)
_TIME_OBJECTS = getattr(_native, "time_objects", None)
_DELTA_FIELDS = getattr(_native, "delta_fields", None)
_DELTA_OBJECTS = getattr(_native, "delta_objects", None)
_SPLIT = formats.day_frac
_ERFA = (erfa.d2dtf, erfa.ufunc.d2dtf, erfa.dtf2d, erfa.ufunc.dtf2d, erfa.core.check_errwarn)
_NUMPY = (np.nditer, np.sign, np.round, np.where)
_MAX = 8_000_000


def _interfaces():
    return (_DATE.set_jds, _DATE.to_value, _DATE.value, _DELTA.set_jds, _DELTA.value)


_ORIGINAL = _interfaces()


def _trusted(obj, cls):
    current = _ACTIVE.get()
    hooks = _ORIGINAL if current is None else current[0]
    if (
        not _scales._enabled()
        or any(x is None for x in (_TIME_FIELDS, _TIME_OBJECTS, _DELTA_FIELDS, _DELTA_OBJECTS))
        or _interfaces() != hooks
        or formats.TimeDatetime is not _DATE
        or formats.TimeDeltaDatetime is not _DELTA
        or (Time if cls is _DATE else TimeDelta).FORMATS.get("datetime") is not cls
        or formats.datetime is not dt
        or dt.datetime is not _DATETIME
        or dt.timedelta is not _TIMEDELTA
        or formats.np is not np
        or utils.np is not np
        or _scales._format_split() is not _SPLIT
        or utils.day_frac is not _scales._active_split()
        or _NUMPY != (np.nditer, np.sign, np.round, np.where)
        or getattr(_native, "time_objects", None) is not _TIME_OBJECTS
        or getattr(_native, "time_fields", None) is not _TIME_FIELDS
        or getattr(_native, "delta_objects", None) is not _DELTA_OBJECTS
        or getattr(_native, "delta_fields", None) is not _DELTA_FIELDS
        or type(obj._scale) not in (str, type(None))
    ):
        return False
    if cls is _DATE and (
        type(obj) not in (_DATE, LocalDatetime)
        or formats.erfa is not erfa
        or _ERFA
        != (erfa.d2dtf, erfa.ufunc.d2dtf, erfa.dtf2d, erfa.ufunc.dtf2d, erfa.core.check_errwarn)
    ):
        return False
    if cls is _DELTA and type(obj) is not _DELTA:
        return False
    return all(
        c._check_val_type is check
        and c._check_scale is scale
        and c.jd1 is first
        and c.jd2 is second
        and c.subfmts is sub
        for c, check, scale, first, second, sub in _DTYPES
    )


def _batch(x, dtype):
    return (
        type(x) is np.ndarray
        and x.dtype == dtype
        and x.dtype.metadata is None
        and x.flags.c_contiguous
        and x.flags.aligned
        and 1 <= x.ndim <= 6
        and 256 <= x.size <= _MAX
    )


def _read(obj, a, b, cls):
    # Keep Astropy's type checks, scale validation, masking and constructor.
    if b is not None or not _batch(a, object) or not _trusted(obj, cls):
        return False
    if cls is _DELTA:
        obj._check_scale(obj._scale)
        parts = _DELTA_FIELDS(a)
        if parts is None:
            return False
    else:
        values = _TIME_FIELDS(a)
        if values is None:
            return False
        fields, seconds = values
        args = [x.reshape(a.shape) for x in (*fields, seconds)]
        jd1, jd2 = erfa.dtf2d(obj.scale.upper().encode("ascii"), *args)
        parts = formats.day_frac(jd1, jd2)
    obj.jd1, obj.jd2 = parts
    record_dispatch("time.datetime_input" if cls is _DATE else "time.timedelta_input", "rust")
    return True


def _output_ok(obj, cls):
    a, b = obj.jd1, obj.jd2
    return (
        _batch(a, np.float64)
        and _batch(b, np.float64)
        and a.shape == b.shape
        and _trusted(obj, cls)
    )


def _duration(obj):
    if not _output_ok(obj, _DELTA):
        return None
    out = _DELTA_OBJECTS(obj.jd1, obj.jd2)
    if out is not None:
        record_dispatch("time.timedelta", "rust")
    return out


def _standard_zone(zone):
    # Astropy constructs a fresh TimezoneInfo() as the zero-offset origin
    # for each element. Only substitute the builtin UTC singleton for
    # the standard constructor and its unaltered zero-day defaults.
    if (
        type(zone) not in (_TIMEZONE, ZoneInfo)
        or dt.timezone is not _TIMEZONE
        or formats.TimezoneInfo is not _TZ
        or _TZ.__init__ is not _TZ_INIT
        or _TZ.utcoffset is not _TZ_OFFSET
        or _TZ_BODY is None
        or getattr(_TZ_INIT, "__wrapped__", None) is not _TZ_BODY
    ):
        return False
    defaults = _TZ_BODY.__defaults__
    return (
        type(defaults) is tuple
        and len(defaults) == 3
        and defaults[2] is None
        and all(
            type(x) is u.Quantity
            and x.unit is u.d
            and x.shape == ()
            and x.dtype == np.float64
            and x.view(np.ndarray).tobytes() == bytes(8)
            for x in defaults[:2]
        )
    )


def _calendar(obj, zone, subfmt):
    if (
        (subfmt is not None and (type(subfmt) is not str or subfmt != "*"))
        or not _output_ok(obj, _DATE)
        or (zone is not None and (obj._scale != "utc" or not _standard_zone(zone)))
    ):
        return None
    if subfmt is not None:
        obj._select_subfmts(subfmt)
    a, b = obj.jd1, obj.jd2
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        return None
    # The raw ufunc returns per-element status without translating it
    # into warnings. Delegate the *whole* call on a warning, leap or error.
    y, m, d, clock, status = erfa.ufunc.d2dtf(obj.scale.upper().encode("ascii"), 6, a, b)
    if status.any() or clock.dtype != _CLOCK or not clock.flags.c_contiguous:
        return None
    result = _TIME_OBJECTS(y, m, d, clock.view(np.int32).reshape(-1, 4), zone is not None)
    if result is None:
        return None
    if zone is not None and zone is not _TIMEZONE.utc:
        # Use the original timezone database, including ambiguous DST folds.
        converted = np.fromiter(
            (t.astimezone(zone) for t in result.flat), dtype=object, count=a.size
        )
        converted.resize(a.shape)
        result = converted
    record_dispatch("time.datetime", "rust", "naive" if zone is None else "aware")
    return result


class LocalDatetime(_DATE):
    """Local format only. Inherit the name to leave Astropy's registry intact."""

    def set_jds(self, val1, val2):
        if not _read(self, val1, val2, _DATE):
            return super().set_jds(val1, val2)

    def to_value(self, timezone=None, leap_second_strict="raise", parent=None, out_subfmt=None):
        out = _calendar(self, timezone, out_subfmt)
        if out is None:
            return super().to_value(timezone, leap_second_strict, parent, out_subfmt)
        return out

    @property
    def value(self):
        out = _calendar(self, None, None)
        return super().value if out is None else out


@contextmanager
def scope():
    """Scope original class conversions, including aliases imported before entry."""
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("datetime acceleration requires the main thread")
    if _ACTIVE.get() is not None or _interfaces() != _ORIGINAL or not _scales._enabled():
        yield
        return
    owner = []

    def active():
        return (
            _ACTIVE.get() is owner
            and owner[1]
            and threading.current_thread() is threading.main_thread()
        )

    @wraps(_DATE_IN)
    def date_in(self, val1, val2):
        if not active() or not _read(self, val1, val2, _DATE):
            return _DATE_IN(self, val1, val2)

    @wraps(_DELTA_IN)
    def delta_in(self, val1, val2):
        if not active() or not _read(self, val1, val2, _DELTA):
            return _DELTA_IN(self, val1, val2)

    @wraps(_DATE_OUT)
    def date_out(self, timezone=None, leap_second_strict="raise", parent=None, out_subfmt=None):
        if active():
            result = _calendar(self, timezone, out_subfmt)
            if result is not None:
                return result
        return _DATE_OUT(self, timezone, leap_second_strict, parent, out_subfmt)

    @wraps(_DELTA_VALUE.fget)
    def delta_out(self):
        if active():
            result = _duration(self)
            if result is not None:
                return result
        return _DELTA_VALUE.fget(self)

    installed = (
        date_in,
        date_out,
        _DATE_VALUE.getter(date_out),
        delta_in,
        _DELTA_VALUE.getter(delta_out),
    )
    owner.extend((installed, True))
    token = _ACTIVE.set(owner)
    changes = []
    try:
        for (cls, attr), orig, hook in zip(
            (
                (_DATE, "set_jds"),
                (_DATE, "to_value"),
                (_DATE, "value"),
                (_DELTA, "set_jds"),
                (_DELTA, "value"),
            ),
            _ORIGINAL,
            installed,
            strict=True,
        ):
            setattr(cls, attr, hook)
            changes.append((cls, attr, orig, hook))
        yield
    finally:
        owner[1] = False
        for cls, attr, orig, hook in reversed(changes):
            if vars(cls).get(attr) is hook:
                setattr(cls, attr, orig)
        _ACTIVE.reset(token)
