"""Astropy statistics with conservative Rust hot paths.

Finite float64 MAD reductions, global clipping and clipped summaries can
use Rust. Unsupported inputs and custom reducers go to Astropy.
See ``docs/statistics.md`` for the numeric contract.
"""

from __future__ import annotations

from hashlib import sha256 as _sha256
from importlib import import_module as _import_module
from math import prod as _prod
from pathlib import Path as _Path

import numpy as np
from astropy import __version__ as _ASTROPY_VERSION
from astropy import stats as _reference
from astropy.stats import nanfunctions as _reference_nanfunctions
from astropy.units import Quantity as _Quantity

from rastropy import _native
from rastropy._compat import bind_local_exports as _bind_exports
from rastropy._compat import cache_loaded_aliases
from rastropy._config import acceleration_enabled, record_dispatch

from ._mad_status174 import try_native_mad as _try_native_mad_status174

cache_loaded_aliases(_reference)
__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))


# These source pins bind NumPy's private nanmedian output-layout policy. They
# are checked once at import; ordinary immutable installed code is assumed.
# Other versions, unreadable/changed sources or a non-NumPy Astropy reducer
# retain the reference for ignore_nan=True array outputs.
_NANMEDIAN_LAYOUT_SOURCES = {
    "numpy.lib._nanfunctions_impl": (
        "22a32f1aa86e0ae4ca20e2f8890394448bd1dcbabb4f25052b8a31e1466b9a13"
    ),
    "numpy.lib._shape_base_impl": (
        "b550d0cc5e7efe46dc1c77f0286330fcb4100fcbbeb98f41aa9127c2c44e01ec"
    ),
    "numpy.ma.extras": "ffe5314b5364a723057ecf51d1da2ee21e0473eec10a982e03bf6bef70539417",
    "numpy.ma.core": "3769cfcdf00cc677411b711aa2af2a6b3bc784fc82ba75df3464a03320924a65",
    "astropy.stats.funcs": "afc605c04e535ffad810240cd75ad7cb6c7ea30ac52d9e18da8ffbb9d9875350",
    "astropy.stats.nanfunctions": (
        "9b51e2bd8a66771b7d5bae0599d6ec794f4f1e261fe24a8b078c7ac11304b407"
    ),
}


def _nanmedian_layout_sources_audited():
    if np.__version__ != "2.5.5" or _ASTROPY_VERSION != "7.2.4":
        return False
    try:
        return all(
            _sha256(_Path(_import_module(name).__file__).read_bytes()).hexdigest() == expected
            for name, expected in _NANMEDIAN_LAYOUT_SOURCES.items()
        )
    except (AttributeError, ImportError, OSError, TypeError):
        return False


_NANMEDIAN_LAYOUT_SOURCE_AUDITED = _nanmedian_layout_sources_audited()
_NANMEDIAN_LAYOUT_BINDINGS = (
    (np, "nanmedian", np.nanmedian),
    (np.ma, "median", np.ma.median),
    (np.ma.MaskedArray, "filled", np.ma.MaskedArray.filled),
    (np, "apply_along_axis", np.apply_along_axis),
)


def _nanmedian_layout_supported():
    return (
        _NANMEDIAN_LAYOUT_SOURCE_AUDITED
        and np.__version__ == "2.5.5"
        and _ASTROPY_VERSION == "7.2.4"
        and _reference_nanfunctions.nanmedian is np.nanmedian
        and all(getattr(owner, name) is value for owner, name, value in _NANMEDIAN_LAYOUT_BINDINGS)
    )


def _eligible(data):
    return (
        type(data) is np.ndarray
        and data.dtype.kind == "f"
        and data.dtype.itemsize == 8
        and data.size >= 256
        and data.flags.c_contiguous
        and np.isfinite(data).all()
        and np.max(np.abs(data)) < 1e100
        and np.geterr()["under"] == "ignore"
    )


def _native_values(data):
    # FITS float64 is commonly big-endian. Normalize without changing caller
    # bytes, and require alignment as well as contiguity before Rust borrows
    # a slice. The native binding then makes its own snapshot before detach.
    return np.require(data, dtype=np.float64, requirements=("C", "A")).reshape(-1)


def _short_stack_mad(data, axis, func, ignore_nan):
    """Exact, bounded 3/6-frame reduction; all other forms retain Astropy.

    This extends the axis domain without relaxing the existing large-axis path.
    Numeric and hardware floating-point admission is checked inside Rust before
    detach. Canonical installed NumPy/Astropy code and stable input storage are
    assumptions, as for the other public accelerators.
    """
    axis0 = (type(axis) is int and axis == 0) or (
        type(axis) is tuple and len(axis) == 1 and type(axis[0]) is int and axis[0] == 0
    )
    if (
        np.__version__ == "2.5.5"
        and _ASTROPY_VERSION == "7.2.4"
        and type(data) is np.ndarray
        and data.dtype is np.dtype(np.float64)
        and data.ndim == 3
        and data.shape[0] in (3, 6)
        and 0 < data.shape[1] * data.shape[2] <= 4_194_304
        and data.flags.c_contiguous
        and data.flags.aligned
        and axis0
        and func is None
        and ignore_nan is False
        and np.geterr() == {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
        and np.geterrcall() is None
    ):
        return _native.short_stack_mad_axis0(data)
    return None


def _mad_native(data, axis, func, ignore_nan):
    # Global reductions must enter the bounded status model before any generic
    # floating-point eligibility work. Decline goes to the public whole fallback.
    if axis is None:
        return _try_native_mad_status174(data, axis, func, ignore_nan)
    if not acceleration_enabled():
        return None
    short_stack = _short_stack_mad(data, axis, func, ignore_nan)
    if short_stack is not None:
        return short_stack
    if not (func is None and type(ignore_nan) is bool and _eligible(data)):
        return None
    # Strides are passed to Rust without a transpose or Python per-row loop.
    if type(axis) is not int or not -data.ndim <= axis < data.ndim:
        return None
    axis %= data.ndim
    if data.shape[axis] < 64:
        return None
    if ignore_nan and data.ndim > 1 and not _nanmedian_layout_supported():
        return None
    outer = _prod(data.shape[:axis])
    inner = _prod(data.shape[axis + 1 :])
    result = _native.median_absolute_deviation_axis(
        _native_values(data), outer, data.shape[axis], inner
    )
    shape = data.shape[:axis] + data.shape[axis + 1 :]
    if not shape:
        return np.float64(result[0])
    # NumPy median keeps the input descriptor for native-endian floats; a
    # nonnative reduction creates a fresh native descriptor with its metadata.
    # Allocate in the final shape so the public result owns its NumPy storage,
    # rather than exposing a reshape view over Rust's temporary flat output.
    if ignore_nan and data.shape[axis] >= 600:
        # Audited NumPy nanmedian uses scalar apply_along_axis here, whose
        # scalar result descriptor is canonical and has no input metadata.
        dtype = np.dtype(np.float64)
    else:
        dtype = data.dtype if data.dtype.isnative else data.dtype.newbyteorder("=")
    output = np.empty(shape, dtype=dtype)
    output.flat = result
    # On the audited source, finite nanmedian returns a view of a same-shaped
    # ordinary NumPy owner. mad_std's unchanged multiplication then owns its
    # result, just as the original reference function does.
    return output.view() if ignore_nan else output


def median_absolute_deviation(data, axis=None, func=None, ignore_nan=False):
    """Match Astropy MAD with guarded global, large-axis and 3/6-frame reductions."""
    result = _mad_native(data, axis, func, ignore_nan)
    if result is not None:
        record_dispatch("stats.median_absolute_deviation", "rust")
        return result
    record_dispatch("stats.median_absolute_deviation", "astropy", "unsupported domain or disabled")
    return _reference.median_absolute_deviation(data, axis=axis, func=func, ignore_nan=ignore_nan)


def mad_std(data, axis=None, func=None, ignore_nan=False):
    """Match Astropy's MAD scale factor, axis shape and output type."""
    result = _mad_native(data, axis, func, ignore_nan)
    if result is not None:
        record_dispatch("stats.mad_std", "rust")
        return result * 1.482602218505602
    record_dispatch("stats.mad_std", "astropy", "unsupported domain or disabled")
    return _reference.mad_std(data, axis=axis, func=func, ignore_nan=ignore_nan)


# Keep the callback identities with their defining module. Reloading this
# module creates new wrappers and must refresh the corresponding guards.
_GROUPED_MAD_CALLBACKS = tuple(
    (func.__name__, func, func.__code__, func.__defaults__)
    for func in (median_absolute_deviation, mad_std)
)


def _clip_parameters(data, sigma, sigma_lower, sigma_upper, maxiters, cenfunc, stdfunc, axis, grow):
    lower = sigma if sigma_lower is None else sigma_lower
    upper = sigma if sigma_upper is None else sigma_upper

    def supported_threshold(value):
        if type(value) is int:
            return abs(value) <= 2**53
        return type(value) in (float, np.float32, np.float64)

    if not (
        acceleration_enabled()
        and type(cenfunc) is str
        and cenfunc in ("mean", "median")
        and type(stdfunc) is str
        and stdfunc in ("std", "mad_std")
        and axis is None
        and grow is False
        and (maxiters is None or (type(maxiters) is int and 0 < maxiters <= 1000))
        and supported_threshold(lower)
        and supported_threshold(upper)
        and np.isfinite(lower)
        and np.isfinite(upper)
        and lower > 0
        and upper > 0
        and _eligible(data)
    ):
        return None
    limit = data.size + 1 if maxiters is None else maxiters
    return float(lower), float(upper), limit, cenfunc == "median", stdfunc == "mad_std"


def _extended_clip(
    data, sigma, lower, upper, limit, center, scale, axis, grow, masked, return_bounds, copy
):
    if (
        axis is not None
        or grow is not False
        or not acceleration_enabled()
        or not (
            type(data) is _Quantity
            or (type(data) in (np.ndarray, np.ma.MaskedArray) and data.dtype.type is np.float32)
        )
    ):
        return None
    from rastropy._sigma_scope import direct_clip

    return direct_clip(
        data,
        sigma,
        lower,
        upper,
        limit,
        center,
        scale,
        masked=masked,
        return_bounds=return_bounds,
        copy=copy,
    )


def sigma_clip(
    data,
    sigma=3.0,
    sigma_lower=None,
    sigma_upper=None,
    maxiters=5,
    cenfunc="median",
    stdfunc="std",
    axis=None,
    masked=True,
    return_bounds=False,
    copy=True,
    grow=False,
):
    """Match Astropy clipping with guarded global and leading-axis reductions.

    Default median/std clipping includes float32 arrays and ordinary floating
    Quantities. Unsupported forms use Astropy.
    Bounds have tolerance 2e-12 relative / 2e-12 absolute in differential tests;
    masks, shape, dtype, copy semantics and warnings are compared exactly.
    """
    if axis is not None and grow is False and acceleration_enabled():
        from rastropy._sigma_axis import direct_stack

        stack = direct_stack(
            data,
            sigma,
            sigma_lower,
            sigma_upper,
            maxiters,
            cenfunc,
            stdfunc,
            axis=axis,
            masked=masked,
            return_bounds=return_bounds,
            copy=copy,
        )
        if stack is not None:
            record_dispatch("stats.sigma_clip", "rust", "stack")
            return stack
    parameters = None
    if type(masked) is bool and type(return_bounds) is bool and type(copy) is bool:
        parameters = _clip_parameters(
            data, sigma, sigma_lower, sigma_upper, maxiters, cenfunc, stdfunc, axis, grow
        )
    if parameters is not None:
        native = _native.sigma_clip_mean(_native_values(data), *parameters)
        if native is not None:
            mask, low, high = native
            if masked:
                result = np.ma.masked_invalid(data, copy=copy)
                result.mask |= mask.reshape(data.shape)
            else:
                result = data.ravel()[~mask]
            record_dispatch("stats.sigma_clip", "rust")
            if return_bounds:
                return result, np.float64(low), np.float64(high)
            return result
    extended = _extended_clip(
        data,
        sigma,
        sigma_lower,
        sigma_upper,
        maxiters,
        cenfunc,
        stdfunc,
        axis,
        grow,
        masked,
        return_bounds,
        copy,
    )
    if extended is not None:
        record_dispatch("stats.sigma_clip", "rust", "typed global clipping")
        return extended
    record_dispatch("stats.sigma_clip", "astropy", "unsupported domain or threshold guard")
    return _reference.sigma_clip(
        data,
        sigma=sigma,
        sigma_lower=sigma_lower,
        sigma_upper=sigma_upper,
        maxiters=maxiters,
        cenfunc=cenfunc,
        stdfunc=stdfunc,
        axis=axis,
        masked=masked,
        return_bounds=return_bounds,
        copy=copy,
        grow=grow,
    )


def sigma_clipped_stats(
    data,
    mask=None,
    mask_value=None,
    sigma=3.0,
    sigma_lower=None,
    sigma_upper=None,
    maxiters=5,
    cenfunc="median",
    stdfunc="std",
    std_ddof=0,
    axis=None,
    grow=False,
):
    """Compute global and exposure-stack clipped mean, median and std.

    Float32 and Quantity results use Astropy's final reducers. Explicit mask
    options, unsupported axes and custom reducers retain the original call.
    """
    if (
        axis is not None
        and mask is None
        and mask_value is None
        and grow is False
        and acceleration_enabled()
    ):
        from rastropy._exposure import summary

        planes = summary(
            data, sigma, sigma_lower, sigma_upper, maxiters, cenfunc, stdfunc, std_ddof, axis
        )
        if planes is not None:
            return planes
    parameters = None
    if mask is None and mask_value is None and type(std_ddof) is int and 0 <= std_ddof <= 1000:
        parameters = _clip_parameters(
            data, sigma, sigma_lower, sigma_upper, maxiters, cenfunc, stdfunc, axis, grow
        )
    if parameters is not None:
        result = _native.sigma_clipped_stats(_native_values(data), *parameters, std_ddof)
        if result is not None:
            record_dispatch("stats.sigma_clipped_stats", "rust")
            return tuple(np.float64(value) for value in result)
    if mask is None and mask_value is None and type(std_ddof) is int and 0 <= std_ddof <= 1000:
        kept = _extended_clip(
            data,
            sigma,
            sigma_lower,
            sigma_upper,
            maxiters,
            cenfunc,
            stdfunc,
            axis,
            grow,
            False,
            False,
            True,
        )
        if kept is not None and kept.size > std_ddof:
            record_dispatch(
                "stats.sigma_clipped_stats", "rust", "typed clipping and reference summary"
            )
            return (
                _reference_nanfunctions.nanmean(kept, axis=None),
                _reference_nanfunctions.nanmedian(kept, axis=None),
                _reference_nanfunctions.nanstd(kept, axis=None, ddof=std_ddof),
            )
    record_dispatch("stats.sigma_clipped_stats", "astropy", "unsupported domain or threshold guard")
    return _reference.sigma_clipped_stats(
        data,
        mask=mask,
        mask_value=mask_value,
        sigma=sigma,
        sigma_lower=sigma_lower,
        sigma_upper=sigma_upper,
        maxiters=maxiters,
        cenfunc=cenfunc,
        stdfunc=stdfunc,
        std_ddof=std_ddof,
        axis=axis,
        grow=grow,
    )


_GROUPED_SIGMA_CALLBACK = (
    sigma_clipped_stats,
    sigma_clipped_stats.__code__,
    sigma_clipped_stats.__defaults__,
)

# The canonical deep modules below reexport these same guarded wrapper objects.
from ._bootstrap import bootstrap as bootstrap  # noqa: E402
from ._histogram import calculate_bin_edges as calculate_bin_edges  # noqa: E402
from ._histogram import histogram as histogram  # noqa: E402
from .jackknife import jackknife_stats as jackknife_stats  # noqa: E402
from .robust import bayesian_blocks as bayesian_blocks  # noqa: E402
from .robust import biweight_location as biweight_location  # noqa: E402
from .robust import biweight_midvariance as biweight_midvariance  # noqa: E402
from .robust import biweight_scale as biweight_scale  # noqa: E402

_GROUPED_BIWEIGHT_CALLBACKS = tuple(
    (fn.__name__, fn, fn.__code__, fn.__defaults__, fn.__kwdefaults__)
    for fn in (biweight_location, biweight_midvariance, biweight_scale)
)

# Preload real canonical modules and refresh only their accelerated exports.
# The helper also restores histogram's public callable after module loading.
_bind_exports(__name__, "sigma_clipping", ("sigma_clip", "sigma_clipped_stats"))
_bind_exports(__name__, "funcs", ("median_absolute_deviation", "mad_std", "bootstrap"))
_bind_exports(__name__, "biweight", ("biweight_location", "biweight_midvariance", "biweight_scale"))
_bind_exports(__name__, "histogram", ("histogram", "calculate_bin_edges"))
_bind_exports(__name__, "jackknife", ("jackknife_stats",))
