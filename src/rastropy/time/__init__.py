"""Time with guarded Rust datetime64 conversion and calendar string assembly."""

import copy as _copy
import threading as _threading
from collections.abc import MutableMapping as _MutableMapping
from contextlib import contextmanager as _contextmanager
from contextvars import ContextVar as _ContextVar
from datetime import datetime as _datetime
from functools import wraps as _wraps

import astropy as _astropy
import astropy.time as _reference
import erfa as _erfa
import numpy as np
from astropy.time import *  # noqa: F403
from astropy.time import Time as _Time
from astropy.time import formats as _formats
from astropy.time.core import TimeInfo as _TimeInfo
from astropy.time.formats import (
    TimeDatetime64 as _Datetime64,
)
from astropy.time.formats import (
    TimeISO as _ISO,
)
from astropy.time.formats import (
    TimeISOT as _ISOT,
)
from astropy.time.formats import (
    TimeString as _String,
)
from astropy.time.formats import (
    TimeYearDayTime as _YDAY,
)

from rastropy import _native
from rastropy._compat import bind_local_exports as _bind_exports
from rastropy._compat import cache_loaded_aliases as _cache_aliases
from rastropy._config import acceleration_enabled as _enabled
from rastropy._config import record_dispatch as _record

from . import _objects, _order, _scales, _text

_cache_aliases(_reference)
__all__ = [name for name in dir(_reference) if not name.startswith("_")]
_ORIGINAL_STR_KWARGS = _String.str_kwargs
_ORIGINAL_FORMAT_STRING = _String.format_string
_PARTS = _native.datetime64_parts
_ORIGINAL_INPUT = _Datetime64.set_jds
_ORIGINAL_VALUE = _String.value
_ACTIVE_VALUE = _ContextVar("rastropy_calendar_scope", default=None)
_ACTIVE_INPUT = _ContextVar("rastropy_datetime64_scope", default=None)
_PARSER_METHODS = (
    _String.set_jds,
    _String.get_jds_python,
    _Datetime64.parse_string,
    _formats.day_frac,
    _erfa.dtf2d,
    _erfa.ufunc.dtf2d,
    _erfa.ufunc.jd2cal,
)
_DAY_TICKS = {
    "D": 1,
    "m": 1440,
    "s": 86400,
    "ms": 86_400_000,
    "us": 86_400_000_000,
    "ns": 86_400_000_000_000,
}


def _utc_days(first, last):
    # Only post-1971 UTC without rate drift. Ask the active ERFA library
    # about every day in this interval, including leap-table updates.
    if first < 730 or last > 2932896 or last - first >= 32768:
        return None
    dates = np.arange(first, last + 1, dtype=np.float64)
    y, m, d, _, status = _erfa.ufunc.jd2cal(2440587.5, dates)
    if status.any():
        return None
    midnight, noon, status = _erfa.ufunc.dtf2d(b"UTC", y, m, d, 12, 0, 0.0)
    if status.any() or not np.array_equal(midnight, 2440587.5 + dates):
        # Preserve the reference warning count for dubious years and any
        # failures. Raw ufunc status probes do not emit ERFA warnings.
        return None
    ordinary = noon == 0.5
    if not np.all(ordinary | (noon == 43200.0 / 86401.0)):
        return None
    return np.where(ordinary, 86400.0, 86401.0)


def _input_parts(fmt, value):
    current = _Datetime64.set_jds
    if (
        not _enabled()
        or type(fmt) not in (_NativeDatetime64, _Datetime64)
        or (current is not _ORIGINAL_INPUT and current is not _ACTIVE_INPUT.get())
        or _Time.FORMATS.get("datetime64") is not _Datetime64
        or type(value) is not np.ndarray
        or value.dtype.kind != "M"
        or value.size < 256
        or not value.dtype.isnative
        or value.dtype.metadata is not None
        or not value.flags.aligned
        or not value.flags.c_contiguous
        or fmt.in_subfmt != "*"
        or _astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or _erfa.__version__ != "2.0.1.5"
        or np.geterr() != dict(divide="warn", over="warn", under="ignore", invalid="warn")
        or getattr(_native, "datetime64_parts", None) is not _PARTS
        or _Datetime64.subfmts is not _EXPECTED_TEMPLATES[_Datetime64]
        or any(
            a is not b
            for a, b in zip(
                _PARSER_METHODS,
                (
                    _String.set_jds,
                    _String.get_jds_python,
                    _Datetime64.parse_string,
                    _scales._format_split(),
                    _erfa.dtf2d,
                    _erfa.ufunc.dtf2d,
                    _erfa.ufunc.jd2cal,
                ),
                strict=True,
            )
        )
    ):
        return None
    unit, step = np.datetime_data(value.dtype)
    per_day = _DAY_TICKS.get(unit)
    if per_day is None or step != 1:
        return None
    ticks = value.view(np.int64).reshape(-1)
    first = 0
    lengths = np.empty(0, dtype=np.float64)
    if fmt.scale == "utc":
        first = int(ticks.min()) // per_day
        last = int(ticks.max()) // per_day
        lengths = _utc_days(first, last)
        if lengths is None:
            return None
    result = _PARTS(ticks, per_day, first, lengths)
    if result is not None and value.ndim != 1:
        for array in result:
            # Same element count. Preserve reference ownership and avoid the
            # NumPy 2.5 deprecation warning for directly assigning .shape.
            array.resize(value.shape)
    return result


@_contextmanager
def _input_scope():
    if _threading.current_thread() is not _threading.main_thread():
        raise RuntimeError("datetime64 acceleration must be entered on the main thread")
    current = _Datetime64.set_jds
    if current is not _ORIGINAL_INPUT:
        if current is not _ACTIVE_INPUT.get():
            raise RuntimeError("TimeDatetime64.set_jds has already been replaced")
        yield
        return

    @_wraps(_ORIGINAL_INPUT)
    def scoped(self, val1, val2):
        if (
            _ACTIVE_INPUT.get() is scoped
            and _Datetime64.set_jds is scoped
            and _threading.current_thread() is _threading.main_thread()
            and type(self) is _Datetime64
            and val2 is None
        ):
            parts = _input_parts(self, val1)
            if parts is not None:
                self.jd1, self.jd2 = parts
                _record("time.datetime64_input", "rust", "two-part Julian dates")
                return
        return _ORIGINAL_INPUT(self, val1, val2)

    token = _ACTIVE_INPUT.set(scoped)
    try:
        _Datetime64.set_jds = scoped
        yield
    finally:
        if _Datetime64.set_jds is scoped:
            _Datetime64.set_jds = _ORIGINAL_INPUT
        _ACTIVE_INPUT.reset(token)


@_contextmanager
def _output_scope():
    current = _String.value
    if current is not _ORIGINAL_VALUE:
        if current is not _ACTIVE_VALUE.get():
            raise RuntimeError("TimeString.value has already been replaced")
        yield
        return

    @_wraps(_ORIGINAL_VALUE.fget)
    def get_value(self):
        if (
            _ACTIVE_VALUE.get() is prop
            and _String.value is prop
            and _threading.current_thread() is _threading.main_thread()
            and type(self) in _STRING_FORMATS
            and _Time.FORMATS.get(self.name) is type(self)
        ):
            value = _assemble(self, _STRING_FORMATS[type(self)])
            if value is not None:
                return value
        return _ORIGINAL_VALUE.fget(self)

    prop = _ORIGINAL_VALUE.getter(get_value)
    token = _ACTIVE_VALUE.set(prop)
    try:
        _String.value = prop
        yield
    finally:
        if _String.value is prop:
            _String.value = _ORIGINAL_VALUE
        _ACTIVE_VALUE.reset(token)


@_contextmanager
def _accelerate_datetime64(format_strings):
    with _input_scope():
        if format_strings:
            with _output_scope():
                yield
        else:
            yield


class _StringAssembly:
    def get_jds_python(self, val1, val2):
        result = _text.utc_rows(self, val1, val2)
        if result is not None:
            return result
        return super().get_jds_python(val1, val2)

    @property
    def value(self):
        value = _assemble(self, _NATIVE_CLASSES.get(type(self)))
        if value is None:
            return super().value
        return value


def _assemble(self, descriptor):
    if (
        not _enabled()
        or descriptor is None
        or self.jd1.size < 256
        or type(self.jd1) is not np.ndarray
        or type(self.jd2) is not np.ndarray
        or not np.isfinite(self.jd1).all()
        or not np.isfinite(self.jd2).all()
        or getattr(self.str_kwargs, "__func__", None) is not _ORIGINAL_STR_KWARGS
        or getattr(self.format_string, "__func__", None) is not _ORIGINAL_FORMAT_STRING
    ):
        _record("time.format", "astropy", "outside native string domain")
        return None
    name, _, template = self._select_subfmts(self.out_subfmt)[0]
    original, kind, datetime64 = descriptor
    expected = {entry[0]: entry[2] for entry in _EXPECTED_TEMPLATES[original]}
    if name not in {"date_hms", "date_hm", "date"} or template != expected.get(name):
        _record("time.format", "astropy", "custom output template")
        return None
    # Reference datetime64 temporarily forces precision=9 before ERFA and
    # restores it before casting strings. Keep its failure-state behavior.
    original_precision = self.precision
    if datetime64:
        self.precision = 9
    (year, month, day, clock), inverse = _text.calendar(
        self.scale.upper().encode("ascii"),
        self.precision,
        self.jd1,
        self.jd2,
        compress=not datetime64 and kind != 2 and _text._ready(),
    )
    if kind == 2:
        invalid = (year < 1) | (year > 9999)
        if invalid.any():
            index = np.flatnonzero(invalid.reshape(-1))[0]
            # Match the original generator's datetime exception after its
            # one ERFA call, without repeating ERFA warning side effects.
            _datetime(
                int(year.reshape(-1)[index]),
                int(month.reshape(-1)[index]),
                int(day.reshape(-1)[index]),
            )
    fields = (year, month, day, clock["h"], clock["m"], clock["s"], clock["f"])
    arrays = [
        np.require(value.reshape(-1), dtype=np.int32, requirements=["C", "A"]) for value in fields
    ]
    part = {"date_hms": 0, "date_hm": 1, "date": 2}[name]
    if datetime64:
        counts = _native.datetime64_calendar(*arrays, part)
        if counts is not None:
            self.precision = original_precision
            unit = ("ns", "m", "D")[part]
            result = (
                counts.view(np.dtype(f"datetime64[{unit}]")).reshape(self.jd1.shape).copy(order="C")
            )
            _record("time.format", "rust", "ERFA calendar fields; native datetime64 counts")
            return result
    packed = _native.format_calendar(*arrays, self.precision, kind, part)
    width = packed.shape[1]
    result = packed.view(np.dtype(f"U{width}")).reshape(-1)
    if datetime64:
        self.precision = original_precision
        result = result.reshape(self.jd1.shape).astype("datetime64")
    else:
        # np.array(list_of_strings).reshape(...) exposes a one-dimensional
        # owning Unicode base, including when the output is one-dimensional.
        result = (result.copy() if inverse is None else result[inverse]).reshape(self.jd1.shape)
    _record("time.format", "rust", "ERFA calendar fields; native Unicode assembly")
    return result


# Inheriting name, rather than defining it, avoids TimeFormat's global registry
# registration. Existing parser/subformat preprocessing is inherited unchanged.
class _NativeISO(_StringAssembly, _ISO):
    # TimeString.set_jds looks in the immediate class dictionary. Merely
    # inheriting the ufunc would silently force Python parsing and can
    # change both low JD bits and errors in forced fast-parser mode.
    _fast_parser = _ISO._fast_parser


class _NativeISOT(_StringAssembly, _ISOT):
    _fast_parser = _ISOT._fast_parser


class _NativeYDAY(_StringAssembly, _YDAY):
    _fast_parser = _YDAY._fast_parser


class _NativeDatetime64(_StringAssembly, _Datetime64):
    def set_jds(self, val1, val2):
        parts = _input_parts(self, val1)
        if parts is None:
            _record("time.datetime64_input", "astropy", "reference datetime64 parsing")
            return super().set_jds(val1, val2)
        self.jd1, self.jd2 = parts
        _record("time.datetime64_input", "rust", "two-part Julian dates")


_NATIVE_CLASSES = {
    _NativeISO: (_ISO, 0, False),
    _NativeISOT: (_ISOT, 1, False),
    _NativeYDAY: (_YDAY, 2, False),
    _NativeDatetime64: (_Datetime64, 1, True),
}
_STRING_FORMATS = {v[0]: v for v in _NATIVE_CLASSES.values() if not v[2]}
_EXPECTED_TEMPLATES = {cls: cls.subfmts for cls, _, _ in _NATIVE_CLASSES.values()}
_OVERRIDES = {cls.name: (cls, native) for native, (cls, _, _) in _NATIVE_CLASSES.items()}
_OVERRIDES["datetime"] = (_formats.TimeDatetime, _objects.LocalDatetime)


class _Formats(_MutableMapping):
    """Live registry view: custom format registration/replacement stays visible."""

    def __getitem__(self, key):
        original = _Time.FORMATS[key]
        override = _OVERRIDES.get(key)
        if override is None or original is not override[0]:
            return original
        native = override[1]
        if vars(original).get("_fast_parser") is not vars(native).get("_fast_parser"):
            return original
        return native

    def __setitem__(self, key, value):
        # A saved local entry must not register a Rastropy subclass globally
        # when a caller clears the registry and restores its snapshot.
        pair = _OVERRIDES.get(key)
        if pair is not None and value is pair[1]:
            value = pair[0]
        _Time.FORMATS[key] = value

    def __delitem__(self, key):
        del _Time.FORMATS[key]

    def __iter__(self):
        return iter(_Time.FORMATS)

    def __len__(self):
        return len(_Time.FORMATS)

    def copy(self):
        return dict(self.items())

    def __copy__(self):
        return self.copy()

    def __deepcopy__(self, memo):
        # Deep-copying a stateless live view would return another live view.
        # Astropy's time tests themselves save and restore this mapping.
        snapshot = {}
        memo[id(self)] = snapshot
        for key, value in self.items():
            snapshot[_copy.deepcopy(key, memo)] = _copy.deepcopy(value, memo)
        return snapshot


class _CompatibleTimeInfo(_TimeInfo):
    def _represent_as_dict(self, attrs=None):
        result = super()._represent_as_dict(attrs=attrs)
        if type(self._parent) is Time:
            result["__class__"] = "astropy.time.core.Time"
        return result


class Time(_Time):
    """Reference Time state with native datetime64 input and calendar formatting."""

    FORMATS = _Formats()
    info = _CompatibleTimeInfo()

    @classmethod
    @_wraps(_Time.strptime.__func__)
    def strptime(cls, time_string, format_string, **kwargs):
        if cls is Time:
            result = _text.parse(cls, time_string, format_string, kwargs)
            if result is not None:
                return result
        return super().strptime(time_string, format_string, **kwargs)

    @_wraps(_Time.strftime)
    def strftime(self, format_spec):
        if type(self) is Time:
            result = _text.render(self, format_spec)
            if result is not None:
                return result
        return super().strftime(format_spec)

    @_wraps(_Time.argsort)
    def argsort(self, axis=-1, kind="stable"):
        if type(self) is Time:
            result = _order.permutation(self, axis)
            if result is not None:
                return result
        return super().argsort(axis, kind)

    def __add__(self, other):
        if type(self) is Time:
            result = _scales.offset(self, other, False)
            if result is not None:
                return result
        return super().__add__(other)

    def __sub__(self, other):
        if type(self) is Time:
            result = _scales.offset(self, other, True)
            if result is not None:
                return result
        return super().__sub__(other)

    def _set_scale(self, scale):
        if type(self) is Time and _scales.convert(self, scale):
            return
        return super()._set_scale(scale)

    @_wraps(_Time._call_erfa)
    def _call_erfa(self, function, scales):
        if type(self) is Time and _Time._call_erfa is _scales._CALL_ERFA:
            return _scales.call_erfa(self, function, scales)
        return super()._call_erfa(function, scales)

    @_wraps(_Time.light_travel_time)
    def light_travel_time(self, skycoord, kind="barycentric", location=None, ephemeris=None):
        if type(self) is Time and _Time.light_travel_time is _scales._LIGHT:
            return _scales.light_travel(self, skycoord, kind, location, ephemeris)
        return super().light_travel_time(
            skycoord, kind=kind, location=location, ephemeris=ephemeris
        )

    @_wraps(_Time.to_value)
    def to_value(self, format, subfmt="*"):
        if type(self) is Time and type(format) is str and format in ("mjd", "jd"):
            result = _scales.julian_output(self, format, subfmt)
            if result is not None:
                return result
        return super().to_value(format, subfmt)

    def _get_time_fmt(self, *args, **kwargs):
        if type(self) is Time and not kwargs and len(args) == 8:
            result = _scales.julian_input(*args)
            if result is not None:
                return result
        result = super()._get_time_fmt(*args, **kwargs)
        override = _OVERRIDES.get(result.name)
        ordinary = {"_scale", "_precision", "_in_subfmt", "_out_subfmt", "_jd1", "_jd2"}
        if (
            override is not None
            and type(result) is override[0]
            and _Time.FORMATS.get(result.name) is override[0]
            and set(result.__dict__) <= ordinary
        ):
            result = override[1](
                result.jd1,
                result.jd2,
                result.scale,
                result.precision,
                result.in_subfmt,
                result.out_subfmt,
                from_jd=True,
            )
        return result


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))


# Add only the local class to YAML's representer table. Canonical reference
# tags retain interoperability with installations that do not import rastropy.
from astropy.io.misc.yaml import AstropyDumper as _Dumper  # noqa: E402


def _represent_time(dumper, obj):
    fields = obj.info._represent_as_dict()
    fields.pop("__class__", None)
    return dumper.represent_mapping("!astropy.time.Time", fields)


_Dumper.add_representer(Time, _represent_time)

# Bind the canonical source route after the local class is fully initialized.
_bind_exports(__name__, "core", ("Time",))
