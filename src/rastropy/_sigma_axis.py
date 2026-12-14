"""Leading-axis clipping of short exposure stacks on the original Astropy objects."""

from types import BuiltinFunctionType

import astropy
import numpy as np
from astropy.stats import sigma_clipping as _ref

from . import _native

CLASS = _ref.SigmaClip
FAST = CLASS._sigmaclip_fast
AXIS = CLASS._sigmaclip_withaxis
_INIT = CLASS.__init__
_CALL = CLASS.__call__
_BOUNDS = CLASS._compute_bounds
_GUFUNC = _ref._sigma_clip_fast
_STACK = getattr(_native, "sigma_clip_stack", None)
_MA_PAIR = (np.ma.mean, np.ma.std)
_MA_CODES = tuple(f.__code__ for f in _MA_PAIR)
_ARRAY_PAIRS = ((np.mean, np.std), (np.nanmean, np.nanstd))
_FIELDS = frozenset(vars(CLASS()))
_ERRORS = {"invalid": "warn", "divide": "warn", "over": "warn", "under": "ignore"}


def _kind(center, scale):
    if type(center) is str and type(scale) is str:
        return "named" if center == "mean" and scale == "std" else None
    if center is _MA_PAIR[0] and scale is _MA_PAIR[1]:
        if (
            center is np.ma.mean
            and scale is np.ma.std
            and center.__code__ is _MA_CODES[0]
            and scale.__code__ is _MA_CODES[1]
        ):
            return "masked"
    for (c, s), names in zip(_ARRAY_PAIRS, (("mean", "std"), ("nanmean", "nanstd"))):
        if center is c is getattr(np, names[0]) and scale is s is getattr(np, names[1]):
            return "array"
    return None


def _masked_bound(values):
    # Arithmetic on the two MaskedArray statistics creates an explicit,
    # unshared all-False mask, even though the input is a plain ndarray.
    return np.ma.MaskedArray(values, mask=False, copy=False).unshare_mask()


def _output(clip, data, options, kind, mask, low, high):
    # Adapted from the two SigmaClip output branches in Astropy 7.2.4.
    copy = options["copy"]
    if kind == "named":
        # The compiled path never publishes its bounds on the instance.
        if options["masked"]:
            result = np.ma.array(data, mask=mask, copy=copy)
        else:
            result = data.copy() if copy else data
            result[mask] = np.nan
    else:
        # The callable path has a leading singleton and updates object state.
        if kind == "masked":
            low, high = _masked_bound(low), _masked_bound(high)
        shape = (1, *data.shape[1:])
        low, high = low.reshape(shape), high.reshape(shape)
        clip._min_value, clip._max_value, clip._niterations = low, high, 1
        if not options["masked"]:
            result = data.copy()
            result[mask] = np.nan
        elif copy:
            result = np.ma.MaskedArray(data, mask, copy=True)
        else:
            result = np.ma.masked_where(mask, np.ma.masked_invalid(data, copy=False), copy=False)
    return (result, low, high) if options["return_bounds"] else result


def try_stack(args, options, fast):
    if (
        len(args) != 2
        or type(args[0]) is not CLASS
        or type(args[1]) is not np.ndarray
        or options.keys() != {"axis", "masked", "return_bounds", "copy"}
        or type(options["axis"]) is not int
        or options["axis"] not in (0, -args[1].ndim)
        or any(type(options[k]) is not bool for k in ("masked", "return_bounds", "copy"))
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or CLASS is not _ref.SigmaClip
        or CLASS.__call__ is not _CALL
        or CLASS._compute_bounds is not _BOUNDS
        or _ref._sigma_clip_fast is not _GUFUNC
        or type(_STACK) is not BuiltinFunctionType
        or _STACK.__self__ is not _native
        or _STACK.__name__ != "sigma_clip_stack"
        or getattr(_native, "sigma_clip_stack", None) is not _STACK
    ):
        return None
    clip, data = args
    if (
        vars(clip).keys() != _FIELDS
        or clip.grow is not False
        or not 2 <= data.ndim <= 4
        or not 2 <= data.shape[0] <= 64
        or not 4096 <= data.size <= 67_108_864
        or data.size // data.shape[0] < 1024
        or data.dtype.type not in ((np.float64, np.float32) if fast else (np.float64,))
        or data.dtype.metadata is not None
        or not data.dtype.isnative
        or not data.flags.c_contiguous
        or not data.flags.aligned
        or np.geterr() != _ERRORS
        or np.getbufsize() != 8192
    ):
        return None
    kind = _kind(clip.cenfunc, clip.stdfunc)
    if kind is None or (kind == "named") != fast:
        return None
    limit = clip.maxiters
    if fast:
        if type(limit) is float and limit == np.inf:
            # Each changing pass removes at least one sample.
            limit = data.shape[0] + 1
        if type(limit) is not int or not 1 <= limit <= 1000:
            return None
    elif (
        type(limit) is not int
        or limit != 1
        or clip._cenfunc_parsed is not clip.cenfunc
        or clip._stdfunc_parsed is not clip.stdfunc
        or type(clip._niterations) is not int
        or any(
            type(x) not in (float, np.float64, np.ndarray, np.ma.MaskedArray)
            for x in (clip._min_value, clip._max_value)
        )
    ):
        return None
    lower, upper = clip.sigma_lower, clip.sigma_upper
    if any(type(v) not in (int, float, np.float64) or not 1e-6 <= v <= 1e6 for v in (lower, upper)):
        return None
    answer = _STACK(data, lower, upper, limit)
    return None if answer is None else _output(clip, data, options, kind, *answer)


def direct_stack(data, sigma, lower, upper, limit, center, scale, **options):
    """Direct function call without installing any method wrappers."""
    if (
        CLASS is not _ref.SigmaClip
        or CLASS.__init__ is not _INIT
        or CLASS._sigmaclip_fast is not FAST
        or CLASS._sigmaclip_withaxis is not AXIS
        or type(data) is not np.ndarray
        or type(options.get("axis")) is not int
        or (limit is not None and type(limit) is not int)
        or any(type(v) not in (int, float, np.float64, type(None)) for v in (sigma, lower, upper))
    ):
        return None
    kind = _kind(center, scale)
    if kind is None:
        return None
    clip = CLASS(
        sigma=sigma,
        sigma_lower=lower,
        sigma_upper=upper,
        maxiters=limit,
        cenfunc=center,
        stdfunc=scale,
    )
    return try_stack((clip, data), options, kind == "named")
