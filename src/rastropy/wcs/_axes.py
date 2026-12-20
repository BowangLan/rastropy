"""Celestial WCS selection and projection-plane pixel scales."""

import os
import threading
import uuid
import warnings
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from types import BuiltinFunctionType

import numpy as np
from astropy.wcs import (
    WCS,
    WCSSUB_CELESTIAL,
    FITSFixedWarning,
    InconsistentAxisTypesError,
    Wcsprm,
)
from astropy.wcs import utils as _utils
from astropy.wcs import wcs as _source

from rastropy import _frame_copy as bridge
from rastropy import _native, _wcs_components
from rastropy._config import acceleration_enabled, record_dispatch

from . import _DEFAULT_ERR
from . import WCS as _Local

_OWNER = ContextVar("rastropy_wcs_axes", default=None)
_COMPONENTS = getattr(_native, "wcs_celestial_components", None)
_NORMS = getattr(_native, "wcs_pixel_scales", None)
_CELESTIAL = WCS.celestial
_SUB = WCS.sub
_COPY = WCS.deepcopy
_LOCAL_COPY = _Local.__deepcopy__
_SHAPE = WCS.pixel_shape
_BOUNDS = WCS.pixel_bounds
_BASE = _source.WCSBase
_FIELDS = ("wcs", "sip", "cpdis1", "cpdis2", "det2im1", "det2im2")
_UUID = uuid.uuid4
_RANDOM = os.urandom
_CATCH, _FILTER = warnings.catch_warnings, warnings.simplefilter
_SCALES = _utils.proj_plane_pixel_scales
_MATRIX = WCS.pixel_scale_matrix
_DIAG, _DOT, _SQRT = np.diag, np.dot, np.sqrt
_SUPPORTED = (
    bridge._SUPPORTED
    and _source.WCSLIB_VERSION == "8.4"
    and type(_COMPONENTS) is BuiltinFunctionType
    and type(_NORMS) is BuiltinFunctionType
    and getattr(_SUB, "__module__", None) == _source.__name__
    and getattr(_COPY, "__module__", None) == _source.__name__
    and type(_CELESTIAL) is property
    and getattr(_CELESTIAL.fget, "__module__", None) == _source.__name__
    and type(_MATRIX) is property
    and getattr(_MATRIX.fget, "__module__", None) == _source.__name__
    and getattr(_SCALES, "__module__", None) == _utils.__name__
)
_NUMERIC = _SUPPORTED and np.__version__ == "2.5.5"


def _ordinary(w, cls):
    return (
        _SUPPORTED
        and type(w) is cls
        and _native.wcs_celestial_components is _COMPONENTS
        and cls.sub is _SUB
        and cls.deepcopy is _COPY
        and WCS.__deepcopy__ is bridge._WCS_COPY
        and (cls is WCS or cls.__deepcopy__ is _LOCAL_COPY)
        and cls.pixel_shape is _SHAPE
        and cls.pixel_bounds is _BOUNDS
        and all(getattr(cls, name) is getattr(_BASE, name) for name in _FIELDS)
        and _source.WCSSUB_CELESTIAL is WCSSUB_CELESTIAL
        and _source.uuid is uuid
        and uuid.uuid4 is _UUID
        and os.urandom is _RANDOM
        and warnings.catch_warnings is _CATCH
        and warnings.simplefilter is _FILTER
        and cls not in bridge._DISPATCH
        and Wcsprm not in bridge._DISPATCH
        and bridge._DISPATCH.get(bool) is bridge._ATOMIC
        and bridge._DISPATCH.get(int) is bridge._ATOMIC
        and bridge._ordinary_wcs(w, cls)
    )


def _blank_warning_context():
    # The temporary constructor enters this context before copying the
    # Wcsprm. Preserve its effect on Python's per-module warning registries.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FITSFixedWarning)


class _CachedSource:
    """Supply only the copy step of Astropy 7.2.4 WCS.sub on a primed WCS.

    WCS.sub reads names, shape and bounds from the source after the copy.
    It operates on the real WCS returned by deepcopy. No class or global
    copier changes are needed for this single call.
    """

    __slots__ = ("source",)

    def __init__(self, w):
        self.source = w

    def __getattr__(self, name):
        return getattr(self.source, name)

    def deepcopy(self):
        return bridge.copy_wcs(
            self.source, {}, type(self.source), components=_wcs_components.axis_components
        )


def _celestial(w, cls):
    if _ordinary(w, cls):
        state = vars(w)
        if (
            type(state) is dict
            and len(state) == 6
            and all(type(key) is str for key in state)
            and tuple(state) == (*bridge._DEFAULTS, bridge._CACHE)
            and type(state[bridge._CACHE]) is tuple
            and type(state["naxis"]) is int
        ):
            record_dispatch("wcs.WCS.celestial", "python", "WCS.sub with cached components")
            return _SUB(_CachedSource(w), [WCSSUB_CELESTIAL])
        try:
            parts = _COMPONENTS(state, w.wcs, WCSSUB_CELESTIAL)
        except Exception:
            _blank_warning_context()
            raise
        if parts is not None:
            state, prm = parts
            _blank_warning_context()
            out = bridge._WCS_NEW(cls)
            bridge._BASE_INIT(out, None, (None, None), prm, (None, None))
            vars(out).update(state)
            record_dispatch("wcs.WCS.celestial", "rust", "axis metadata")
            return out
    record_dispatch("wcs.WCS.celestial", "astropy", "outside fast domain")
    return _CELESTIAL.fget(w)


def local_celestial(w, cls):
    current = WCS.celestial
    if current is _CELESTIAL and _SUPPORTED:
        return _celestial(w, cls)
    return current.__get__(w, cls) if hasattr(current, "__get__") else current


def _inconsistent_matrix(prm):
    # WCS.pixel_scale_matrix accepts certain incomplete axis pairs. Continue
    # from its exception handler without retrying a stateful WCSLIB setter.
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore", "cdelt will be ignored since cd is present", RuntimeWarning
            )
            d = np.dot(prm.cd, np.diag(prm.cdelt))
    except AttributeError:
        d = np.diag(prm.cdelt)
    try:
        pc = prm.pc
    except AttributeError:
        pc = 1
    return np.dot(d, pc)


def _scales(w):
    cls = type(w)
    if (
        _NUMERIC
        and (cls is WCS or cls is _Local)
        and acceleration_enabled()
        and cls.pixel_scale_matrix is _MATRIX
        and cls.__getattribute__ is object.__getattribute__
        and cls.wcs is _BASE.wcs
        and type(w.wcs) is Wcsprm
        and 2 <= w.wcs.naxis <= 4
        and _native.wcs_pixel_scales is _NORMS
        and _source.np is np
        and _utils.np is np
        and np.diag is _DIAG
        and np.dot is _DOT
        and np.sqrt is _SQRT
        and np.geterr() == _DEFAULT_ERR
        and np.geterrcall() is None
    ):
        prm = w.wcs
        try:
            cdelt = prm.get_cdelt()
            pc = prm.get_pc()
        except InconsistentAxisTypesError:
            matrix = _inconsistent_matrix(prm)
        else:
            result = _NORMS(cdelt, pc)
            if result is not None:
                record_dispatch("wcs.proj_plane_pixel_scales", "rust", "column norms")
                return result
            matrix = np.dot(np.diag(cdelt), pc)
        record_dispatch("wcs.proj_plane_pixel_scales", "numpy", "reference arithmetic")
        return np.sqrt((matrix**2).sum(axis=0, dtype=float))
    record_dispatch("wcs.proj_plane_pixel_scales", "astropy", "outside fast domain")
    return _SCALES(w)


@wraps(_SCALES, assigned=("__name__", "__qualname__", "__doc__", "__annotations__"))
def proj_plane_pixel_scales(wcs):
    current = _utils.proj_plane_pixel_scales
    if current is _SCALES:
        return _scales(wcs)
    return current(wcs)


@contextmanager
def scope():
    """Install two reversible bindings in the main thread's owning context."""
    thread = threading.current_thread()
    if (
        thread is not threading.main_thread()
        or not _SUPPORTED
        or not acceleration_enabled()
        or _OWNER.get() is not None
        or vars(WCS).get("celestial") is not _CELESTIAL
        or _utils.proj_plane_pixel_scales is not _SCALES
    ):
        yield
        return

    def active():
        return (
            _OWNER.get() is scales
            and threading.current_thread() is thread
            and vars(WCS).get("celestial") is celestial
            and _utils.proj_plane_pixel_scales is scales
        )

    @property
    @wraps(_CELESTIAL.fget)
    def celestial(self):
        if active():
            return _celestial(self, WCS)
        return _CELESTIAL.fget(self)

    @wraps(_SCALES)
    def scales(wcs):
        if active():
            return _scales(wcs)
        return _SCALES(wcs)

    token = _OWNER.set(scales)
    try:
        WCS.celestial = celestial
        _utils.proj_plane_pixel_scales = scales
        yield
    finally:
        if _utils.proj_plane_pixel_scales is scales:
            _utils.proj_plane_pixel_scales = _SCALES
        if vars(WCS).get("celestial") is celestial:
            WCS.celestial = _CELESTIAL
        _OWNER.reset(token)
