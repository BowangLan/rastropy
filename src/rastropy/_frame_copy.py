"""Copy independent, memoized coordinate metadata in ordinary Astropy objects."""

import copy
import copyreg
import sys
import threading
import warnings
from abc import ABCMeta
from contextlib import contextmanager
from contextvars import ContextVar

import astropy
from astropy import units as u
from astropy.coordinates import ICRS, Galactic
from astropy.wcs import WCS, FITSFixedWarning, Wcsprm
from astropy.wcs import wcs as _wcs
from astropy.wcs.wcs import WCSBase

from . import _native
from ._config import acceleration_enabled, record_dispatch

_FRAMES = (ICRS, Galactic)
_ACTIVE = ContextVar("rastropy_frame_copy", default=None)
_NATIVE = getattr(_native, "frame_info_copy", None)
_SUPPORTED = (
    sys.implementation.name == "cpython"
    and sys.version_info[:2] == (3, 12)
    and astropy.__version__ == "7.2.4"
    and _NATIVE is not None
)
_COPY = copy.deepcopy
_SHALLOW = copy.copy
_UNIT_COPY = u.UnitBase.__deepcopy__
_DISPATCH = getattr(copy, "_deepcopy_dispatch", {})
_ATOMIC = getattr(copy, "_deepcopy_atomic", None)
_DICT = getattr(copy, "_deepcopy_dict", None)
_LIST = getattr(copy, "_deepcopy_list", None)
_TUPLE = getattr(copy, "_deepcopy_tuple", None)
_RECONSTRUCT = copy._reconstruct
_KEEP = copy._keep_alive
_WCS_COPY = WCS.__deepcopy__
_HOOK = None
_WCS_NEW = WCSBase.__new__
_WCS_INIT = WCS.__init__
_BASE_INIT = WCSBase.__init__
_WCS_FIX = WCS.fix
_SCAMP = WCS._fix_scamp
_NAXIS = WCS._get_naxis
_DEFAULTS = ("_preserve_units", "_init_kwargs", "naxis", "_naxis", "_pixel_bounds")
_CACHE = "_components_and_classes_cache"


def _enabled():
    return (
        _SUPPORTED
        and acceleration_enabled()
        and getattr(_native, "frame_info_copy", None) is _NATIVE
        and copy.deepcopy is _COPY
        and copy._deepcopy_dispatch is _DISPATCH
        and copy._reconstruct is _RECONSTRUCT
        and copy._keep_alive is _KEEP
        and _DISPATCH.get(dict) is _DICT
        and _DISPATCH.get(tuple) is _TUPLE
        and _DISPATCH.get(list) is _LIST
        and _DISPATCH.get(str) is _ATOMIC
        and _DISPATCH.get(type(None)) is _ATOMIC
        and _DISPATCH.get(ABCMeta) is None
        and _DISPATCH.get(u.Unit) is None
        and _DISPATCH.get(u.CompositeUnit) is None
        and u.Unit.__deepcopy__ is _UNIT_COPY
        and u.CompositeUnit.__deepcopy__ is _UNIT_COPY
    )


def _owned():
    owner = _ACTIVE.get()
    return owner is not None and owner[0] is threading.current_thread() and owner[1]


def _frame(x, memo, active):
    # Exact frame class dispatch in copy.deepcopy comes after memo lookup,
    # before custom copiers and reductions. Preserve their original priority.
    method = getattr(x, "__deepcopy__", None)
    if method is not None:
        return method(memo)
    reducer = copy.dispatch_table.get(type(x))
    if reducer:
        rv = reducer(x)
    else:
        extended = getattr(x, "__reduce_ex__", None)
        if extended is not None:
            rv = extended(4)
        else:
            basic = getattr(x, "__reduce__", None)
            if not basic:
                raise copy.Error(f"un(deep)copyable object of type {type(x)}")
            rv = basic()
    if isinstance(rv, str):
        return x
    if (
        not active
        or type(memo) is not dict
        or type(rv) is not tuple
        or len(rv) != 5
        or rv[0] is not copyreg.__newobj__
        or reducer
        or rv[2] is not vars(x)
        or type(rv[2]) is not dict
        or any(type(k) is not str for k in rv[2])
        or type(x).__reduce_ex__ is not object.__reduce_ex__
        or type(x).__reduce__ is not object.__reduce__
        or not _enabled()
    ):
        return _RECONSTRUCT(x, memo, *rv)
    state = rv[2]
    info = state.get("representation_info")
    if type(info) is not dict:
        return _RECONSTRUCT(x, memo, *rv)

    def field(value, table):
        if value is info:
            result = _NATIVE(info, table, ABCMeta, u.Unit, u.CompositeUnit)
            if result is not None:
                record_dispatch("coordinates.deepcopy", "rust", type(x).__name__)
                return result
        return _COPY(value, table)

    def argument(value, table):
        if value is not state or id(state) in table:
            return _COPY(value, table)
        result = _DICT(state, table, field)
        _KEEP(state, table)
        return result

    return _RECONSTRUCT(x, memo, *rv, deepcopy=argument)


def _cached(value, memo):
    """Reach frames inside a local WCS without modifying Python's copy registry."""
    cls = type(value)
    if cls is tuple or cls is dict:
        copier = _TUPLE if cls is tuple else _DICT
    elif (cls is ICRS or cls is Galactic) and cls not in _DISPATCH:
        copier = None
    else:
        return _COPY(value, memo)
    if id(value) in memo:
        return _COPY(value, memo)
    result = _frame(value, memo, True) if copier is None else copier(value, memo, _cached)
    if result is not value:
        memo[id(value)] = result
        _KEEP(value, memo)
    return result


def _original_wcs_constructor(cls):
    if WCS.__init__ is not _WCS_INIT:
        return False
    if cls.__init__ is _WCS_INIT:
        return True
    from .wcs import WCS as LocalWCS
    from .wcs import _header

    return cls is LocalWCS and cls.__init__ is _header.local_init and _header._INIT is _WCS_INIT


def _ordinary_wcs(x, cls):
    """Conditions for omitting the temporary blank WCS in a deep copy."""
    return not (
        type(x) is not cls
        or not _enabled()
        or (WCS.__deepcopy__ is not _WCS_COPY and WCS.__deepcopy__ is not _HOOK)
        or cls.__new__ is not _WCS_NEW
        or cls.__setattr__ is not object.__setattr__
        or cls.__getattribute__ is not object.__getattribute__
        or not _original_wcs_constructor(cls)
        or getattr(_WCS_INIT, "__module__", None) != _wcs.__name__
        or getattr(_WCS_FIX, "__module__", None) != _wcs.__name__
        or getattr(_WCS_COPY, "__module__", None) != _wcs.__name__
        or copy.copy is not _SHALLOW
        or WCSBase.__init__ is not _BASE_INIT
        or cls.fix is not _WCS_FIX
        or cls._fix_scamp is not _SCAMP
        or cls._get_naxis is not _NAXIS
        or _wcs.Wcsprm is not Wcsprm
        or _wcs.WCSBase is not WCSBase
        or _wcs.FITSFixedWarning is not FITSFixedWarning
        or _wcs.warnings is not warnings
        or type(x.wcs) is not Wcsprm
        or x.sip is not None
        or x.cpdis1 is not None
        or x.cpdis2 is not None
        or x.det2im1 is not None
        or x.det2im2 is not None
    )


def copy_wcs(x, memo, cls, *, components=None):
    """Skip only the temporary blank two-axis WCS which the reference discards."""
    if type(memo) is not dict or not _ordinary_wcs(x, cls):
        return inherited_copy(x, memo)
    state = vars(x).copy()
    if (
        not all(type(key) is str for key in state)
        or tuple(state)[:5] != _DEFAULTS
        or type(state["naxis"]) is not int
    ):
        return _WCS_COPY(x, memo)
    out = _WCS_NEW(cls)
    # The default blank WCS performs a silent fix inside this context.
    # Entering the context invalidates per-module warning registries.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FITSFixedWarning)
    # The keys already exist on a blank WCS before the C pipeline is replaced.
    # Nothing else from that temporary instance survives WCS.__deepcopy__.
    out.__dict__.update(
        _preserve_units=False,
        _init_kwargs=dict(keysel=None, colsel=None, preserve_units=False),
        naxis=_COPY(x.naxis, memo),
        _naxis=[0, 0],
        _pixel_bounds=None,
    )
    _BASE_INIT(
        out,
        _COPY(x.sip, memo),
        (_COPY(x.cpdis1, memo), _COPY(x.cpdis2, memo)),
        _COPY(x.wcs, memo),
        (_COPY(x.det2im1, memo), _COPY(x.det2im2, memo)),
    )
    for key, val in state.items():
        if key == _CACHE and type(val) is tuple and components is not None:
            out.__dict__[key] = components(val, memo)
        elif key == _CACHE and type(val) is tuple and not _owned():
            out.__dict__[key] = _cached(val, memo)
        else:
            out.__dict__[key] = _COPY(val, memo)
    record_dispatch("wcs.deepcopy", "python", "direct initialization")
    return out


def inherited_copy(x, memo):
    method = WCS.__deepcopy__
    if method is _HOOK:
        method = _WCS_COPY
    return method(x, memo)


@contextmanager
def scope(*, components=None):
    """A WCS-only component copier leaves the global frame registry untouched."""
    global _HOOK
    if (
        threading.current_thread() is not threading.main_thread()
        or _owned()
        or not _enabled()
        or WCS.__deepcopy__ is not _WCS_COPY
        or any(cls in _DISPATCH for cls in _FRAMES)
    ):
        yield
        return
    owner = [threading.current_thread(), True]

    def frame(x, memo):
        return _frame(x, memo, _ACTIVE.get() is owner and _owned())

    def wcs(x, memo):
        if _ACTIVE.get() is owner and _owned():
            return copy_wcs(x, memo, WCS, components=components)
        return _WCS_COPY(x, memo)

    registrations = _FRAMES if components is None else ()
    token = _ACTIVE.set(owner)
    try:
        for cls in registrations:
            _DISPATCH[cls] = frame
        _HOOK = wcs
        WCS.__deepcopy__ = wcs
        yield
    finally:
        owner[1] = False
        if vars(WCS).get("__deepcopy__") is wcs:
            WCS.__deepcopy__ = _WCS_COPY
        _HOOK = None
        for cls in registrations:
            if _DISPATCH.get(cls) is frame:
                del _DISPATCH[cls]
        _ACTIVE.reset(token)
