"""Reversible global and image-stack clipping on the original Astropy class."""

import functools
import threading
import warnings
from contextvars import ContextVar
from types import BuiltinFunctionType

import astropy
import numpy as np
from astropy import units as u
from astropy.stats import nanfunctions, sigma_clipping
from astropy.units.quantity import QuantityInfo
from astropy.utils.exceptions import AstropyUserWarning

from . import _exposure, _native, _sigma_axis
from ._config import acceleration_enabled, record_dispatch
from ._table_scope import _canonical

_ACTIVE = None
_CONTEXT = ContextVar("rastropy_sigma_clip", default=None)
_CLASS = sigma_clipping.SigmaClip
_ORIGINAL = _CLASS._sigmaclip_noaxis
_CALL = _CLASS.__call__
_INIT = _CLASS.__init__
_BOUNDS = _CLASS._compute_bounds
_KERNEL = getattr(_native, "sigma_clip_state", None)
_KERNEL32 = getattr(_native, "sigma_clip_state_f32", None)
_QUANTITY = u.Quantity
_UNITS = (u.Unit, u.IrreducibleUnit, u.PrefixUnit, u.CompositeUnit)
_WARN = warnings.warn
_WARN_EXPLICIT = warnings.warn_explicit
_CENTERS = {"mean": np.nanmean, "median": np.nanmedian}
_SCALES = {"std": np.nanstd, "mad_std": nanfunctions.nanmadstd}
_FIELDS = frozenset(vars(_CLASS()))
_DEFAULT_ERRORS = {"invalid": "warn", "divide": "warn", "over": "warn", "under": "ignore"}


def _plain_info(value, depth=0):
    if depth > 8:
        return False
    if type(value) in (str, int, float, bool, type(None)):
        return True
    if type(value) in (list, tuple):
        return all(_plain_info(x, depth + 1) for x in value)
    if type(value) is dict:
        return all(type(k) is str and _plain_info(v, depth + 1) for k, v in value.items())
    return False


def _ordinary_quantity(data):
    fields = vars(data)
    if fields.keys() - {"_unit", "info"} or type(fields.get("_unit")) not in _UNITS:
        return False
    info = fields.get("info")
    if "info" not in fields:
        return True
    if type(info) is not QuantityInfo or type(info._attrs) is not dict:
        return False
    # Do not bypass user-defined deep copies, formatter callbacks or indices.
    for name, value in info._attrs.items():
        if name == "indices" and type(value) is list and not value:
            continue
        if name not in {"name", "format", "description", "meta"} or not _plain_info(value):
            return False
    return True


def _ignores_all_warnings():
    # Lightkurve places this exact filter first during remove_outliers.
    if (
        type(warnings.filters) is not list
        or not warnings.filters
        or type(_WARN) is not BuiltinFunctionType
        or warnings.warn is not _WARN
        or warnings.warn_explicit is not _WARN_EXPLICIT
        or type(_WARN_EXPLICIT) is not BuiltinFunctionType
        or sigma_clipping.warnings is not warnings
    ):
        return False
    first = warnings.filters[0]
    return (
        type(first) is tuple
        and len(first) == 5
        and type(first[0]) is str
        and first[0] == "ignore"
        and first[1] is None
        and first[2] is Warning
        and first[3] is None
        and type(first[4]) is int
        and first[4] == 0
    )


def _values(data):
    if (
        type(data) not in (np.ndarray, np.ma.MaskedArray, _QUANTITY)
        or data.dtype.kind != "f"
        or data.dtype.itemsize not in (4, 8)
        or data.dtype.metadata is not None
        or not 8 <= data.size <= 10_000_000
    ):
        return None
    if type(data) is _QUANTITY and not _ordinary_quantity(data):
        return None
    values = np.asarray(data).ravel()
    removed = False
    if type(data) is _QUANTITY and _ignores_all_warnings():
        good = np.isfinite(values)
        if not good.all():
            values = values[good]
            removed = True
    if type(data) is np.ma.MaskedArray:
        info = vars(data)
        if info.get("_baseclass") is not np.ndarray or info.get("_optinfo"):
            return None
        mask = info.get("_mask")
        if mask is not np.ma.nomask:
            if type(mask) is not np.ndarray or mask.dtype != np.bool_ or mask.shape != data.shape:
                return None
            values = values[~mask.ravel()]
    return np.require(values, dtype=data.dtype.type, requirements=["C", "A"]), removed


def _try_clip(args, kwargs):
    if (
        len(args) != 2
        or type(args[0]) is not _CLASS
        or kwargs.keys() != {"masked", "return_bounds", "copy"}
        or any(type(flag) is not bool for flag in kwargs.values())
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or _CLASS.__call__ is not _CALL
        or _CLASS._compute_bounds is not _BOUNDS
        or np.geterr() != _DEFAULT_ERRORS
        or np.getbufsize() != 8192
    ):
        return None
    clip, data = args
    fields = vars(clip)
    if fields.keys() != _FIELDS or fields["grow"] is not False:
        return None
    center, scale = clip.cenfunc, clip.stdfunc
    if (
        type(center) is not str
        or center not in _CENTERS
        or type(scale) is not str
        or scale not in _SCALES
        or clip._cenfunc_parsed is not _CENTERS[center]
        or clip._stdfunc_parsed is not _SCALES[scale]
        or type(clip._niterations) is not int
        or type(clip._min_value) not in (float, np.float64, np.float32, _QUANTITY)
        or type(clip._max_value) not in (float, np.float64, np.float32, _QUANTITY)
    ):
        return None
    if type(data) not in (np.ndarray, np.ma.MaskedArray, _QUANTITY):
        return None
    dtype = data.dtype.type
    kernel, name = (
        (_KERNEL32, "sigma_clip_state_f32")
        if dtype is np.float32
        else (_KERNEL, "sigma_clip_state")
    )
    if (
        type(kernel) is not BuiltinFunctionType
        or kernel.__self__ is not _native
        or kernel.__name__ != name
        or getattr(_native, name, None) is not kernel
    ):
        return None
    lo, hi, limit = clip.sigma_lower, clip.sigma_upper, clip.maxiters
    for threshold in (lo, hi):
        if type(threshold) not in (float, int, dtype) or not 1e-6 <= threshold <= 1e6:
            return None
    unlimited = type(limit) is float and limit == np.inf
    if not unlimited and (type(limit) is not int or not 1 <= limit <= 1000):
        return None
    prepared = _values(data)
    if prepared is None:
        return None
    values, removed = prepared
    state = kernel(
        values,
        lo,
        hi,
        1000 if unlimited else limit,
        center == "median",
        scale == "mad_std",
        not kwargs["masked"],
        not data.dtype.isnative,
    )
    if state is None or (unlimited and state[3] == 1000):
        return None
    accepted, low, high, count = state
    if removed:
        if not _ignores_all_warnings():
            return None
        # Reflect the reference module's warning registry update even for a
        # suppressed warning. Any observable warning uses the original call.
        _WARN_EXPLICIT(
            "Input data contains invalid values (NaNs or infs), which were automatically clipped.",
            AstropyUserWarning,
            _ORIGINAL.__code__.co_filename,
            400,
            module=sigma_clipping.__name__,
            registry=vars(sigma_clipping).setdefault("__warningregistry__", {}),
        )
    low, high = dtype(low), dtype(high)
    if type(data) is _QUANTITY:
        low = data._new_view(low, propagate_info=False)
        high = data._new_view(high, propagate_info=False)
    # Publish state before materialization, even if mask assignment fails.
    clip._min_value, clip._max_value = low, high
    clip._niterations = count
    return (accepted,)


def _output(clip, data, accepted, *, masked, return_bounds, copy):
    # Adapted from Astropy 7.2.4 SigmaClip._sigmaclip_noaxis (see LICENSE).
    # A later bound can widen. Only compact output uses intersection history.
    if masked:
        result = np.ma.masked_invalid(data, copy=copy)
        with np.errstate(invalid="ignore"):
            result.mask |= np.logical_or(data < clip._min_value, data > clip._max_value)
    else:
        result = accepted.astype(data.dtype, copy=True)
        if type(data) is _QUANTITY:
            result = data._new_view(result)
    if return_bounds:
        return result, clip._min_value, clip._max_value
    return result


def direct_clip(data, sigma, lower, upper, limit, center, scale, *, masked, return_bounds, copy):
    """Stateless public-function route. Never install a descriptor here."""
    if (
        _CLASS is not sigma_clipping.SigmaClip
        or _CLASS._sigmaclip_noaxis is not _ORIGINAL
        or _CLASS.__init__ is not _INIT
        or type(center) is not str
        or center not in _CENTERS
        or type(scale) is not str
        or scale not in _SCALES
        or (limit is not None and type(limit) is not int)
        or any(
            type(v) not in (int, float, np.float32, np.float64, type(None))
            for v in (sigma, lower, upper)
        )
    ):
        return None
    clip = _CLASS(
        sigma=sigma,
        sigma_lower=lower,
        sigma_upper=upper,
        maxiters=limit,
        cenfunc=center,
        stdfunc=scale,
    )
    options = dict(masked=masked, return_bounds=return_bounds, copy=copy)
    answer = _try_clip((clip, data), options)
    if answer is None:
        return None
    return _output(clip, data, *answer, **options)


class _SigmaScope:
    def __init__(self, *, ccdproc=False, lacosmic=False, fused_lacosmic=False):
        self._lacosmic = lacosmic
        self._fused_lacosmic = fused_lacosmic
        self.detectors = self.detector_iterations = 0
        self._ccdproc = ccdproc
        self.used = self.restored = False
        self.accepted = self.declined = 0
        self.stacks = 0
        self.reductions = self.combinations = 0
        self.fused = 0
        self.separable_medians = 0
        self.spatial_medians = 0
        self.deviations = 0
        self.palette_medians = 0
        self.resolved_windows = 0

    def _active(self):
        return (
            _ACTIVE is self
            and _CONTEXT.get() is self
            and threading.current_thread() is threading.main_thread()
            and acceleration_enabled()
        )

    def _reducer_binding(self, cls, name, original, implementation):
        stats = cls is _exposure.STATS
        prefix = "stats.SigmaClippedStats." if stats else "ccdproc.Combiner."

        @functools.wraps(original)
        def wrapper(*args, **kwargs):
            if (
                _ACTIVE is self
                and _CONTEXT.get() is self
                and threading.current_thread() is threading.main_thread()
                and vars(cls).get(name) is wrapper
                and acceleration_enabled()
            ):
                output = implementation(name, args, kwargs)
                if output is not None:
                    if stats:
                        self.reductions += 1
                    else:
                        self.combinations += 1
                    record_dispatch(prefix + name, "rust", "exposure reduction")
                    return output
            return original(*args, **kwargs)

        return cls, name, wrapper, original

    def _stack_wrapper(self, original, fast):
        @functools.wraps(original)
        def wrapper(*args, **kwargs):
            if (
                _ACTIVE is self
                and _CONTEXT.get() is self
                and threading.current_thread() is threading.main_thread()
                and getattr(_CLASS, original.__name__) is wrapper
                and acceleration_enabled()
            ):
                result = _sigma_axis.try_stack(args, kwargs, fast)
                if result is not None:
                    self.stacks += 1
                    reason = "stack" if fast else "stack callbacks"
                    record_dispatch("stats.SigmaClip", "rust", reason)
                    return result
            return original(*args, **kwargs)

        return wrapper

    def __enter__(self):
        global _ACTIVE
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError("sigma clipping requires main-thread entry")
        if self.used or _ACTIVE is not None:
            raise RuntimeError("nested or reused sigma clipping scope")
        if (
            sigma_clipping.SigmaClip is not _CLASS
            or _CLASS._sigmaclip_noaxis is not _ORIGINAL
            or _CLASS._sigmaclip_fast is not _sigma_axis.FAST
            or _CLASS._sigmaclip_withaxis is not _sigma_axis.AXIS
            or _CLASS.__call__ is not _CALL
            or _CLASS._compute_bounds is not _BOUNDS
        ):
            raise RuntimeError("Astropy SigmaClip binding has changed")
        sources = {}
        for function in (_ORIGINAL, _CALL, _BOUNDS, _sigma_axis.FAST, _sigma_axis.AXIS):
            _canonical(function, sources)
            if function.__globals__ is not vars(sigma_clipping):
                raise RuntimeError("unexpected SigmaClip helper")

        @functools.wraps(_ORIGINAL)
        def wrapper(*args, **kwargs):
            if (
                _ACTIVE is not self
                or _CONTEXT.get() is not self
                or threading.current_thread() is not threading.main_thread()
                or _CLASS._sigmaclip_noaxis is not wrapper
            ):
                return _ORIGINAL(*args, **kwargs)
            answer = _try_clip(args, kwargs) if acceleration_enabled() else None
            if answer is None:
                self.declined += 1
                record_dispatch("stats.SigmaClip", "astropy", "reference global clipping")
                return _ORIGINAL(*args, **kwargs)
            self.accepted += 1
            record_dispatch("stats.SigmaClip", "rust", "global clipping")
            return _output(*args, *answer, **kwargs)

        reducers = list(_exposure.stats_methods(sources))
        whole = ()
        if self._ccdproc:
            from . import _ccd_median

            whole = _ccd_median.bindings(self, self._active)
            methods = list(_exposure.ccd_methods())
            if methods:
                from . import _ccd_stack

                whole += _ccd_stack.bindings(self, self._active)
                reducers.extend(methods)
        self._bindings = (
            (_CLASS, "_sigmaclip_noaxis", wrapper, _ORIGINAL),
            (
                _CLASS,
                "_sigmaclip_fast",
                self._stack_wrapper(_sigma_axis.FAST, True),
                _sigma_axis.FAST,
            ),
            (
                _CLASS,
                "_sigmaclip_withaxis",
                self._stack_wrapper(_sigma_axis.AXIS, False),
                _sigma_axis.AXIS,
            ),
            *(self._reducer_binding(*item) for item in reducers),
            *whole,
        )
        self._token = _CONTEXT.set(self)
        _ACTIVE = self
        self.used = True
        for cls, name, new, _ in self._bindings:
            setattr(cls, name, new)
        return self

    def __exit__(self, exc_type, exc, traceback):
        global _ACTIVE
        if _ACTIVE is not self or threading.current_thread() is not threading.main_thread():
            raise RuntimeError("sigma clipping scope owner mismatch")
        _CONTEXT.reset(self._token)
        _ACTIVE = None
        replaced = False
        for cls, name, wrapper, original in self._bindings:
            if vars(cls).get(name) is wrapper:
                setattr(cls, name, original)
            else:
                replaced = True
        if replaced:
            raise RuntimeError("refusing to overwrite a replacement SigmaClip binding")
        self.restored = True
