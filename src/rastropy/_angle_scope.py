# ruff: noqa: E402
"""Explicit original-class parsing of a bounded canonical sexagesimal subset.

The native helper extracts integer components only. Genuine scalar parses retain
selected PLY final state; genuine cached normalizer calls replay the measured
unit-cache transition. Full parser references, GC/allocator/trap/FENV state and
reflection transparency remain unproved. Unsupported calls use original code.
"""

if "_ANGLE_SCOPE_INITIALIZED" in globals():
    raise RuntimeError("angle parsing ownership module cannot be reloaded")
_ANGLE_SCOPE_INITIALIZED = True

import builtins
import functools
import hashlib
import itertools
import re
import struct
import sys
import threading
import types
from collections import Counter, deque
from contextvars import ContextVar
from pathlib import Path

import astropy.coordinates as _coordinates
import numpy as np
from astropy import units as _units
from astropy.coordinates.angles import core as _core
from astropy.coordinates.angles import formats as _formats
from astropy.extern.ply import lex as _ply_lex
from astropy.extern.ply import yacc as _ply_yacc
from astropy.table import Column as _Column
from astropy.table import column as _column
from astropy.utils import parsing as _parsing
from astropy.utils.compat import COPY_IF_NEEDED as _COPY_IF_NEEDED

from . import _ephemeris as _epv
from ._coordinate_text import _ANGLE_DESCRIPTOR

_MODULE = sys.modules[__name__]
_NATIVE = _epv.native
_PARSE = vars(_NATIVE).get("angle_sexagesimal_components")
_PARSE_OK = (
    type(_PARSE) is types.BuiltinFunctionType
    and _PARSE.__self__ is _NATIVE
    and _PARSE.__module__ == "rastropy._native"
    and _PARSE.__name__ == "angle_sexagesimal_components"
)
_NUMERIC_HELPERS = tuple(
    (name, vars(_NATIVE).get(name))
    for name in ("_pnm_state_supported", "_pnm_capture_state", "_pnm_state_key")
)
_EXPECTED_NUMERIC_HELPERS = _NUMERIC_HELPERS
_NUMERIC_HELPERS_OK = all(
    type(function) is types.BuiltinFunctionType
    and function.__self__ is _NATIVE
    and function.__module__ == "rastropy._native"
    and function.__name__ == name
    and function.__qualname__ == name
    for name, function in _NUMERIC_HELPERS
)
_ANGLE, _LONGITUDE, _LATITUDE = _core.Angle, _core.Longitude, _core.Latitude
_NEW_DESCRIPTOR = _ANGLE_DESCRIPTOR
_ORIGINAL = _NEW_DESCRIPTOR.__func__
_ORIGINAL_CODE = _ORIGINAL.__code__
_ORIGINAL_DEFAULTS = _ORIGINAL.__defaults__
_SET_UNIT = _ANGLE._set_unit
_NORMALIZER_DESCRIPTOR = vars(_ANGLE)["_convert_unit_to_angle_unit"]
_NORMALIZER = _NORMALIZER_DESCRIPTOR.__func__
_NORMALIZER_FUNCTION = _NORMALIZER.__wrapped__
_PARSER = _formats._AngleParser
_THREAD_LOCAL = _PARSER._thread_local
_THREAD_SAFE_PARSER = _parsing.ThreadSafeParser
_LR_PARSER, _LEXER = _ply_yacc.LRParser, _ply_lex.Lexer
_MINI_PRODUCTION, _PRODUCTION = _ply_yacc.MiniProduction, _ply_yacc.Production
_REGEX_PATTERN = re.Pattern
_LOCK_TYPE = type(_parsing._LOCK)
_LIVE_METHOD_NAMES = (
    (_THREAD_SAFE_PARSER, ("__init__", "parse")),
    (
        _LR_PARSER,
        ("__init__", "set_defaulted_states", "parse", "parsedebug", "parseopt", "parseopt_notrack"),
    ),
    (_LEXER, ("__init__", "token", "input", "begin")),
)
_LIVE_LAYOUT = tuple(
    (cls, vars(cls).get("__dict__"))
    for cls in (_THREAD_SAFE_PARSER, _LR_PARSER, _LEXER, _MINI_PRODUCTION, _PRODUCTION)
)
_RULE_CODES = {
    code.co_name: code
    for code in _PARSER._make_parser.__func__.__code__.co_consts
    if type(code) is types.CodeType and code.co_name.startswith(("t_", "p_"))
}
_COLUMN_GETITEM = _Column.__getitem__
_COLUMN_SHIM = _column._ColumnGetitemShim
_COLUMN_MIXINS = sys.modules["astropy.table._column_mixins"]
_COLUMN_BASES = _Column.__bases__
_DEG, _HOURANGLE, _HOUR = _units.deg, _units.hourangle, _units.hour
_DEFAULT_WRAP = _LONGITUDE._default_wrap_angle
_WRAP_BITS = struct.pack("=d", 360.0)
_ARRAY = np.ndarray
_F64, _U8, _U16, _U32 = map(np.dtype, ("float64", "uint8", "uint16", "uint32"))
_INEXACT, _FLOAT64 = np.inexact, np.float64
_ASARRAY, _ABS, _COPYSIGN, _ANY = np.asarray, np.abs, np.copysign, np.any
_VIEW, _RESHAPE, _ASTYPE, _TOBYTES = (
    np.ndarray.view,
    np.ndarray.reshape,
    np.ndarray.astype,
    np.ndarray.tobytes,
)
_DEQUE, _MAP, _REPEAT = deque, builtins.map, itertools.repeat
_EPV_GUARDS, _EPV_RUNTIME, _EPV_DISABLED = _epv._guards, _epv._runtime_supported, _epv._disabled
_EPV_CODE = _epv._code
_GETLOCAL = _epv._MONITOR_GETLOCAL
_CONTEXT = ContextVar("rastropy_angle_parsing_owner", default=None)
_INSTALL = threading.Lock()
_ACTIVE = None


class ScopeError(RuntimeError):
    pass


_SOURCE_DIGESTS = {
    _parsing: "a6184c563b4dc72c1a8c46f01cc5cd9675b8887c5d4a5506dc1f6741ad74b423",
    _ply_lex: "6da6d12129c801fcc7a3b5aa2d8176a86092687d1bb4cf1ddf3b601da2b7480d",
    _ply_yacc: "105d38deb207ad72581ba8dc6f5e5323648bc1d0a834e4195c237fd4cdfe2389",
    _core: "6c94c896b4ffe43c8e591df3973241530b1ec29294d4dbcfef681fa2c90fc940",
    _formats: "3b9983ca2864e9da576b989032d85f5a7dd0e5e0f6954c594f25a17f1c9df440",
    _column: "f6a4eb48842c1373ba0254a37edd5de299b7be3325f6d6b65ba838b38702b14b",
}

# Primitive grammar literals from the pinned generated Astropy tables.
# They are independent of the mutable live parser/lexer being admitted.
_CANONICAL_LEXER_RULES = (
    (
        "(?P<t_UFLOAT>((\\d+\\.\\d*)|(\\.\\d+))([eE][+-−]?\\d+)?)|(?P<t_UINT>\\d+)|(?P<t_SIGN>[+−-])|(?P<t_EASTWEST>[EW]$)|(?P<t_NORTHSOUTH>[NS]$)|(?P<t_SIMPLE_UNIT>(?:Earcmin)|(?:Earcsec)|(?:Edeg)|(?:Erad)|(?:Garcmin)|(?:Garcsec)|(?:Gdeg)|(?:Grad)|(?:Marcmin)|(?:Marcsec)|(?:Mdeg)|(?:Mrad)|(?:Parcmin)|(?:Parcsec)|(?:Pdeg)|(?:Prad)|(?:Qarcmin)|(?:Qarcsec)|(?:Qdeg)|(?:Qrad)|(?:Rarcmin)|(?:Rarcsec)|(?:Rdeg)|(?:Rrad)|(?:Tarcmin)|(?:Tarcsec)|(?:Tdeg)|(?:Trad)|(?:Yarcmin)|(?:Yarcsec)|(?:Ydeg)|(?:Yrad)|(?:Zarcmin)|(?:Zarcsec)|(?:Zdeg)|(?:Zrad)|(?:aarcmin)|(?:aarcsec)|(?:adeg)|(?:arad)|(?:arcmin)|(?:arcminute)|(?:arcsec)|(?:arcsecond)|(?:attoarcminute)|(?:attoarcsecond)|(?:attodegree)|(?:attoradian)|(?:carcmin)|(?:carcsec)|(?:cdeg)|(?:centiarcminute)|(?:centiarcsecond)|(?:centidegree)|(?:centiradian)|(?:crad)|(?:cy)|(?:cycle)|(?:daarcmin)|(?:daarcsec)|(?:dadeg)|(?:darad)|(?:darcmin)|(?:darcsec)|(?:ddeg)|(?:decaarcminute)|(?:decaarcsecond)|(?:decadegree)|(?:decaradian)|(?:deciarcminute)|(?:deciarcsecond)|(?:decidegree)|(?:deciradian)|(?:dekaarcminute)|(?:dekaarcsecond)|(?:dekadegree)|(?:dekaradian)|(?:drad)|(?:exaarcminute)|(?:exaarcsecond)|(?:exadegree)|(?:exaradian)|(?:farcmin)|(?:farcsec)|(?:fdeg)|(?:femtoarcminute)|(?:femtoarcsecond)|(?:femtodegree)|(?:femtoradian)|(?:frad)|(?:gigaarcminute)|(?:gigaarcsecond)|(?:gigadegree)|(?:gigaradian)|(?:harcmin)|(?:harcsec)|(?:hdeg)|(?:hectoarcminute)|(?:hectoarcsecond)|(?:hectodegree)|(?:hectoradian)|(?:hrad)|(?:karcmin)|(?:karcsec)|(?:kdeg)|(?:kiloarcminute)|(?:kiloarcsecond)|(?:kilodegree)|(?:kiloradian)|(?:krad)|(?:marcmin)|(?:marcsec)|(?:mas)|(?:mdeg)|(?:megaarcminute)|(?:megaarcsecond)|(?:megadegree)|(?:megaradian)|(?:microarcminute)|(?:microarcsecond)|(?:microdegree)|(?:microradian)|(?:milliarcminute)|(?:milliarcsecond)|(?:millidegree)|(?:milliradian)|(?:mrad)|(?:nanoarcminute)|(?:nanoarcsecond)|(?:nanodegree)|(?:nanoradian)|(?:narcmin)|(?:narcsec)|(?:ndeg)|(?:nrad)|(?:parcmin)|(?:parcsec)|(?:pdeg)|(?:petaarcminute)|(?:petaarcsecond)|(?:petadegree)|(?:petaradian)|(?:picoarcminute)|(?:picoarcsecond)|(?:picodegree)|(?:picoradian)|(?:prad)|(?:qarcmin)|(?:qarcsec)|(?:qdeg)|(?:qrad)|(?:quectoarcminute)|(?:quectoarcsecond)|(?:quectodegree)|(?:quectoradian)|(?:quettaarcminute)|(?:quettaarcsecond)|(?:quettadegree)|(?:quettaradian)|(?:rad)|(?:radian)|(?:rarcmin)|(?:rarcsec)|(?:rdeg)|(?:ronnaarcminute)|(?:ronnaarcsecond)|(?:ronnadegree)|(?:ronnaradian)|(?:rontoarcminute)|(?:rontoarcsecond)|(?:rontodegree)|(?:rontoradian)|(?:rrad)|(?:teraarcminute)|(?:teraarcsecond)|(?:teradegree)|(?:teraradian)|(?:uarcmin)|(?:uarcsec)|(?:uas)|(?:udeg)|(?:urad)|(?:yarcmin)|(?:yarcsec)|(?:ydeg)|(?:yoctoarcminute)|(?:yoctoarcsecond)|(?:yoctodegree)|(?:yoctoradian)|(?:yottaarcminute)|(?:yottaarcsecond)|(?:yottadegree)|(?:yottaradian)|(?:yrad)|(?:zarcmin)|(?:zarcsec)|(?:zdeg)|(?:zeptoarcminute)|(?:zeptoarcsecond)|(?:zeptodegree)|(?:zeptoradian)|(?:zettaarcminute)|(?:zettaarcsecond)|(?:zettadegree)|(?:zettaradian)|(?:zrad))|(?P<t_MINUTE>m(in(ute(s)?)?)?|′|\\'|ᵐ)|(?P<t_SECOND>s(ec(ond(s)?)?)?|″|\\\"|ˢ)|(?P<t_DEGREE>d(eg(ree(s)?)?)?|°)|(?P<t_HOUR>hour(s)?|h(r)?|ʰ)|(?P<t_COLON>:)",
        96,
        (
            None,
            ("t_UFLOAT", "UFLOAT"),
            None,
            None,
            None,
            None,
            ("t_UINT", "UINT"),
            ("t_SIGN", "SIGN"),
            ("t_EASTWEST", "EASTWEST"),
            ("t_NORTHSOUTH", "NORTHSOUTH"),
            ("t_SIMPLE_UNIT", "SIMPLE_UNIT"),
            ("t_MINUTE", "MINUTE"),
            None,
            None,
            None,
            ("t_SECOND", "SECOND"),
            None,
            None,
            None,
            (None, "DEGREE"),
            None,
            None,
            None,
            (None, "HOUR"),
            None,
            None,
            (None, "COLON"),
        ),
    ),
)
_CANONICAL_LEXER_TOKENS = (
    "COLON",
    "DEGREE",
    "EASTWEST",
    "HOUR",
    "MINUTE",
    "NORTHSOUTH",
    "SECOND",
    "SIGN",
    "SIMPLE_UNIT",
    "UFLOAT",
    "UINT",
)
_CANONICAL_ACTION_ROWS = (
    (0, (("SIGN", 3), ("UFLOAT", -5), ("UINT", -5))),
    (1, (("$end", 0),)),
    (2, (("UFLOAT", 9), ("UINT", 7))),
    (3, (("UFLOAT", -4), ("UINT", -4))),
    (4, (("$end", -7), ("EASTWEST", 12))),
    (5, (("$end", -10), ("EASTWEST", 14), ("NORTHSOUTH", 15))),
    (6, (("$end", -10), ("EASTWEST", 14), ("NORTHSOUTH", 15))),
    (
        7,
        (
            ("$end", -12),
            ("COLON", 21),
            ("DEGREE", 20),
            ("EASTWEST", -12),
            ("HOUR", 18),
            ("MINUTE", -12),
            ("NORTHSOUTH", -12),
            ("SECOND", -12),
            ("SIMPLE_UNIT", -12),
            ("UFLOAT", 9),
            ("UINT", 17),
        ),
    ),
    (
        8,
        (
            ("$end", -13),
            ("DEGREE", -13),
            ("EASTWEST", -13),
            ("HOUR", -13),
            ("MINUTE", -13),
            ("NORTHSOUTH", -13),
            ("SECOND", -13),
            ("SIMPLE_UNIT", -13),
        ),
    ),
    (
        9,
        (
            ("$end", -11),
            ("DEGREE", -11),
            ("EASTWEST", -11),
            ("HOUR", -11),
            ("MINUTE", -11),
            ("NORTHSOUTH", -11),
            ("SECOND", -11),
            ("SIMPLE_UNIT", -11),
        ),
    ),
    (
        10,
        (
            ("$end", -32),
            ("DEGREE", 23),
            ("EASTWEST", -32),
            ("HOUR", 22),
            ("MINUTE", 24),
            ("NORTHSOUTH", -32),
            ("SECOND", 25),
            ("SIMPLE_UNIT", 26),
        ),
    ),
    (11, (("$end", -1),)),
    (12, (("$end", -6),)),
    (13, (("$end", -2),)),
    (14, (("$end", -8),)),
    (15, (("$end", -9),)),
    (16, (("$end", -3),)),
    (
        17,
        (
            ("$end", -12),
            ("DEGREE", -12),
            ("EASTWEST", -12),
            ("HOUR", -12),
            ("MINUTE", -12),
            ("NORTHSOUTH", -12),
            ("SECOND", -12),
            ("SIMPLE_UNIT", -12),
            ("UFLOAT", 9),
            ("UINT", 27),
        ),
    ),
    (18, (("$end", -18), ("EASTWEST", -18), ("UFLOAT", 31), ("UINT", 29))),
    (
        19,
        (
            ("$end", -14),
            ("DEGREE", -14),
            ("EASTWEST", -14),
            ("HOUR", -14),
            ("MINUTE", -14),
            ("NORTHSOUTH", -14),
            ("SECOND", -14),
            ("SIMPLE_UNIT", -14),
        ),
    ),
    (20, (("$end", -25), ("EASTWEST", -25), ("NORTHSOUTH", -25), ("UFLOAT", 34), ("UINT", 32))),
    (21, (("UFLOAT", 9), ("UINT", 35))),
    (22, (("$end", -24), ("EASTWEST", -24))),
    (23, (("$end", -31), ("EASTWEST", -31), ("NORTHSOUTH", -31))),
    (24, (("$end", -33), ("EASTWEST", -33), ("NORTHSOUTH", -33))),
    (25, (("$end", -34), ("EASTWEST", -34), ("NORTHSOUTH", -34))),
    (26, (("$end", -35), ("EASTWEST", -35), ("NORTHSOUTH", -35))),
    (
        27,
        (
            ("$end", -12),
            ("DEGREE", -12),
            ("EASTWEST", -12),
            ("HOUR", -12),
            ("MINUTE", -12),
            ("NORTHSOUTH", -12),
            ("SECOND", -12),
            ("SIMPLE_UNIT", -12),
        ),
    ),
    (
        28,
        (
            ("$end", -16),
            ("DEGREE", -16),
            ("EASTWEST", -16),
            ("HOUR", -16),
            ("MINUTE", -16),
            ("NORTHSOUTH", -16),
            ("SECOND", -16),
            ("SIMPLE_UNIT", -16),
        ),
    ),
    (29, (("$end", -12), ("EASTWEST", -12), ("MINUTE", 37))),
    (30, (("$end", -19), ("EASTWEST", -19))),
    (31, (("$end", -11), ("EASTWEST", -11), ("MINUTE", 38))),
    (32, (("$end", -12), ("EASTWEST", -12), ("MINUTE", 39), ("NORTHSOUTH", -12))),
    (33, (("$end", -26), ("EASTWEST", -26), ("NORTHSOUTH", -26))),
    (34, (("$end", -11), ("EASTWEST", -11), ("MINUTE", 40), ("NORTHSOUTH", -11))),
    (
        35,
        (
            ("$end", -12),
            ("COLON", 41),
            ("DEGREE", -12),
            ("EASTWEST", -12),
            ("HOUR", -12),
            ("MINUTE", -12),
            ("NORTHSOUTH", -12),
            ("SECOND", -12),
            ("SIMPLE_UNIT", -12),
        ),
    ),
    (
        36,
        (
            ("$end", -15),
            ("DEGREE", -15),
            ("EASTWEST", -15),
            ("HOUR", -15),
            ("MINUTE", -15),
            ("NORTHSOUTH", -15),
            ("SECOND", -15),
            ("SIMPLE_UNIT", -15),
        ),
    ),
    (37, (("$end", -20), ("EASTWEST", -20), ("UFLOAT", 9), ("UINT", 27))),
    (38, (("$end", -21), ("EASTWEST", -21))),
    (39, (("$end", -27), ("EASTWEST", -27), ("NORTHSOUTH", -27), ("UFLOAT", 9), ("UINT", 27))),
    (40, (("$end", -28), ("EASTWEST", -28), ("NORTHSOUTH", -28))),
    (41, (("UFLOAT", 9), ("UINT", 27))),
    (42, (("$end", -22), ("EASTWEST", -22), ("SECOND", 45))),
    (43, (("$end", -29), ("EASTWEST", -29), ("NORTHSOUTH", -29), ("SECOND", 46))),
    (
        44,
        (
            ("$end", -17),
            ("DEGREE", -17),
            ("EASTWEST", -17),
            ("HOUR", -17),
            ("MINUTE", -17),
            ("NORTHSOUTH", -17),
            ("SECOND", -17),
            ("SIMPLE_UNIT", -17),
        ),
    ),
    (45, (("$end", -23), ("EASTWEST", -23))),
    (46, (("$end", -30), ("EASTWEST", -30), ("NORTHSOUTH", -30))),
)
_CANONICAL_GOTO_ROWS = (
    (0, (("angle", 1), ("sign", 2))),
    (2, (("dms", 5), ("generic", 10), ("hms", 4), ("simple", 6), ("ufloat", 8))),
    (4, (("eastwest", 11),)),
    (5, (("dir", 13),)),
    (6, (("dir", 16),)),
    (7, (("ufloat", 19),)),
    (17, (("ufloat", 28),)),
    (18, (("ufloat", 30),)),
    (20, (("ufloat", 33),)),
    (21, (("ufloat", 36),)),
    (37, (("ufloat", 42),)),
    (39, (("ufloat", 43),)),
    (41, (("ufloat", 44),)),
)
_CANONICAL_DEFAULTED_STATES = ((11, -1), (12, -6), (13, -2), (14, -8), (15, -9), (16, -3))
_CANONICAL_PRODUCTIONS = (
    ("S' -> angle", "S'", 1, None),
    ("angle -> sign hms eastwest", "angle", 3, "p_angle"),
    ("angle -> sign dms dir", "angle", 3, "p_angle"),
    ("angle -> sign simple dir", "angle", 3, "p_angle"),
    ("sign -> SIGN", "sign", 1, "p_sign"),
    ("sign -> <empty>", "sign", 0, "p_sign"),
    ("eastwest -> EASTWEST", "eastwest", 1, "p_eastwest"),
    ("eastwest -> <empty>", "eastwest", 0, "p_eastwest"),
    ("dir -> EASTWEST", "dir", 1, "p_dir"),
    ("dir -> NORTHSOUTH", "dir", 1, "p_dir"),
    ("dir -> <empty>", "dir", 0, "p_dir"),
    ("ufloat -> UFLOAT", "ufloat", 1, "p_ufloat"),
    ("ufloat -> UINT", "ufloat", 1, "p_ufloat"),
    ("generic -> ufloat", "generic", 1, "p_generic"),
    ("generic -> UINT ufloat", "generic", 2, "p_generic"),
    ("generic -> UINT COLON ufloat", "generic", 3, "p_generic"),
    ("generic -> UINT UINT ufloat", "generic", 3, "p_generic"),
    ("generic -> UINT COLON UINT COLON ufloat", "generic", 5, "p_generic"),
    ("hms -> UINT HOUR", "hms", 2, "p_hms"),
    ("hms -> UINT HOUR ufloat", "hms", 3, "p_hms"),
    ("hms -> UINT HOUR UINT MINUTE", "hms", 4, "p_hms"),
    ("hms -> UINT HOUR UFLOAT MINUTE", "hms", 4, "p_hms"),
    ("hms -> UINT HOUR UINT MINUTE ufloat", "hms", 5, "p_hms"),
    ("hms -> UINT HOUR UINT MINUTE ufloat SECOND", "hms", 6, "p_hms"),
    ("hms -> generic HOUR", "hms", 2, "p_hms"),
    ("dms -> UINT DEGREE", "dms", 2, "p_dms"),
    ("dms -> UINT DEGREE ufloat", "dms", 3, "p_dms"),
    ("dms -> UINT DEGREE UINT MINUTE", "dms", 4, "p_dms"),
    ("dms -> UINT DEGREE UFLOAT MINUTE", "dms", 4, "p_dms"),
    ("dms -> UINT DEGREE UINT MINUTE ufloat", "dms", 5, "p_dms"),
    ("dms -> UINT DEGREE UINT MINUTE ufloat SECOND", "dms", 6, "p_dms"),
    ("dms -> generic DEGREE", "dms", 2, "p_dms"),
    ("simple -> generic", "simple", 1, "p_simple"),
    ("simple -> generic MINUTE", "simple", 2, "p_simple"),
    ("simple -> generic SECOND", "simple", 2, "p_simple"),
    ("simple -> generic SIMPLE_UNIT", "simple", 2, "p_simple"),
)
_TABLE_SOURCE_DIGESTS = {
    "angle_lextab.py": "719186bf0e70c8d88bdecfc545db8c31fabc1b1429fd439840551938234b0428",
    "angle_parsetab.py": "2ffeed507ef343173a9fda7f7a0635872e6eb59cf3261ecabecb5222619a46f4",
}

_SOURCE_FUNCTIONS = (
    _parsing.lex,
    _parsing.yacc,
    *(vars(cls)[name] for cls, names in _LIVE_METHOD_NAMES for name in names),
    _ORIGINAL,
    _NORMALIZER_FUNCTION,
    _ANGLE._set_unit,
    _ANGLE._wrap_at,
    _LATITUDE.__new__,
    _LATITUDE._validate_angles,
    _LONGITUDE.__new__,
    _LONGITUDE.wrap_angle.fset,
    _PARSER.__init__,
    _PARSER.parse,
    _PARSER._make_parser.__func__,
    _PARSER._get_simple_unit_names.__func__,
    _formats.parse_angle,
    _formats._check_hour_range,
    _formats._check_minute_range,
    _formats._check_second_range,
)


def _source_matches():
    try:
        for name, digest in _TABLE_SOURCE_DIGESTS.items():
            if (
                hashlib.sha256(Path(_formats.__file__).with_name(name).read_bytes()).hexdigest()
                != digest
            ):
                return False
        code_maps = {}
        for module, digest in _SOURCE_DIGESTS.items():
            path = Path(module.__file__)
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                return False
            codes = {}

            def visit(code):
                codes[code.co_qualname] = code
                for item in code.co_consts:
                    if type(item) is types.CodeType:
                        visit(item)

            visit(compile(raw, str(path), "exec", dont_inherit=True))
            code_maps[module.__name__] = codes
        for function in _SOURCE_FUNCTIONS:
            if (
                type(function) is not types.FunctionType
                or function.__globals__ is not vars(sys.modules[function.__module__])
                or _EPV_CODE(function.__code__)
                != _EPV_CODE(code_maps[function.__module__][function.__qualname__])
            ):
                return False
        owner = getattr(_COLUMN_GETITEM, "__objclass__", None)
        return (
            type(_NEW_DESCRIPTOR) is staticmethod
            and type(_NORMALIZER_DESCRIPTOR) is staticmethod
            and type(_NORMALIZER).__module__ == "functools"
            and type(_NORMALIZER).__name__ == "_lru_cache_wrapper"
            and type(_COLUMN_GETITEM) in (types.MethodDescriptorType, types.WrapperDescriptorType)
            and owner is _COLUMN_SHIM
            and owner.__module__ == "astropy.table._column_mixins"
            and owner.__name__ == "_ColumnGetitemShim"
            and vars(owner).get("__getitem__") is _COLUMN_GETITEM
            and hashlib.sha256(Path(_COLUMN_MIXINS.__file__).read_bytes()).hexdigest()
            == "dddb967875942c5a72b7c3086112679945a2f0e4dc86334c9c4c417cc254ee28"
        )
    except Exception:
        return False


_SOURCE_OK = _source_matches()
_METHOD_BINDINGS = tuple(
    (owner, name, vars(owner)[name])
    for owner, names in (
        (_parsing, ("lex", "yacc")),
        *_LIVE_METHOD_NAMES,
        (_ANGLE, ("_set_unit", "_wrap_at")),
        (_LATITUDE, ("__new__", "_validate_angles")),
        (_LONGITUDE, ("__new__", "wrap_angle")),
        (_PARSER, ("__init__", "parse", "_make_parser", "_get_simple_unit_names")),
        (
            _formats,
            ("parse_angle", "_check_hour_range", "_check_minute_range", "_check_second_range"),
        ),
    )
    for name in names
)
_EPV_STATES = tuple(
    (name, function, function.__code__)
    for name, function in (
        ("_guards", _EPV_GUARDS),
        ("_runtime_supported", _EPV_RUNTIME),
        ("_disabled", _EPV_DISABLED),
        ("_code", _EPV_CODE),
    )
)
_FUNCTION_STATES = tuple(
    (function, function.__code__, function.__defaults__, function.__kwdefaults__)
    for function in _SOURCE_FUNCTIONS
)
_CLASS_BINDINGS = (
    (_formats, "parsing", _parsing),
    (_parsing, "ThreadSafeParser", _THREAD_SAFE_PARSER),
    (_parsing, "LRParser", _LR_PARSER),
    (_parsing, "Lexer", _LEXER),
    (_ply_yacc, "LRParser", _LR_PARSER),
    (_ply_yacc, "MiniProduction", _MINI_PRODUCTION),
    (_ply_yacc, "Production", _PRODUCTION),
    (_ply_lex, "Lexer", _LEXER),
    (_core, "Angle", _ANGLE),
    (_core, "Longitude", _LONGITUDE),
    (_core, "Latitude", _LATITUDE),
    (_coordinates, "Angle", _ANGLE),
    (_coordinates, "Longitude", _LONGITUDE),
    (_coordinates, "Latitude", _LATITUDE),
    (_formats, "_AngleParser", _PARSER),
    (_column, "Column", _Column),
)


def _runtime_supported():
    return (
        _SOURCE_OK
        and _PARSE_OK
        and all(
            vars(_epv).get(name) is function and function.__code__ is code
            for name, function, code in _EPV_STATES
        )
        and _EPV_RUNTIME is _EXPECTED_EPV_RUNTIME
        and _EPV_GUARDS is _EXPECTED_EPV_GUARDS
        and _EPV_DISABLED is _EXPECTED_EPV_DISABLED
        and _EPV_RUNTIME()
        and sys.modules.get(__name__) is _MODULE
        and _epv._runtime_supported is _EPV_RUNTIME
        and _epv._guards is _EPV_GUARDS
        and _epv._disabled is _EPV_DISABLED
        and _epv._code is _EPV_CODE
        and _epv._MONITOR_GETLOCAL is _GETLOCAL
        and _SET_UNIT is _EXPECTED_SET_UNIT
        and _ORIGINAL is _EXPECTED_ORIGINAL
        and _PARSE is _EXPECTED_PARSE
        and _NORMALIZER is _EXPECTED_NORMALIZER
        and vars(_NATIVE).get("angle_sexagesimal_components") is _EXPECTED_PARSE
        and all(vars(module).get(name) is value for module, name, value in _CLASS_BINDINGS)
    )


def _quiet():
    for namespace, name, function, code in _LOCAL_BINDINGS:
        if namespace.get(name) is not function or function.__code__ is not code:
            return False
    for tool in range(6):
        for code in _LOCAL_CODES:
            if _GETLOCAL(tool, code):
                return False
    return True


def _live_rule(function, name):
    # These functions are freshly created on genuine cold initialization, so
    # compare their source-backed nested code and globals, not object identity.
    return (
        type(function) is types.FunctionType
        and type(name) is str
        and function.__code__ is _RULE_CODES.get(name)
        and function.__globals__ is vars(_formats)
        and function.__closure__ is None
        and function.__defaults__ is None
        and function.__kwdefaults__ is None
        and type(function.__name__) is str
        and function.__name__ == name
    )


def _live_lexer_rules(rules):
    if type(rules) is not list or len(rules) != len(_CANONICAL_LEXER_RULES):
        return False
    for rule, (pattern, flags, expected_indexes) in zip(rules, _CANONICAL_LEXER_RULES):
        if type(rule) is not tuple or len(rule) != 2:
            return False
        regex, indexes = rule
        if (
            type(regex) is not _REGEX_PATTERN
            or type(regex.pattern) is not str
            or regex.pattern != pattern
            or regex.flags != flags
            or type(indexes) is not list
            or len(indexes) != len(expected_indexes)
        ):
            return False
        for item, expected in zip(indexes, expected_indexes):
            if expected is None:
                if item is not None:
                    return False
                continue
            if type(item) is not tuple or len(item) != 2:
                return False
            function, token = item
            function_name, expected_token = expected
            if type(token) is not str or token != expected_token:
                return False
            if function_name is None:
                if function is not None:
                    return False
            elif not _live_rule(function, function_name):
                return False
    return True


def _live_table(table, expected_rows):
    # Check exact primitive types before dictionary lookup/equality. A replaced
    # key or nested mapping must not execute a custom hash/comparison callback
    # merely because the admission guard inspects it.
    if type(table) is not dict or len(table) != len(expected_rows):
        return False
    for state, row in table.items():
        if type(state) is not int or type(row) is not dict:
            return False
        if any(type(name) is not str or type(action) is not int for name, action in row.items()):
            return False
    for state, expected in expected_rows:
        row = table.get(state)
        if row is None or len(row) != len(expected):
            return False
        if any(row.get(name) != action for name, action in expected):
            return False
    return True


def _live_defaulted_states(states):
    return (
        type(states) is dict
        and len(states) == len(_CANONICAL_DEFAULTED_STATES)
        and all(type(state) is int and type(action) is int for state, action in states.items())
        and all(states.get(state) == action for state, action in _CANONICAL_DEFAULTED_STATES)
    )


def _live_lexer_controls(lexed):
    for name in ("lextokens", "lextokens_all"):
        tokens = lexed.get(name)
        if (
            type(tokens) is not set
            or any(type(token) is not str for token in tokens)
            or tuple(sorted(tokens)) != _CANONICAL_LEXER_TOKENS
        ):
            return False
    for name, expected in (("lexstateinfo", "inclusive"), ("lexstateignore", " ")):
        state = lexed.get(name)
        if (
            type(state) is not dict
            or len(state) != 1
            or not all(type(key) is str and key == "INITIAL" for key in state)
            or type(state["INITIAL"]) is not str
            or state["INITIAL"] != expected
        ):
            return False
    return (
        type(lexed.get("lexreflags")) is int
        and lexed["lexreflags"] == 64
        and type(lexed.get("lexliterals")) is str
        and lexed["lexliterals"] == ""
        and type(lexed.get("lexignore")) is str
        and lexed["lexignore"] == " "
        and lexed.get("lexoptimize") is True
        and type(lexed.get("lexstatestack")) is list
        and not lexed["lexstatestack"]
    )


def _live_parser_default():
    # Read raw dictionaries only after exact-type/layout checks; never resolve
    # a replaced instance method or descriptor while deciding to fall back.
    for cls, descriptor in _LIVE_LAYOUT:
        namespace = vars(cls)
        if (
            namespace.get("__dict__") is not descriptor
            or "__getattribute__" in namespace
            or "__getattr__" in namespace
            or "__new__" in namespace
        ):
            return False
    if vars(_ply_yacc).get("yaccdevel") is not False:
        return False
    state = vars(_THREAD_LOCAL)
    if "_parser" not in state:
        return True  # Preserve cold initialization for the first genuine parse.
    wrapper, lexer = state["_parser"], state.get("_lexer")
    if type(wrapper) is not _THREAD_SAFE_PARSER or type(lexer) is not _LEXER:
        return False
    wrapped = vars(wrapper)
    parser = wrapped.get("parser")
    if (
        "parse" in wrapped
        or type(wrapped.get("_lock")) is not _LOCK_TYPE
        or type(parser) is not _LR_PARSER
    ):
        return False
    parsed, lexed = vars(parser), vars(lexer)
    if (
        not _live_table(parsed.get("action"), _CANONICAL_ACTION_ROWS)
        or not _live_table(parsed.get("goto"), _CANONICAL_GOTO_ROWS)
        or not _live_defaulted_states(parsed.get("defaulted_states"))
        or not _live_lexer_controls(lexed)
    ):
        return False
    if any(name in parsed for name in ("parse", "parsedebug", "parseopt", "parseopt_notrack")):
        return False
    if any(name in lexed for name in ("token", "input", "begin")):
        return False
    # LRParser normally retains the bound lexer token method after a parse.
    token = parsed.get("token")
    if token is not None and (
        type(token) is not types.MethodType
        or token.__self__ is not lexer
        or token.__func__ is not vars(_LEXER)["token"]
    ):
        return False
    if not _live_rule(parsed.get("errorfunc"), "p_error"):
        return False
    productions = parsed.get("productions")
    if type(productions) is not list or len(productions) != len(_CANONICAL_PRODUCTIONS):
        return False
    for index, (production, expected) in enumerate(zip(productions, _CANONICAL_PRODUCTIONS)):
        if type(production) is not _MINI_PRODUCTION and type(production) is not _PRODUCTION:
            return False
        entry = vars(production)
        text, name, length, function_name = expected
        if (
            type(entry.get("str")) is not str
            or entry["str"] != text
            or type(entry.get("name")) is not str
            or entry["name"] != name
            or type(entry.get("len")) is not int
            or entry["len"] != length
            or (function_name is None and entry.get("func") is not None)
            or (function_name is not None and type(entry.get("func")) is not str)
            or entry.get("func") != function_name
        ):
            return False
        if index == 0 and entry.get("func") is None and entry.get("callable") is None:
            continue
        if not _live_rule(entry.get("callable"), entry.get("func")):
            return False
    states = lexed.get("lexstatere")
    errors, ends = lexed.get("lexstateerrorf"), lexed.get("lexstateeoff")
    if (
        type(states) is not dict
        or len(states) != 1
        or not all(type(name) is str and name == "INITIAL" for name in states)
        or type(errors) is not dict
        or len(errors) != 1
        or not all(type(name) is str and name == "INITIAL" for name in errors)
        or type(ends) is not dict
        or ends
        or type(lexed.get("lexstate")) is not str
        or lexed["lexstate"] != "INITIAL"
        or lexed.get("lexre") is not states["INITIAL"]
        or lexed.get("lexeoff") is not None
        or not _live_rule(errors["INITIAL"], "t_error")
        or not _live_rule(lexed.get("lexerrorf"), "t_error")
    ):
        return False
    return _live_lexer_rules(lexed["lexre"]) and all(
        _live_lexer_rules(rules) for rules in states.values()
    )


def _numeric_image_default(image):
    # Only inspect the bytes emitted by the genuine opaque-state serializer;
    # no bytes-to-state/restore path is added. Its supported ABI is GNU x86_64.
    if type(image) is not bytes or len(image) != 46 or image[:10] != b"PNM-FENV1\0":
        return False
    control = image[10] | image[11] << 8
    mxcsr = image[38] | image[39] << 8 | image[40] << 16 | image[41] << 24
    # Default x87 precision/rounding with all traps masked. SSE: all traps
    # masked, nearest rounding, DAZ/FTZ off. Sticky status flags are not changed
    # or required clear. Flags, errno, x87 pointer metadata and all-state parity
    # remain separate observations, not a consequence of this admission check.
    return control == 0x037F and mxcsr & 0xFFC0 == 0x1F80


def _numeric_policy():
    if not _NUMERIC_HELPERS_OK or _NUMERIC_HELPERS is not _EXPECTED_NUMERIC_HELPERS:
        return False
    for name, function in _EXPECTED_NUMERIC_HELPERS:
        if (
            vars(_NATIVE).get(name) is not function
            or type(function) is not types.BuiltinFunctionType
            or function.__self__ is not _NATIVE
            or function.__module__ != "rastropy._native"
            or function.__name__ != name
            or function.__qualname__ != name
        ):
            return False
    supported, capture, key = (function for _, function in _EXPECTED_NUMERIC_HELPERS)
    try:
        if supported() is not True:
            return False
        state = capture()
        return state is not None and _numeric_image_default(key(state))
    except Exception:
        return False


def _guards(scope, *, entering=False):
    return (
        _runtime_supported()
        and _EPV_GUARDS()
        and _quiet()
        and _numeric_policy()
        and vars(_ANGLE).get("__new__") is (_NEW_DESCRIPTOR if entering else scope.descriptor)
        and all(vars(owner).get(name) is descriptor for owner, name, descriptor in _METHOD_BINDINGS)
        and vars(_ANGLE).get("_convert_unit_to_angle_unit") is _NORMALIZER_DESCRIPTOR
        and _NORMALIZER.__wrapped__ is _NORMALIZER_FUNCTION
        and vars(_PARSER).get("_thread_local") is _THREAD_LOCAL
        and _live_parser_default()
        and _Column.__getitem__ is _COLUMN_GETITEM
        and _column._ColumnGetitemShim is _COLUMN_SHIM
        and sys.modules.get("astropy.table._column_mixins") is _COLUMN_MIXINS
        and vars(_COLUMN_SHIM).get("__getitem__") is _COLUMN_GETITEM
        and _Column.__bases__ == _COLUMN_BASES
        and _core.np is np
        and _core.u is _units
        and _core.formats is _formats
        and _formats.np is np
        and _formats.u is _units
        and _units.deg is _DEG
        and _units.hourangle is _HOURANGLE
        and _units.hour is _HOUR
        and all(
            function.__code__ is code
            and function.__defaults__ is defaults
            and function.__kwdefaults__ is kwdefaults
            for function, code, defaults, kwdefaults in _FUNCTION_STATES
        )
        and _LONGITUDE._default_wrap_angle is _DEFAULT_WRAP
        and type(_DEFAULT_WRAP) is _ANGLE
        and _DEFAULT_WRAP.unit is _units.deg
        and _DEFAULT_WRAP.shape == ()
        and _DEFAULT_WRAP.dtype is _F64
        and _TOBYTES(_VIEW(_DEFAULT_WRAP, type=_ARRAY)) == _WRAP_BITS
        and np.ndarray is _ARRAY
        and np.inexact is _INEXACT
        and np.float64 is _FLOAT64
        and np.asarray is _ASARRAY
        and np.abs is _ABS
        and np.copysign is _COPYSIGN
        and np.any is _ANY
        and _ARRAY.view is _VIEW
        and _ARRAY.reshape is _RESHAPE
        and _ARRAY.astype is _ASTYPE
        and _ARRAY.tobytes is _TOBYTES
        and builtins.map is _MAP
        and itertools.repeat is _REPEAT
        and deque is _DEQUE
    )


def _arguments(args, kwargs):
    names = ("angle", "unit", "dtype", "copy")
    if len(args) > 4 or any(key not in names for key in kwargs):
        return None
    bound = dict(zip(names, args))
    for key, value in kwargs.items():
        if key in bound:
            return None
        bound[key] = value
    if "angle" not in bound:
        return None
    unit = bound.get("unit")
    dtype = bound.get("dtype", _INEXACT)
    copy = bound.get("copy", True)
    if (
        not any(unit is value for value in (_DEG, _HOURANGLE, _HOUR))
        or not any(dtype is value for value in (_INEXACT, _FLOAT64, _F64))
        or (copy is not True and copy is not None)
    ):
        return None
    return bound["angle"], unit, dtype, copy


def _words(angle):
    column = type(angle) is _Column
    if not (type(angle) is _ARRAY or column):
        return None
    if (
        angle.ndim != 1
        or not 256 <= angle.size <= 1_000_000
        or not angle.dtype.isnative
        or angle.dtype.metadata is not None
        or (not column and (not angle.flags.c_contiguous or not angle.flags.aligned))
        or (column and angle.dtype.kind != "S")
        or (not column and angle.dtype.kind != "U")
    ):
        return None
    if column:
        width = angle.dtype.itemsize
        if not 1 <= width <= 32:
            return None
        # Exact original ColumnS iteration decodes to builtin str, unlike plain
        # ndarrayS iteration. Do not coerce the latter: its reference bits differ.
        plain = _VIEW(angle, type=_ARRAY)
        text = _ASTYPE(plain, f"U{width}", order="C", copy=True, subok=False)
    else:
        text, width = angle, angle.dtype.itemsize // 4
    if not 1 <= width <= 32:
        return None
    words = _RESHAPE(_VIEW(text, _U32), (angle.size, width))
    return words, column


def _components(result, n):
    if type(result) is not tuple or len(result) != 5:
        return False
    return all(
        type(value) is _ARRAY
        and value.dtype is dtype
        and value.shape == (n,)
        and value.flags.c_contiguous
        and value.flags.aligned
        for value, dtype in zip(result, (_U8, _U16, _U8, _U32, _U32))
    )


class AngleParsingScope:
    """One main-thread/context owner of the original Angle new slot."""

    def __init__(self):
        self.counts, self.fallbacks = Counter(), Counter()
        self.active = self.entered = self.installed = self.restored = False
        self.owner = self.token = None
        self.issues = []
        self.sky_init = None
        scope = self
        original, normalizer, native_parse = (
            _EXPECTED_ORIGINAL,
            _EXPECTED_NORMALIZER,
            _EXPECTED_PARSE,
        )

        set_unit = _EXPECTED_SET_UNIT

        @functools.wraps(original)
        def wrapped(cls, *args, **kwargs):
            def fallback(reason):
                scope.fallbacks[reason] += 1
                return original(cls, *args, **kwargs)

            if (
                not scope.active
                or threading.get_ident() != scope.owner
                or _CONTEXT.get() is not scope
            ):
                return original(cls, *args, **kwargs)
            if not _guards(scope):
                return fallback("global_policy_or_binding")
            if not any(cls is value for value in (_ANGLE, _LONGITUDE, _LATITUDE)):
                return fallback("class")
            bound = _arguments(args, kwargs)
            if bound is None:
                return fallback("signature_unit_dtype_copy")
            angle, unit, dtype, copy = bound
            if cls is _LATITUDE and unit is not _DEG:
                return fallback("latitude_unit")
            try:
                packed = _words(angle)
            except (UnicodeError, ValueError, TypeError):
                return fallback("text_layout_or_decoding")
            if packed is None:
                return fallback("array_domain")
            words, column = packed
            scope.counts["native_attempts"] += 1
            try:
                result = native_parse(words, hour=unit is not _DEG)
            except (ValueError, TypeError):
                return fallback("native_domain")
            if result is None or not _components(result, angle.size):
                return fallback("text_domain_or_components")
            negative, major, minute, numerator, scale = result
            # Reject scalar-validation and scalar-default-wrap corner domains
            # before either genuine parser call or any unit-cache access.
            if cls is _LATITUDE and _ANY(
                (major > 90) | ((major == 90) & ((minute > 0) | (numerator > 0)))
            ):
                return fallback("latitude_range")
            if cls is _LONGITUDE and _ANY(
                (negative != 0) & ((major != 0) | (minute != 0) | (numerator != 0))
            ):
                return fallback("negative_longitude_scalar_wrap")
            normalized = normalizer(unit)  # one genuine original cache access
            first = _COLUMN_GETITEM(angle, 0) if column else angle[0]
            last = _COLUMN_GETITEM(angle, -1) if column else angle[-1]
            # These four genuine accesses also initialize/update selected PLY
            # state with the same final text/unit as the original row loop.
            first_angle = original(_ANGLE, first, normalized, copy=_COPY_IF_NEEDED)
            last_angle = original(_ANGLE, last, normalized, copy=_COPY_IF_NEEDED)
            absolute = _ABS(_ASTYPE(major, _F64, copy=True)) + minute / 60.0
            absolute += (_ASTYPE(numerator, _F64, copy=True) / scale) / 3600.0
            values = _COPYSIGN(absolute, 1 - 2 * _ASTYPE(negative, _F64, copy=True))
            # Reference Quantity construction stacks scalar Angles, then views
            # the same-class carrier and sets its unit again. Retain that base
            # graph instead of exposing a direct ndarray base.
            carrier = original(cls, values, normalized, dtype=dtype, copy=copy)
            answer = _VIEW(carrier, type=cls)
            set_unit(answer, normalized)
            # Original string-array census:3*N+4 normalizer accesses. This path
            # has1+4+4, so replay the remaining3*N-5 through the genuine C cache.
            replay = 3 * angle.size - 5
            _DEQUE(_MAP(normalizer, _REPEAT(normalized, replay)), maxlen=0)
            scope.counts["cache_replayed_calls"] += replay
            scope.counts["rows"] += angle.size
            scope.counts["accepted"] += 1
            scope.counts["column_accepts" if column else "ndarray_accepts"] += 1
            # Keep both genuine scalar temporaries until all work is complete.
            del first_angle, last_angle
            return answer

        self.wrapped = wrapped
        self.descriptor = staticmethod(wrapped)

    def __enter__(self):
        global _ACTIVE
        with _INSTALL:
            if sys.modules.get(__name__) is not _MODULE:
                raise ScopeError("stale angle parsing module rejected")
            if threading.current_thread() is not threading.main_thread():
                raise ScopeError("main-thread installation required")
            if _ACTIVE is not None or self.entered:
                raise ScopeError("nested/concurrent/reused installation rejected")
            if vars(_ANGLE).get("__new__") is not _NEW_DESCRIPTOR:
                raise ScopeError("canonical original Angle new descriptor changed")
            install = _runtime_supported() and not _EPV_DISABLED() and _guards(self, entering=True)
            from . import _coordinate_text as pairs

            token = None
            try:
                token = _CONTEXT.set(self)
                self.token, self.owner = token, threading.get_ident()
                self.active = self.entered = True
                _ACTIVE = self
                if install:
                    self.sky_init = pairs.scoped_init(self)
                    _ANGLE.__new__ = self.descriptor
                    if self.sky_init is not None:
                        pairs.SkyCoord.__init__ = self.sky_init
                    self.installed = True
                return self
            except BaseException:
                if self.sky_init is not None and pairs.SkyCoord.__init__ is self.sky_init:
                    pairs.SkyCoord.__init__ = pairs._INIT
                if vars(_ANGLE).get("__new__") is self.descriptor:
                    _ANGLE.__new__ = _NEW_DESCRIPTOR
                if token is not None:
                    _CONTEXT.reset(token)
                if _ACTIVE is self:
                    _ACTIVE = None
                self.active = self.entered = self.installed = False
                self.owner = self.token = None
                raise

    def __exit__(self, kind, value, traceback):
        global _ACTIVE
        with _INSTALL:
            if not self.active or _ACTIVE is not self or threading.get_ident() != self.owner:
                raise ScopeError("inactive/foreign exit rejected before mutation")
            try:
                _CONTEXT.reset(self.token)
            except (ValueError, RuntimeError) as error:
                raise ScopeError("exit must occur in owning Context") from error
            drift = self.installed and vars(_ANGLE).get("__new__") is not self.descriptor
            if self.installed:
                _ANGLE.__new__ = _NEW_DESCRIPTOR
            sky_drift = False
            if self.sky_init is not None:
                from . import _coordinate_text as pairs

                if pairs.SkyCoord.__init__ is self.sky_init:
                    pairs.SkyCoord.__init__ = pairs._INIT
                else:
                    sky_drift = True
                    self.issues.append("SkyCoord init drift; foreign replacement retained")
            self.active, self.restored = False, True
            _ACTIVE = None
            if drift:
                self.issues.append("Angle new descriptor drift; original restored")
        if (drift or sky_drift) and kind is None:
            raise ScopeError(self.issues[-1])
        return False

    def snapshot(self):
        return {
            "counts": {
                key: self.counts[key]
                for key in (
                    "accepted",
                    "native_attempts",
                    "rows",
                    "cache_replayed_calls",
                    "column_accepts",
                    "ndarray_accepts",
                    "coordinate_batches",
                    "coordinate_rows",
                )
            },
            "fallbacks": dict(self.fallbacks),
            "active": self.active,
            "entered": self.entered,
            "installed": self.installed,
            "restored": self.restored,
            "issues": list(self.issues),
            "native_available": _PARSE_OK,
            "threshold": 256,
            "max_rows": 1_000_000,
            "selected_parser_and_cache_replay_only": True,
            "full_state_equivalence_proven": False,
            "negative_nonzero_Longitude_and_non_float64_dtype_use_original": True,
        }


def accelerate_angle_parsing():
    return AngleParsingScope()


_EXPECTED_SET_UNIT = _SET_UNIT
_EXPECTED_ORIGINAL = _ORIGINAL
_EXPECTED_PARSE, _EXPECTED_NORMALIZER = _PARSE, _NORMALIZER
_EXPECTED_EPV_RUNTIME, _EXPECTED_EPV_GUARDS, _EXPECTED_EPV_DISABLED = (
    _EPV_RUNTIME,
    _EPV_GUARDS,
    _EPV_DISABLED,
)
_LOCAL_BINDINGS = tuple(
    (globals(), name, globals()[name], globals()[name].__code__)
    for name in (
        "_runtime_supported",
        "_quiet",
        "_guards",
        "_arguments",
        "_words",
        "_components",
        "_live_rule",
        "_live_lexer_rules",
        "_live_table",
        "_live_defaulted_states",
        "_live_lexer_controls",
        "_live_parser_default",
        "_numeric_image_default",
        "_numeric_policy",
    )
)
_LOCAL_ROOTS = (
    *_SOURCE_FUNCTIONS,
    _source_matches,
    *(x[2] for x in _LOCAL_BINDINGS),
    AngleParsingScope.__init__,
    AngleParsingScope.__enter__,
    AngleParsingScope.__exit__,
    AngleParsingScope.snapshot,
    accelerate_angle_parsing,
)


def _fixed_codes():
    codes, seen = [], set()

    def visit(code):
        if id(code) not in seen:
            seen.add(id(code))
            codes.append(code)
            for item in code.co_consts:
                if type(item) is types.CodeType:
                    visit(item)

    for function in _LOCAL_ROOTS:
        visit(function.__code__)
    return tuple(codes)


_LOCAL_CODES = _fixed_codes()
