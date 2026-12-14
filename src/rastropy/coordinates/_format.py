"""Guarded batch formatting for the original SkyCoord and Angle interfaces."""

import sys
import threading
import warnings
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy import units as u
from astropy.coordinates import (
    FK4,
    FK5,
    ICRS,
    Angle,
    Galactic,
    Latitude,
    Longitude,
    SkyCoord,
    SphericalRepresentation,
    UnitSphericalRepresentation,
)
from astropy.coordinates.angles import formats

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_ANGLE = Angle.to_string
_SKY = SkyCoord.to_string
_RENDER = getattr(_native, "render_angles", None)
_ACTIVE = ContextVar("rastropy_coordinate_formatting", default=None)
_MIN_ROWS = 128
_MAX_ROWS = 4_194_304
_ALLOWED = (u.deg, u.hourangle, u.rad, u.arcmin, u.arcsec, u.mas)
_ANGLE_NAMES = ("unit", "decimal", "sep", "precision", "alwayssign", "pad", "fields", "format")
_BASE = (
    (Angle, "to_value"),
    (Angle, "_convert_unit_to_angle_unit"),
    (u.UnitBase, "_to"),
    (formats, "_decimal_to_sexagesimal"),
    (formats, "_decimal_to_sexagesimal_string"),
)
_ORIGINALS = tuple(getattr(obj, key) for obj, key in _BASE)
_FRAMES = (ICRS, Galactic, FK5, FK4)
_REPRESENT = {cls: cls.represent_as for cls in _FRAMES}
_UNIT_NAMES = {
    "hour": u.hourangle,
    "hourangle": u.hourangle,
    "deg": u.deg,
    "degree": u.deg,
    "rad": u.rad,
    "arcmin": u.arcmin,
    "arcsec": u.arcsec,
    "mas": u.mas,
}
_SEPARATORS = {
    None: ("dms", "hms"),
    "generic": ("dms", "hms"),
    "unicode": ("°′″", "ʰᵐˢ"),
    "latex": (
        (r"^\circ", r"{}^\prime", r"{}^{\prime\prime}"),
        (r"^{\mathrm{h}}", r"^{\mathrm{m}}", r"^{\mathrm{s}}"),
    ),
}


def _policy():
    if (
        not acceleration_enabled()
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or _RENDER is None
        or getattr(_native, "render_angles", None) is not _RENDER
        or sys.byteorder != "little"
        or not _native.ephemeris_rounding_nearest()
        or any(
            getattr(obj, name) is not before
            for (obj, name), before in zip(_BASE, _ORIGINALS, strict=True)
        )
    ):
        return None
    mode = np.geterr()["invalid"]
    if mode == "ignore":
        return mode
    # np.vectorize can expose the floating status of decimal formatting on
    # this platform. Repeated warning actions, exception and callback modes
    # must keep the original per-scalar loop and its exact event sequence.
    if mode != "warn" or warnings.defaultaction != "default":
        return None
    for action, _, category, _, _ in warnings.filters:
        if action not in ("default", "ignore") and issubclass(RuntimeWarning, category):
            return None
    return mode


def _ordinary(a):
    return (
        type(a) in (Angle, Latitude, Longitude)
        and a.dtype.kind == "f"
        and a.itemsize in (4, 8)
        and a.dtype.metadata is None
        and _MIN_ROWS <= a.size <= _MAX_ROWS
        and any(a.unit is item for item in _ALLOWED)
        and type(a).to_string is Angle.to_string
        and type(a).to_value is _ORIGINALS[0]
        and not {"to_value", "to_string", "ravel"}.intersection(vars(a))
    )


def _settings(a, options):
    if any(type(k) is not str or k not in _ANGLE_NAMES for k in options):
        return None
    precision = options.get("precision")
    decimal = options.get("decimal", False)
    fields = options.get("fields", 3)
    pad = options.get("pad", False)
    sign = options.get("alwayssign", False)
    fmt = options.get("format")
    sep = options.get("sep", "fromunit")
    if (
        (precision is not None and (type(precision) is not int or not 0 <= precision <= 12))
        or type(fields) is not int
        or not 1 <= fields <= 3
        or any(type(v) is not bool for v in (decimal, pad, sign))
        or (fmt is not None and type(fmt) is not str)
        or type(sep) not in (str, tuple)
        or (type(sep) is tuple and any(type(s) is not str for s in sep))
        or (decimal and sep != "fromunit")
    ):
        return None
    if fmt == "latex_inline":
        fmt = "latex"
    if fmt not in _SEPARATORS:
        return None
    unit = options.get("unit")
    if unit is None:
        unit = {"dms": u.deg, "hms": u.hourangle}.get(sep, a.unit)
    elif type(unit) is str:
        if unit not in _UNIT_NAMES:
            return None
        unit = a._convert_unit_to_angle_unit(unit)
    elif unit is u.hour:
        unit = u.hourangle
    if not any(unit is item for item in _ALLOWED):
        return None
    if not decimal and (unit is u.deg or unit is u.hourangle):
        if sep == "fromunit":
            sep = _SEPARATORS[fmt][unit is u.hourangle]
        if len(sep) > 3:
            return None
        pieces = tuple(sep)
        if len(pieces) == 1:
            pieces = pieces * (fields - 1)
        pieces += ("",) * (3 - len(pieces))
    elif decimal and fmt is None:
        pieces = ("", "", "")
    else:
        decimal = True
        label = unit.to_string(format=fmt)
        if fmt == "latex":
            label = ("" if "^" in label else r"\;") + label[1:-1]
        elif len(label) > 1:
            label = " " + label
        pieces = (label, "", "")
    try:
        if sum(len(s.encode()) for s in pieces) > 64 or any("\0" in s for s in pieces):
            return None
    except UnicodeEncodeError:
        return None
    return unit, (
        decimal,
        -1 if precision is None else precision,
        fields,
        sign,
        pad,
        pieces,
        fmt == "latex",
    )


def _values(a, unit):
    # Preclude warnings during a tentative conversion. The supported unit
    # ratios are small enough to retain normal values inside this envelope.
    x = np.asarray(a)
    bits = x.astype(x.dtype.newbyteorder("="), copy=False).view("u" + str(x.itemsize))
    if x.itemsize == 4:
        magnitude = bits & np.uint32(0x7FFFFFFF)
        low, high = 64 << 23, 190 << 23
    else:
        magnitude = bits & np.uint64(0x7FFFFFFFFFFFFFFF)
        low, high = 512 << 52, 1500 << 52
    if np.any((magnitude != 0) & (magnitude < low)) or magnitude.max() >= high:
        return None
    return np.require(a.to_value(unit).ravel(), dtype=np.float64, requirements=["A", "C"])


def _one(a, options):
    if not _ordinary(a) or not a.flags.c_contiguous:
        return None
    mode = _policy()
    if mode is None:
        return None
    spec = _settings(a, options)
    if spec is None:
        return None
    values = _values(a, spec[0])
    if values is None:
        return None
    out = _RENDER(values, np.empty(0), spec[1], spec[1])
    if out is None:
        return None
    if mode == "warn":
        # With contiguous input np.vectorize reports the status left by
        # its last callback. Use the real callback and warning location.
        _ANGLE(a.ravel()[-1], **options)
    result = np.array(out)
    if a.ndim > 1:
        result.resize(a.shape)
    record_dispatch("coordinates.Angle.to_string", "rust", "batch")
    return result


def _pair(c, style, options):
    if (
        type(style) is not str
        or style not in ("decimal", "dms", "hmsdms")
        or type(c.frame) not in _FRAMES
    ):
        return None
    frame = c.frame
    if (
        type(frame).represent_as is not _REPRESENT[type(frame)]
        or "represent_as" in vars(frame)
        or not frame.has_data
        or type(frame.data) not in (UnitSphericalRepresentation, SphericalRepresentation)
        or frame.data.differentials
        or type(frame.data.lon) is not Longitude
        or type(frame.data.lat) is not Latitude
        or not _MIN_ROWS <= frame.size <= _MAX_ROWS
    ):
        return None
    mode = _policy()
    if mode is None:
        return None
    if style == "hmsdms":
        left = dict(unit=u.hour, pad=True)
        right = dict(unit=u.deg, pad=True, alwayssign=True)
    elif style == "dms":
        left, right = dict(unit=u.deg), dict(unit=u.deg)
    else:
        left, right = dict(unit=u.deg, decimal=True), dict(unit=u.deg, decimal=True)
    left.update(options)
    right.update(options)
    # Populate precisely the same frame cache entry as the original method.
    sph = frame.represent_as(SphericalRepresentation)
    a, b = sph.lon, sph.lat
    if (
        type(a) is not Longitude
        or type(b) is not Latitude
        or not _ordinary(a)
        or not _ordinary(b)
        or a.shape != b.shape
    ):
        return None
    lspec, rspec = _settings(a, left), _settings(b, right)
    if lspec is None or rspec is None:
        return None
    lon, lat = _values(a, lspec[0]), _values(b, rspec[0])
    if lon is None or lat is None:
        return None
    out = _RENDER(lon, lat, lspec[1], rspec[1])
    if out is None:
        return None
    if mode == "warn":
        # Astropy formats a new scalar for each element. In the stock
        # default/ignore filters identical messages at one NumPy source
        # line collapse to one. The largest magnitude exercises a nonzero
        # leading field whenever any row has one, including carry.
        for col, values, kw in ((a, lon, left), (b, lat, right)):
            _ANGLE(col.ravel()[np.argmax(np.abs(values))], **kw)
    record_dispatch("coordinates.SkyCoord.to_string", "rust", style)
    return np.array(out).reshape(sph.shape) if len(sph.shape) > 1 else out


def sky_string(c, style, options):
    owner = _ACTIVE.get()
    if (Angle.to_string is _ANGLE and SkyCoord.to_string is _SKY) or (
        owner is not None
        and owner[0] is SkyCoord.to_string
        and owner[1] is Angle.to_string
        and threading.current_thread() is threading.main_thread()
    ):
        result = _pair(c, style, options)
        if result is not None:
            return result
    return _SKY(c, style, **options)


@contextmanager
def scope():
    """Temporarily accelerate original coordinate and angle formatting."""
    if (
        _ACTIVE.get() is not None
        or threading.current_thread() is not threading.main_thread()
        or SkyCoord.to_string is not _SKY
        or Angle.to_string is not _ANGLE
        or not acceleration_enabled()
    ):
        yield
        return

    @wraps(_SKY)
    def sky(self, style="decimal", **kwargs):
        if (
            type(self) is SkyCoord
            and _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
        ):
            return sky_string(self, style, kwargs)
        return _SKY(self, style, **kwargs)

    @wraps(_ANGLE)
    def angle(*args, **kwargs):
        if (
            args
            and type(args[0]) in (Angle, Longitude, Latitude)
            and args[0].size >= _MIN_ROWS
            and _ACTIVE.get() is owner
            and threading.current_thread() is threading.main_thread()
            and Angle.to_string is angle
            and SkyCoord.to_string is sky
            and len(args) <= len(_ANGLE_NAMES) + 1
        ):
            options = dict(zip(_ANGLE_NAMES, args[1:], strict=False))
            if not options.keys() & kwargs.keys():
                options.update(kwargs)
                result = _one(args[0], options)
                if result is not None:
                    return result
        return _ANGLE(*args, **kwargs)

    owner = sky, angle
    token = _ACTIVE.set(owner)
    try:
        SkyCoord.to_string = sky
        Angle.to_string = angle
        yield
    finally:
        _ACTIVE.reset(token)
        if Angle.to_string is angle:
            Angle.to_string = _ANGLE
        if SkyCoord.to_string is sky:
            SkyCoord.to_string = _SKY
