"""Guard combined ICRS text, preserving Astropy's frame and angle machinery."""

import functools
import threading
import types
from collections import deque
from itertools import repeat, starmap

import numpy as np
from astropy import units as u
from astropy.coordinates import ICRS, Angle, SkyCoord, frame_transform_graph
from astropy.coordinates import sky_coordinate as sky
from astropy.coordinates import sky_coordinate_parsers as parsers
from astropy.coordinates.representation import SphericalRepresentation

from . import _native
from ._config import record_dispatch

_INIT = SkyCoord.__init__
# Both the text and numeric scopes load this module before they can
# replace a constructor. A first import inside either scope must never
# preserve the temporary wrapper as the reference constructor.
_ANGLE_DESCRIPTOR = vars(Angle)["__new__"]
_NATIVE = getattr(_native, "skycoord_sexagesimal_components", None)
_DECIMAL = getattr(_native, "skycoord_decimal_degrees", None)
_SEQUENCE = getattr(_native, "skycoord_text_rows", None)
_PARSE = parsers._parse_one_coord_str
_PATTERN = parsers.J_PREFIXED_RA_DEC_RE
_SPLIT = parsers.PLUS_MINUS_RE
_COMPONENTS = tuple(SphericalRepresentation.attr_classes.items())
_BINDINGS = (
    (sky, "_get_frame_without_data"),
    (sky, "_parse_coordinate_data"),
    (parsers, "_parse_coordinate_arg"),
    (parsers, "_parse_one_coord_str"),
    (parsers, "_get_representation_component_units"),
    (parsers, "_get_frame_class"),
)
_FUNCTIONS = tuple(
    (module, name, getattr(module, name), getattr(module, name).__code__)
    for module, name in _BINDINGS
)
_OPERATION = "coordinates.SkyCoord.__init__"


def _units(unit):
    if type(unit) is str:
        parts = [part.strip() for part in unit.split(",")]
        unit = parts[0] if len(parts) == 1 else parts
    if type(unit) in (list, tuple):
        if len(unit) != 2:
            return None
        lon, lat = unit
    else:
        lon = lat = unit
    if type(lon) is str or type(lat) is str:
        registry = u.get_current_unit_registry().registry
        names = {"hourangle": u.hourangle, "deg": u.deg}

        def resolve(name):
            if type(name) is not str:
                return name
            value = names.get(name)
            return value if registry.get(name) is value else None

        lon, lat = resolve(lon), resolve(lat)
    return lon if lat is u.deg and (lon is u.hourangle or lon is u.deg) else None


def _words(data):
    if (
        type(data) is not np.ndarray
        or data.ndim != 1
        or data.dtype.kind != "U"
        or not 4 <= data.dtype.itemsize <= 128
        or data.dtype.metadata is not None
        or not data.dtype.isnative
        or not data.flags.aligned
        or not data.flags.c_contiguous
    ):
        return None
    return data.view(np.uint32).reshape(len(data), -1)


def _values(parts):
    negative, major, minute, numerator, scale = parts
    absolute = major.astype(np.float64) + minute / 60.0
    absolute += (numerator.astype(np.float64) / scale) / 3600.0
    return np.copysign(absolute, 1 - 2 * negative.astype(np.float64))


def prepare(data, kw, scope=None):
    """Return two numeric columns only after complete integer validation."""
    if (
        type(data) not in (tuple, list, np.ndarray)
        or (type(data) is np.ndarray and (data.ndim != 1 or data.dtype.kind != "U"))
        or not 256 <= len(data) <= 1_000_000
        or "unit" not in kw
        or not kw.keys() <= {"unit", "frame"}
        or threading.current_thread() is not threading.main_thread()
    ):
        return None
    from . import _angle_scope as angle

    if scope is None:
        scope = angle._ACTIVE
    if scope is not None and (
        angle._ACTIVE is not scope
        or not scope.installed
        or not scope.active
        or angle._CONTEXT.get() is not scope
    ):
        return None
    if (
        angle._ACTIVE is not scope
        or angle._EPV_DISABLED()
        or SkyCoord.__init__ is not (_INIT if scope is None else scope.sky_init)
        or type(_NATIVE) is not types.BuiltinFunctionType
        or _NATIVE.__self__ is not _native
        or _NATIVE.__name__ != "skycoord_sexagesimal_components"
        or getattr(_INIT, "__module__", None) != "astropy.coordinates.sky_coordinate"
        or getattr(_INIT, "__qualname__", None) != "SkyCoord.__init__"
        or getattr(_native, "skycoord_sexagesimal_components", None) is not _NATIVE
        or parsers.J_PREFIXED_RA_DEC_RE is not _PATTERN
        or parsers.PLUS_MINUS_RE is not _SPLIT
        or any(
            vars(m).get(k) is not f
            or type(f) is not types.FunctionType
            or f.__code__ is not code
            or f.__module__ != parsers.__name__
            or code.co_name != k
            or code.co_filename != parsers.__file__
            for m, k, f, code in _FUNCTIONS
        )
        or tuple(SphericalRepresentation.attr_classes.items()) != _COMPONENTS
        or vars(ICRS).get("_default_representation") is not SphericalRepresentation
        or not angle._guards(scope, entering=scope is None)
    ):
        return None
    frame = kw.get("frame", ICRS)
    if frame is not ICRS and not (
        type(frame) is str and frame == "icrs" and frame_transform_graph.lookup_name(frame) is ICRS
    ):
        return None
    lon_unit = _units(kw["unit"])
    if lon_unit is None:
        return None
    n = len(data)
    # A decimal longitude starts with up to three digits and an optional
    # plus sign. Only dispatch on this hint. Rust checks both complete fields
    # in every row, including padding, before returning either column.
    sequence = type(data) in (list, tuple)
    if sequence:
        if (
            type(data[0]) is not str
            or type(_SEQUENCE) is not types.BuiltinFunctionType
            or _SEQUENCE.__self__ is not _native
            or _SEQUENCE.__name__ != "skycoord_text_rows"
            or getattr(_native, "skycoord_text_rows", None) is not _SEQUENCE
        ):
            return None
        decimal = lon_unit is u.deg and "." in data[0][:5]
    else:
        words = _words(data)
        if words is None:
            return None
        decimal = lon_unit is u.deg and 46 in words[0, :5]
    if decimal:
        if (
            type(_DECIMAL) is not types.BuiltinFunctionType
            or _DECIMAL.__self__ is not _native
            or _DECIMAL.__name__ != "skycoord_decimal_degrees"
            or getattr(_native, "skycoord_decimal_degrees", None) is not _DECIMAL
        ):
            return None
        values = _SEQUENCE(data, True, False) if sequence else _DECIMAL(words)
        if values is None:
            return None
        reason = "ICRS decimal degrees"
    else:
        hour = lon_unit is u.hourangle
        packed = _SEQUENCE(data, False, hour) if sequence else _NATIVE(words, hour)
        if packed is None or not all(angle._components(v, n) for v in packed):
            return None
        values = tuple(_values(p) for p in packed)
        reason = "ICRS sexagesimal pairs"
    first, last = _PARSE(data[0]), _PARSE(data[-1])
    for j, unit in enumerate((lon_unit, u.deg)):
        # Exercise the real lexer and leave its final input intact. The
        # reference text path performs 3*N+2 more normalizations per axis
        # than the numeric constructor. Each scalar consumes two of them.
        for row in (first, last):
            angle._ORIGINAL(angle._ANGLE, row[j], unit, copy=angle._COPY_IF_NEEDED)
        # Reuse the argument tuple, keeping every genuine cache access.
        deque(starmap(angle._NORMALIZER, repeat((unit,), 3 * n - 2)), maxlen=0)
    if scope is not None:
        scope.counts["coordinate_batches"] += 1
        scope.counts["coordinate_rows"] += n
    record_dispatch(_OPERATION, "rust", reason)
    return values


def scoped_init(scope):
    """Wrap an unmodified original constructor for existing Astropy imports."""
    if (
        SkyCoord.__init__ is not _INIT
        or getattr(_INIT, "__module__", None) != "astropy.coordinates.sky_coordinate"
        or getattr(_INIT, "__qualname__", None) != "SkyCoord.__init__"
    ):
        return None

    @functools.wraps(_INIT)
    def initialize(self, *args, copy=True, **kwargs):
        if type(self) is SkyCoord and copy is True and len(args) == 1:
            columns = prepare(args[0], kwargs, scope)
            if columns is not None:
                args = columns
        return _INIT(self, *args, copy=copy, **kwargs)

    return initialize
