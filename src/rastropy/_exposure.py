"""Shared leading-axis statistics for Astropy and optionally CCDProc."""

from hashlib import sha256
from pathlib import Path
from types import BuiltinFunctionType, FunctionType

import astropy
import numpy as np
from astropy.nddata import CCDData, StdDevUncertainty
from astropy.stats import sigma_clipping as _ref

from . import _native, _sigma_axis
from ._config import record_dispatch
from ._table_scope import _canonical, _source_descriptors

_KERNEL = getattr(_native, "exposure_reduce", None)
_FUSED = getattr(_native, "fused_exposures", None)
STATS = _ref.SigmaClippedStats
_METHODS = {name: vars(STATS)[name] for name in ("mean", "median", "sum", "var", "std")}
_INIT = STATS.__init__
_REDUCERS = {name: getattr(np, "nan" + name) for name in _METHODS}
_COMBINER_SHA = "64096f6e8d749eef22efcad34c865c9e3927dfa51e5c9cbf87968ea0296aef3a"


def _runtime():
    return (
        astropy.__version__ == "7.2.4"
        and np.__version__ == "2.5.5"
        and np.getbufsize() == 8192
        and np.geterr() == _sigma_axis._ERRORS
    )


def _can_fuse():
    clip = _sigma_axis.CLASS
    return (
        type(_FUSED) is BuiltinFunctionType
        and _FUSED.__self__ is _native
        and _FUSED.__name__ == "fused_exposures"
        and getattr(_native, "fused_exposures", None) is _FUSED
        and _ref.SigmaClip is clip
        and clip.__init__ is _sigma_axis._INIT
        and clip.__call__ is _sigma_axis._CALL
        and clip._compute_bounds is _sigma_axis._BOUNDS
        and _ref._sigma_clip_fast is _sigma_axis._GUFUNC
    )


def _eligible(data, axis, ddof):
    return (
        type(axis) is int
        and type(data) is np.ndarray
        and axis in (0, -data.ndim)
        and 2 <= data.ndim <= 4
        and 2 <= data.shape[0] <= 64
        and 4096 <= data.size <= 67_108_864
        and data.size // data.shape[0] >= 1024
        and data.dtype.type is np.float64
        and data.dtype.metadata is None
        and data.dtype.isnative
        and data.flags.c_contiguous
        and data.flags.aligned
        and type(ddof) is int
        and 0 <= ddof < data.shape[0]
        and _runtime()
        and type(_KERNEL) is BuiltinFunctionType
        and _KERNEL.__self__ is _native
        and _KERNEL.__name__ == "exposure_reduce"
        and getattr(_native, "exposure_reduce", None) is _KERNEL
    )


def _reducers_unchanged():
    return all(
        getattr(_ref, "nan" + name, None) is getattr(np, "nan" + name, None) is f
        for name, f in _REDUCERS.items()
    )


def summary(data, sigma, lower, upper, limit, center, scale, ddof, axis):
    """Fused final statistics for the local sigma_clipped_stats function."""
    if (
        not _eligible(data, axis, ddof)
        or type(center) is not str
        or center not in ("mean", "median")
        or type(scale) is not str
        or scale not in ("std", "mad_std")
        or (limit is not None and (type(limit) is not int or not 1 <= limit <= 1000))
        or any(type(v) not in (int, float, np.float64, type(None)) for v in (sigma, lower, upper))
        or not _reducers_unchanged()
        or _ref.SigmaClippedStats is not STATS
        or STATS.__init__ is not _INIT
        or any(vars(STATS).get(k) is not v for k, v in _METHODS.items())
    ):
        return None
    lo, hi = lower or sigma, upper or sigma
    if (
        _can_fuse()
        and _ref.SigmaClip._sigmaclip_fast is _sigma_axis.FAST
        and _ref.SigmaClip._sigmaclip_withaxis is _sigma_axis.AXIS
        and all(v is not None and 1e-6 <= v <= 1e6 for v in (lo, hi))
    ):
        options = (center, scale, lo, hi, limit if limit is not None else len(data) + 1)
        planes = _FUSED(list(data), [], "stats", ddof, options)
        if planes is not None:
            record_dispatch("stats.sigma_clipped_stats", "rust", "stack summary")
            return planes[0], planes[1].view(), planes[2]
    kept = _sigma_axis.direct_stack(
        data,
        sigma,
        lower,
        upper,
        limit,
        center,
        scale,
        axis=axis,
        masked=False,
        copy=True,
        return_bounds=False,
    )
    if kept is None:
        # Preserve the original clipping, including the default median center
        # and any nonfinite input warnings. Never repeat a warning-producing call.
        kept = STATS(
            data,
            sigma=sigma,
            sigma_lower=lower,
            sigma_upper=upper,
            maxiters=limit,
            cenfunc=center,
            stdfunc=scale,
            axis=axis,
        ).data
    planes = _KERNEL(kept, "stats", ddof) if _eligible(kept, axis, ddof) else None
    if planes is None:
        record_dispatch("stats.sigma_clipped_stats", "astropy", "stack summary fallback")
        return (
            _ref.nanmean(kept, axis=axis),
            _ref.nanmedian(kept, axis=axis),
            _ref.nanstd(kept, axis=axis, ddof=ddof),
        )
    record_dispatch("stats.sigma_clipped_stats", "rust", "stack summary")
    # NumPy nanmedian returns a view on a fresh array for short stacks.
    return planes[0], planes[1].view(), planes[2]


def _stat(name, args, kwargs):
    if not args or type(args[0]) is not STATS or not _reducers_unchanged():
        return None
    if name in ("var", "std"):
        if len(args) == 2 and not kwargs:
            ddof = args[1]
        elif len(args) == 1 and kwargs.keys() <= {"ddof"}:
            ddof = kwargs.get("ddof", 0)
        else:
            return None
    elif len(args) == 1 and not kwargs:
        ddof = 0
    else:
        return None
    fields = vars(args[0])
    data = fields.get("data")
    if not _eligible(data, fields.get("axis"), ddof):
        return None
    planes = _KERNEL(data, name, ddof)
    if planes is None:
        return None
    return planes[0].view() if name == "median" else planes[0]


def stats_methods(sources):
    if _ref.SigmaClippedStats is not STATS or not _reducers_unchanged():
        return
    for name, original in _METHODS.items():
        if vars(STATS).get(name) is original:
            _canonical(original, sources)
            yield STATS, name, original, _stat


def _combine(obj, mode):
    fields = vars(obj)
    if (
        fields.keys() != {"data_arr", "ccd_list", "unit", "_dtype", "_scaling", "_weights"}
        or fields["_scaling"] is not None
        or fields["_weights"] is not None
        or not (fields["_dtype"] is np.float64 or fields["_dtype"] is np.dtype("float64"))
    ):
        return None
    stack = fields["data_arr"]
    if (
        type(stack) is not np.ma.MaskedArray
        or stack._baseclass is not np.ndarray
        or stack._hardmask
        or type(stack._mask) is not np.ndarray
        or stack._mask.dtype != np.dtype(bool)
        or stack._mask.shape != stack.shape
        or not stack._mask.flags.c_contiguous
    ):
        return None
    values = stack.data
    if not _eligible(values, 0, 0):
        return None
    planes = _KERNEL(values, mode, 0, stack._mask.view(np.uint8))
    if planes is None:
        return None
    # A successful reduction has a nonzero count at every position.
    # Let Astropy perform unit handling and attach the parent uncertainty.
    image = CCDData(
        planes[0].view() if mode == "median_ccd" else planes[0],
        mask=np.zeros(planes[0].shape, dtype=bool),
        unit=fields["unit"],
        uncertainty=StdDevUncertainty(planes[1]),
    )
    image.meta["NCOMBINE"] = len(values)
    return image


def ccd_methods():
    """Optional dependency. Bind the exact CCDProc NumPy implementation only."""
    import ccdproc
    from ccdproc import combiner as mod

    cls = mod.Combiner
    if (
        ccdproc.__version__ != "2.5.1"
        or cls is not ccdproc.Combiner
        or mod.HAS_BOTTLENECK
        or sha256(Path(mod.__file__).read_bytes()).hexdigest() != _COMBINER_SHA
    ):
        return
    avg = cls.average_combine
    total = cls.sum_combine
    median = cls.median_combine
    sigma = mod.sigma_func
    default_median = mod._default_median
    mad = sigma.__globals__["stats"].median_absolute_deviation
    defaults = {
        "average_combine": (None, None, _REDUCERS["std"], _REDUCERS["sum"]),
        "sum_combine": (None, None, _REDUCERS["std"]),
        "median_combine": (None, None, sigma),
    }
    helpers = {
        key: vars(cls)[key]
        for key in (
            "_combination_setup",
            "_get_scaled_data",
            "_get_nan_substituted_data",
            "scaling",
            "weights",
            "dtype",
        )
    }
    sources = {}
    for fn in (*helpers.values(), mod._default_average, mod._default_sum, default_median, sigma):
        _canonical(fn, sources)
    # These methods have nonliteral default functions. Compare their
    # compiled bodies to the pinned file and their default objects by identity.
    codes, _ = _source_descriptors(mod.__file__, Path(mod.__file__).read_bytes())
    functions = {"average_combine": avg, "sum_combine": total, "median_combine": median}
    for name, method in functions.items():
        if (
            type(method) is not FunctionType
            or method.__globals__ is not vars(mod)
            or method.__code__ != codes.get((name, method.__code__.co_firstlineno))
        ):
            raise RuntimeError("CCDProc combination binding has changed")
    codes_at_entry = {n: f.__code__ for n, f in functions.items()}
    average, summed = mod._default_average, mod._default_sum

    def call(name, args, kwargs):
        default_sum = _REDUCERS["sum"] if name == "average_combine" else None
        if (
            len(args) != 1
            or type(args[0]) is not cls
            or kwargs.keys() - {"uncertainty_func", "scale_to", "sum_func", "scale_func"}
            or ("scale_func" in kwargs and name != "average_combine")
            or kwargs.get("scale_to") is not None
            or kwargs.get("scale_func") is not None
            or (name == "median_combine" and kwargs)
            or kwargs.get("uncertainty_func", np.nanstd) is not _REDUCERS["std"]
            or kwargs.get("sum_func", default_sum) is not default_sum
        ):
            return None
        actual = functions[name].__defaults__
        if (
            not actual
            or len(actual) != len(defaults[name])
            or any(x is not y for x, y in zip(actual, defaults[name]))
            or functions[name].__code__ is not codes_at_entry[name]
            or mod.HAS_BOTTLENECK
            or mod._default_average is not average
            or mod._default_sum is not summed
            or mod._default_median is not default_median
            or mod.sigma_func is not sigma
            or sigma.__globals__["stats"].median_absolute_deviation is not mad
            or mod.np is not np
            or mod.CCDData is not CCDData
            or mod.StdDevUncertainty is not StdDevUncertainty
            or not _reducers_unchanged()
            or any(vars(cls).get(key) is not value for key, value in helpers.items())
        ):
            return None
        return _combine(args[0], name.removesuffix("_combine") + "_ccd")

    for name, original in functions.items():
        yield cls, name, original, call
