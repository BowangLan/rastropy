"""Exact reuse of original WCSLIB calculations on repeated two-axis grids."""

import threading
from contextvars import ContextVar
from functools import wraps

import astropy
import numpy as np
from astropy.wcs import WCS, Wcsprm

from .. import _native
from .._config import acceleration_enabled, record_dispatch
from .._table_scope import _canonical
from . import (
    _DEFAULT_ERR,
    _WCS_GET_CDELT,
    _WCS_SET,
    _WCS_TO_HEADER,
    _serialization_is_state_safe,
    _serialized_model_has_no_distortion,
)

_CONTEXT = ContextVar("rastropy_wcs_reuse", default=None)
_PIXEL = "_all_pix2world"
_WORLD = "_all_world2pix"
_ORIGINAL = {_PIXEL: WCS._all_pix2world, _WORLD: WCS._all_world2pix}
_FP = _native.short_stack_fp_supported
_CACHE = _native.WcsGridCache
_CONTROLS = dict(tolerance=1e-4, maxiter=20, adaptive=False, detect_divergence=True, quiet=False)
_TYPES = (["RA---TAN", "DEC--TAN"], ["RA---SIN", "DEC--SIN"])
_HELPERS = ("wcs_world2pix", "_array_converter", "has_distortion", "preserve_units")


def _methods():
    sources = {}
    checks = {}
    try:
        for name in (*_HELPERS, _WORLD):
            value = getattr(WCS, name)
            _canonical(value, sources)
            fn = value.fget if type(value) is property else value
            checks[name] = value, fn, fn.__code__, fn.__defaults__
    except (AttributeError, OSError, RuntimeError):
        return None
    return checks


_METHODS = _methods()


def _model(w, inverse, origin):
    p = w.wcs
    if (
        type(p) is not Wcsprm
        or type(vars(w).get("naxis")) is not int
        or w.naxis != 2
        or p.naxis != 2
        or vars(w).get("_preserve_units") is not False
        or list(p.ctype) not in _TYPES
        or w.sip is not None
        or w.cpdis1 is not None
        or w.cpdis2 is not None
        or w.det2im1 is not None
        or w.det2im2 is not None
    ):
        return None
    return _parameters(p, inverse, origin)


def _parameters(p, inverse, origin):
    """Exact model of the low-level WCS, also used to check worker copies."""

    # Same checksum-aware C initialization as the two original transforms.
    # In-place edits through Wcsprm array views must be visible before keying.
    # Invalid WCS errors from this call propagate directly.
    _WCS_SET(p)
    try:
        if (
            p.lng != 0
            or p.lat != 1
            or p._unit_scaling is not None
            or list(map(str, p.cunit)) != ["deg", "deg"]
            or p.get_pv()
            or p.get_ps()
            or p.tab
            or p.wtb
            or not _serialization_is_state_safe(p)
        ):
            return None
        cel = p.cel
        prj = cel.prj
        if (
            cel.offset
            or cel.phi0 != 0
            or cel.theta0 != 90
            or prj.code != p.ctype[0][5:]
            or prj.bounds != 7
            or not prj.simplezen
            or p.lonpole != 180
        ):
            return None
        # DSS / WAT distortions can appear as plain TAN with empty PV lists.
        header = _WCS_TO_HEADER(p, relax=True)
        if not _serialized_model_has_no_distortion(header):
            return None
        # FITS decimal serialization alone cannot distinguish adjacent doubles.
        # Append the fixed-width numerical fields, including derived projection
        # coefficients and the alternate linear conventions.
        flags = bytes(
            (inverse, origin, p.has_cd(), p.has_pc(), p.has_crota(), cel.isolat, cel.latpreq)
        )
        state = (
            p.crpix,
            p.crval,
            _WCS_GET_CDELT(p),
            p.get_pc().ravel(),
            [p.latpole, p.lonpole, cel.phi0, cel.theta0],
            cel.ref,
            cel.euler,
            [prj.r0, prj.phi0, prj.theta0, prj.x0, prj.y0],
            prj.w,
        )
        if p.has_cd():
            state += (p.cd.ravel(),)
        if p.has_crota():
            state += (p.crota,)
        values = np.concatenate(state)
        if not np.isfinite(values).all():
            return None
        return flags + values.tobytes() + prj.pv.tobytes() + header.encode("ascii")
    except (AttributeError, TypeError, ValueError, RuntimeError, OverflowError):
        return None


def _admit(args, kw, inverse):
    if len(args) != 3 or type(args[0]) is not WCS:
        return False
    w, x, origin = args
    if (
        type(x) is not np.ndarray
        or x.ndim != 2
        or x.shape[1] != 2
        or not 8192 <= len(x) <= 16_777_216
        or x.dtype != np.float64
        or x.dtype.metadata is not None
        or not (x.flags.c_contiguous and x.flags.aligned and x.flags.writeable)
        or type(origin) is not int
        or origin not in (0, 1)
    ):
        return False
    if inverse:
        if kw.keys() != _CONTROLS.keys() or any(
            type(kw[k]) is not type(v) or kw[k] != v for k, v in _CONTROLS.items()
        ):
            return False
    elif kw:
        return False
    return (
        not vars(w).keys() & {*_HELPERS, _PIXEL, _WORLD}
        and all(
            (name == _WORLD or getattr(WCS, name) is value)
            and fn.__code__ is code
            and fn.__defaults__ is defaults
            for name, (value, fn, code, defaults) in _METHODS.items()
        )
        and _native.short_stack_fp_supported is _FP
        and _FP()
        and np.geterr() == _DEFAULT_ERR
    )


class GridScope:
    def __init__(self, max_bytes, max_entries):
        if type(max_bytes) is not int or not 0 <= max_bytes <= 2**30:
            raise ValueError("max_bytes must be an integer from 0 through 2**30")
        if type(max_entries) is not int or not 1 <= max_entries <= 256:
            raise ValueError("max_entries must be an integer from 1 through 256")
        self._cache = _CACHE(max_bytes, max_entries)
        self.active = self.restored = self.used = False
        self.hits = self.misses = self.stores = self.fallbacks = self.peak_bytes = 0

    @property
    def retained_bytes(self):
        return self._cache.stats()[1]

    @property
    def evictions(self):
        return self._cache.stats()[2]

    def _binding(self, name):
        original = _ORIGINAL[name]
        inverse = name == _WORLD

        @wraps(original)
        def transform(*args, **kw):
            if (
                self.active
                and _CONTEXT.get() is self
                and threading.current_thread() is threading.main_thread()
                and acceleration_enabled()
                and astropy.__version__ == "7.2.4"
                and np.__version__ == "2.5.5"
                and all(vars(WCS).get(k) is v for k, v in self._slots.items())
                and _admit(args, kw, inverse)
            ):
                w, x, origin = args
                key = _model(w, inverse, origin)
                if key is not None:
                    offset = not inverse and origin == 0
                    allowed, result = self._cache.lookup(key, offset, x)
                    if result is not None:
                        self.hits += 1
                        record_dispatch("wcs." + name[1:], "rust", "repeated grid")
                        return result
                    if allowed:
                        self.misses += 1
                        result = original(*args, **kw)
                        if self._cache.store(key, offset, x, result):
                            self.stores += 1
                            self.peak_bytes = max(self.peak_bytes, self.retained_bytes)
                        return result
            self.fallbacks += 1
            return original(*args, **kw)

        return transform

    def __enter__(self):
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("WCS reuse requires main-thread entry")
        if (
            self.used
            or _METHODS is None
            or _PIXEL in vars(WCS)
            or any(getattr(WCS, name) is not fn for name, fn in _ORIGINAL.items())
        ):
            raise RuntimeError("WCS reuse already in use or noncanonical")
        self.used = True
        self._slots = {k: self._binding(k) for k in _ORIGINAL}
        self._token = _CONTEXT.set(self)
        try:
            for name, wrapper in self._slots.items():
                setattr(WCS, name, wrapper)
            self.active = True
        except BaseException:
            self._restore()
            raise
        return self

    def _restore(self):
        _CONTEXT.reset(self._token)
        del self._token
        self.active = False
        self._cache.clear()
        self.restored = True
        for name, wrapper in self._slots.items():
            if vars(WCS).get(name) is not wrapper:
                self.restored = False
            elif name == _PIXEL:
                delattr(WCS, name)
            else:
                setattr(WCS, name, _ORIGINAL[name])

    def __exit__(self, kind, value, tb):
        if not self.active or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("Inactive or foreign WCS scope")
        self._restore()
        if not self.restored and kind is None:
            raise RuntimeError("WCS transform replaced during scope")
        return False
