"""Batched custom calendar strings with Astropy's own calendar conversion."""

import sys
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
from functools import wraps
from types import BuiltinFunctionType

import astropy
import erfa
import numpy as np
from astropy.extern import _strptime as parser
from astropy.time import Time, core, formats

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_PARSE = vars(Time)["strptime"]
_PRINT = vars(Time)["strftime"]
_OWNER = ContextVar("rastropy_time_text", default=None)
_MIN = 256
_MAX = 4_000_000
_KERNELS = {
    name: getattr(_native, name, None)
    for name in ("time_text_groups", "time_text_parse", "time_text_format")
}
_ISO = formats.TimeISO
_ISOT = formats.TimeISOT
_PYTHON = _ISO.get_jds_python
_SOURCE = tuple(cls for cls in Time.FORMATS.values() if cls.__module__ == formats.__name__)
_ORIGINALS = tuple(
    (obj, name, getattr(obj, name))
    for obj, names in (
        (Time, "replicate _apply _init_from_vals _get_time_fmt __init__ __new__ precision"),
        (core, "date strftime _strptime np"),
        (np, "asarray array nditer stack"),
        (formats, "day_frac erfa np TimeISO TimeISOT _parse_times"),
        (_ISOT, "set_jds get_jds_fast _fast_parser subfmts jd1 jd2"),
        (_ISO, "str_kwargs subfmts jd1 jd2 parse_string _check_scale"),
        (formats.TimeString, "parse_string get_jds_python"),
        (parser, "_strptime _getlang _cache_lock"),
        (erfa, "d2dtf dtf2d"),
        (erfa.ufunc, "d2dtf dtf2d"),
        (erfa.core, "check_errwarn"),
    )
    for name in names.split()
)
_SELECT = _ISO._select_subfmts.__func__


def _ready():
    return (
        threading.current_thread() is threading.main_thread()
        and acceleration_enabled()
        and astropy.__version__ == "7.2.4"
        and np.__version__ in ("2.4.6", "2.5.5")
        and erfa.__version__ == "2.0.1.5"
        and sys.byteorder == "little"
        and np.dtype(np.intp).itemsize == 8
        and core.strftime is time.strftime
        and core.date is date
        and Time.FORMATS.get("iso") is _ISO
        and Time.FORMATS.get("isot") is _ISOT
        and getattr(_ISO._select_subfmts, "__func__", None) is _SELECT
        and all(getattr(obj, name, None) is value for obj, name, value in _ORIGINALS)
        and all(
            type(kernel) is BuiltinFunctionType
            and getattr(_native, name, None) is kernel
            and kernel.__self__ is _native
            and kernel.__name__ == name
            for name, kernel in _KERNELS.items()
        )
    )


def _bound(which, original):
    owner = _OWNER.get()
    bound = vars(Time).get(which)
    return bound is original or (owner is not None and owner.get(which) is bound and which in owner)


def _groups(first, second=None):
    def raw(a):
        return a.reshape(-1).view(np.uint8).reshape(a.size, -1)

    return _native.time_text_groups(raw(first), None if second is None else raw(second))


def _ordinary(a):
    return (
        type(a) is np.ndarray
        and 1 <= a.ndim <= 6
        and _MIN <= a.size <= _MAX
        and a.flags.c_contiguous
        and a.flags.aligned
        and a.dtype.isnative
        and a.dtype.metadata is None
    )


def _quiet(values, scale):
    # The original ISOT C parser supplies the *actual* second, including
    # its last fractional bit. Only compress a warning-free ERFA operation.
    chars = values.view((np.uint32, 30)).astype(formats._parse_times.dt_u1)
    fields = _ISOT._fast_parser(chars)
    *_, status = erfa.ufunc.dtf2d(
        scale.upper().encode("ascii"),
        *(fields[k] for k in ("year", "month", "day", "hour", "minute", "second")),
    )
    return not status.any()


def parse(cls, time_string, format_string, options):
    if (
        not _bound("strptime", _PARSE)
        or type(format_string) is not str
        or not 1 <= len(format_string) <= 96
        or not format_string.isascii()
        or any(type(k) is not str or k not in ("scale", "precision", "format") for k in options)
        or not _ready()
        or formats.conf.use_fast_parser not in ("True", "force")
        or type(parser._regex_cache) is not dict
        or parser._CACHE_MAX_SIZE != 5
    ):
        return None
    scale = options.get("scale")
    precision = options.get("precision")
    fmt = options.get("format")
    if (
        scale is not None
        and (type(scale) is not str or scale not in Time.SCALES)
        or precision is not None
        and (type(precision) is not int or not 0 <= precision <= 9)
        or fmt is not None
        and type(fmt) is not str
    ):
        return None
    values = time_string
    if type(values) in (tuple, list) and _MIN <= len(values) <= _MAX:
        # Avoid replaying user array protocols or coercions after a decline.
        kind = type(values[0])
        if kind not in (bytes, str) or not all(type(v) is kind and len(v) <= 96 for v in values):
            return None
        values = np.asarray(values)
    if not _ordinary(values) or values.dtype.kind not in "US":
        return None
    unit = 4 if values.dtype.kind == "U" else 1
    if not 1 <= values.itemsize <= unit * 96:
        return None

    groups = _groups(values)
    rows = values.reshape(-1)
    reduced = rows if groups is None else rows[groups[0]]
    raw = reduced.view(np.uint8).reshape(len(reduced), -1)
    packed = _native.time_text_parse(raw, unit, format_string)
    if packed is None:
        return None

    # Reproduce the bundled parser's locale and regex cache transitions. A
    # miss can leave six entries. The next call clears an oversized cache.
    for value in rows[:2]:
        parser._strptime(str(value) if unit == 4 else value.item().decode("ascii"), format_string)

    normalized = packed.view("U30").reshape(-1)
    if groups is not None and not _quiet(normalized, scale or "utc"):
        normalized = normalized[groups[1]]
        groups = None
    kwargs = options.copy()
    kwargs.pop("format", None)
    if groups is None:
        result = cls(normalized.reshape(values.shape), format="isot", **kwargs)
    else:
        result = cls(normalized, format="isot", **kwargs)
        # Expanding both arrays together avoids broadcasting one compressed
        # array against the other. The format object hasn't escaped or cached
        # any derived value. Advanced indexing creates two fresh owned arrays.
        indices = groups[1].reshape(values.shape)
        obj = result._time
        obj._jd1, obj._jd2 = obj.jd1[indices], obj.jd2[indices]
    record_dispatch("time.strptime", "rust", "distinct" if groups is None else "repeated")
    if fmt is not None:
        result.format = fmt
    return result


def _jd_arrays(a, b):
    return _ordinary(a) and _ordinary(b) and a.dtype == b.dtype == np.float64 and a.shape == b.shape


def calendar(scale, precision, a, b, *, compress):
    """Return ERFA fields and an optional map back to original row order."""
    if compress and _jd_arrays(a, b):
        groups = _groups(a, b)
        if groups is not None:
            first, inverse = groups
            *fields, status = erfa.ufunc.d2dtf(
                scale, precision, a.reshape(-1)[first], b.reshape(-1)[first]
            )
            if not status.any():
                return fields, inverse
    return erfa.d2dtf(scale, precision, a, b), None


def _width(pattern, precision):
    # Exclude locale-, timezone- and platform-dependent directives. %f is
    # replaced before the libc call by Astropy, including inside "%%f".
    if not 1 <= len(pattern) <= 96 or not pattern.isascii() or "%%f" in pattern:
        return 0
    it = iter(pattern)
    n = 0
    for c in it:
        if c == "%":
            code = next(it, None)
            if code is None or code not in "YymdjHMSf%":
                return 0
            n += {"Y": 4, "j": 3, "f": max(1, precision), "%": 1}.get(code, 2)
        elif " " <= c <= "~":
            n += 1
        else:
            return 0
    return n if n <= 96 else 0


def render(obj, pattern):
    from . import _NATIVE_CLASSES

    if (
        type(pattern) is not str
        or not _bound("strftime", _PRINT)
        or not _ready()
        or sys.platform != "linux"
        or "replicate" in vars(obj)
        or type(vars(obj).get("_time")) not in (*_SOURCE, *_NATIVE_CLASSES)
    ):
        return None
    source = obj._time
    a, b = vars(source).get("_jd1"), vars(source).get("_jd2")
    precision = vars(source).get("_precision")
    if (
        not _jd_arrays(a, b)
        or type(precision) is not int
        or not 0 <= precision <= 9
        or type(vars(source).get("_out_subfmt")) is not str
        or type(vars(source).get("_scale")) is not str
        or vars(source).get("_scale") not in Time.SCALES
    ):
        return None
    width = _width(pattern, precision)
    if (
        not width
        or width * a.size > 128_000_000
        or not 2_100_000 <= a.min() <= a.max() <= 5_000_000
        or not -1 <= b.min() <= b.max() <= 1
    ):
        return None
    # Use the same replication and output subformat selection as str_kwargs.
    fmt = obj.replicate("iso")._time
    scale = (fmt.scale.upper().encode("ascii"),)
    (year, month, day, clock), inverse = calendar(scale, precision, fmt.jd1, fmt.jd2, compress=True)
    fmt._select_subfmts(fmt.out_subfmt)[0]
    fields = np.stack([year, month, day, clock["h"], clock["m"], clock["s"], clock["f"]])
    packed = _native.time_text_format(fields.reshape(7, -1), precision, pattern)
    if packed is None:
        raise RuntimeError("inconsistent internal calendar fields")
    text = packed.view(f"U{width}").reshape(-1)
    values = text.copy() if inverse is None else text[inverse]
    record_dispatch("time.strftime", "rust", "distinct" if inverse is None else "repeated")
    return values.reshape(obj.shape)


@contextmanager
def scope():
    """Apply to pre-existing Time aliases in this synchronous main-thread context."""
    from . import _ACTIVE_VALUE, _ORIGINAL_VALUE, _output_scope, _String

    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("time string acceleration requires the main thread")
    if (
        _OWNER.get() is not None
        or not _ready()
        or vars(Time).get("strptime") is not _PARSE
        or vars(Time).get("strftime") is not _PRINT
        or "get_jds_python" in vars(_ISO)
        or _ISO.get_jds_python is not _PYTHON
        or (_String.value is not _ORIGINAL_VALUE and _String.value is not _ACTIVE_VALUE.get())
    ):
        yield
        return
    owner = {}

    @classmethod
    @wraps(_PARSE.__func__)
    def strptime(cls, time_string, format_string, **kwargs):
        if cls is Time and _OWNER.get() is owner and owner:
            result = parse(cls, time_string, format_string, kwargs)
            if result is not None:
                return result
        return _PARSE.__func__(cls, time_string, format_string, **kwargs)

    @wraps(_PRINT)
    def strftime(self, format_spec):
        if type(self) is Time and _OWNER.get() is owner and owner:
            result = render(self, format_spec)
            if result is not None:
                return result
        return _PRINT(self, format_spec)

    @wraps(_PYTHON)
    def python(self, val1, val2):
        if type(self) in (_ISO, _ISOT) and _OWNER.get() is owner and owner:
            result = utc_rows(self, val1, val2)
            if result is not None:
                return result
        return _PYTHON(self, val1, val2)

    owner.update(strptime=strptime, strftime=strftime, python=python)
    token = _OWNER.set(owner)
    try:
        Time.strptime = strptime
        Time.strftime = strftime
        _ISO.get_jds_python = python
        with _output_scope():
            yield
    finally:
        if vars(_ISO).get("get_jds_python") is python:
            del _ISO.get_jds_python
        for name, original in (("strptime", _PARSE), ("strftime", _PRINT)):
            if vars(Time).get(name) is owner[name]:
                setattr(Time, name, original)
        owner.clear()
        _OWNER.reset(token)


def utc_rows(fmt, values, val2):
    """Only replace the Python parser after Astropy has selected it."""
    from . import _NativeISO, _NativeISOT

    kind = type(fmt)
    owner = _OWNER.get()
    if (
        kind not in (_ISO, _ISOT, _NativeISO, _NativeISOT)
        or val2 is not None
        or not _ordinary(values)
        or values.dtype.kind not in "US"
        or not _ready()
        or kind.parse_string is not _ISO.parse_string
        or "parse_string" in vars(fmt)
        or type(fmt.in_subfmt) is not str
        or fmt.in_subfmt not in ("*", "date_hms")
        or (fmt._scale is not None and (type(fmt._scale) is not str or fmt._scale != "utc"))
        or (
            _ISO.get_jds_python is not _PYTHON
            and (not owner or _ISO.get_jds_python is not owner["python"])
        )
        or _ISOT.get_jds_python is not _ISO.get_jds_python
        or np.geterr() != {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
        or not _native.short_stack_fp_supported()
    ):
        return None
    unit = 4 if values.dtype.kind == "U" else 1
    if not 22 * unit <= values.itemsize <= 96 * unit:
        return None
    rows = values.reshape(-1)
    if not rows[0].endswith("Z" if unit == 4 else b"Z"):
        return None
    groups = _groups(values)
    reduced = rows if groups is None else rows[groups[0]]
    pattern = "%Y-%m-%dT%H:%M:%S.%fZ" if kind in (_ISOT, _NativeISOT) else "%Y-%m-%d %H:%M:%S.%fZ"
    fields = _native.time_text_parse(
        reduced.view(np.uint8).reshape(len(reduced), -1), unit, pattern, nanosecond_fields=True
    )
    if fields is None:
        return None
    fmt._select_subfmts(fmt.in_subfmt)
    if fmt.scale != "utc":
        return None
    year, month, day, hour, minute, sec, ns = fields.view(np.int32).T
    # Python's float(".123") and correctly rounded division of the exact
    # integers 123000000 and 10**9 round the same rational once. The integer
    # seconds are then added in a separate binary64 operation, as in Astropy.
    numbers = (year, month, day, hour, minute, sec + ns / 1_000_000_000.0)
    if groups is not None:
        first, second, status = erfa.ufunc.dtf2d(b"UTC", *numbers)
        if not status.any():
            p, q = formats.day_frac(first, second)
            indices = groups[1].reshape(values.shape)
            record_dispatch("time.utc_strings", "rust", "repeated")
            return p[indices], q[indices]
        numbers = tuple(field[groups[1]] for field in numbers)
    jd = erfa.dtf2d(b"UTC", *(v.reshape(values.shape) for v in numbers))
    record_dispatch("time.utc_strings", "rust", "distinct")
    return formats.day_frac(*jd)
