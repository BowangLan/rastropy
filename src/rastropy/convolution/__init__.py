"""Astropy convolution API with a conservative large-kernel FFT accelerator.

Real arrays with supported finite kernels use double-precision FFTs when
there is enough work to amortize setup. Unsupported cases use Astropy directly.
See ``docs/convolution.md`` for the numerical compatibility contract.
"""

from functools import wraps as _wraps
from inspect import signature as _signature

import astropy.convolution as _astropy
import numpy as np
from astropy.convolution import *  # noqa: F403
from scipy.ndimage import maximum_filter as _maximum_filter

from rastropy import _native
from rastropy._compat import bind_local_exports as _bind_exports
from rastropy._config import acceleration_enabled, record_dispatch

from ._interpolate import interpolate_replace_nans as interpolate_replace_nans

_reference_convolve = _astropy.convolve
_reference_discretize = _astropy.discretize_model
_STANDARD_KERNEL_TYPES = frozenset(
    value
    for value in vars(_astropy).values()
    if isinstance(value, type)
    and issubclass(value, _astropy.Kernel)
    and value.__module__.startswith("astropy.convolution.")
)
# Keep interpolation away from ill-conditioned or empty support. This is a
# conservative numerical guard, not a proof of a global floating-point bound.
_MIN_WEIGHT_FRACTION = 0.05
# Signed kernels amplify rounding by their L1/sum condition. Weighted missing
# data interpolation remains restricted to nonnegative kernels.
_MAX_SIGNED_L1 = 1e6
_MAX_SIGNED_CONDITION = 1e4
__all__ = [name for name in dir(_astropy) if not name.startswith("_")]


def __getattr__(name):
    return getattr(_astropy, name)


def _eligible(
    array,
    kernel,
    boundary,
    fill_value,
    nan_treatment,
    normalize_kernel,
    mask,
    preserve_nan,
    normalization_zero_tol,
):
    # Rust FFT internals cannot implement NumPy's configurable warning/raise
    # policy. Keep custom policies on the reference implementation.
    if np.geterr() != {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}:
        return None
    # Subclasses include Quantity, MaskedArray and NDData-like wrappers; let
    # Astropy retain their dispatch, unit, mask and warning semantics.
    if type(array) is not np.ndarray:
        return None
    if isinstance(kernel, _astropy.Kernel):
        if type(kernel) not in _STANDARD_KERNEL_TYPES:
            return None
        kernel = kernel.array
    if type(kernel) is not np.ndarray:
        return None
    if (
        array.dtype.kind not in "fiu"
        or kernel.dtype.kind not in "fiu"
        or not 1 <= array.ndim <= 3
        or array.ndim != kernel.ndim
        or array.size == 0
        or kernel.size < 81
        or array.size * kernel.size < 2_000_000
    ):
        return None
    if any(length % 2 != 1 for length in kernel.shape):
        return None
    if not (boundary is None or type(boundary) is str):
        return None
    if boundary not in (None, "fill", "wrap", "extend"):
        return None
    if (
        type(nan_treatment) is not str
        or nan_treatment not in ("interpolate", "fill")
        or type(normalize_kernel) is not bool
        or type(preserve_nan) is not bool
    ):
        return None
    if mask is not None and (
        type(mask) is not np.ndarray or mask.dtype != np.dtype(bool) or mask.shape != array.shape
    ):
        return None
    scalar_types = (int, float, np.integer, np.floating)
    # NumPy 2 weak scalar promotion would cast 1e100 to float32 and issue an
    # overflow warning merely while checking an ordinary float32 argument.
    fill_scalar = fill_value.item() if isinstance(fill_value, np.generic) else fill_value
    tolerance_scalar = (
        normalization_zero_tol.item()
        if isinstance(normalization_zero_tol, np.generic)
        else normalization_zero_tol
    )
    if (
        not isinstance(fill_value, scalar_types)
        or abs(fill_scalar) > 1e100
        or not np.isfinite(fill_value)
        or not isinstance(normalization_zero_tol, scalar_types)
        or abs(tolerance_scalar) > 1e100
        or not np.isfinite(normalization_zero_tol)
        or normalization_zero_tol < 0
    ):
        return None
    if boundary is None and any(a < k for a, k in zip(array.shape, kernel.shape)):
        return None
    # Exclude invalid values and extreme magnitudes, where FFT overflow or
    # underflow would have a substantially different propagation pattern.
    invalid = np.isnan(array)
    if mask is not None:
        invalid |= mask
    finite_values = array[~np.isnan(array)] if invalid.any() else array
    maximum = (
        max(abs(np.min(finite_values).item()), abs(np.max(finite_values).item()))
        if finite_values.size
        else 0
    )
    if np.isinf(array).any() or not np.isfinite(kernel).all() or maximum > 1e100:
        return None
    kernel_min = np.min(kernel).item()
    kernel_max = np.max(kernel).item()
    if max(abs(kernel_min), abs(kernel_max)) > 1e100:
        return None
    kernel64 = np.asarray(kernel, dtype=np.float64)
    kernel_sum = kernel64.sum()
    if not np.isfinite(kernel_sum):
        return None
    interpolate = nan_treatment == "interpolate" and invalid.any()
    if kernel_min < 0:
        if interpolate:
            return None
        l1_norm = np.abs(kernel64).sum()
        if not 1e-100 <= l1_norm <= _MAX_SIGNED_L1 or (
            normalize_kernel and l1_norm > _MAX_SIGNED_CONDITION * abs(kernel_sum)
        ):
            return None
    if (normalize_kernel or interpolate) and (
        kernel_sum < 0.01 or np.isclose(kernel_sum, 0, atol=normalization_zero_tol)
    ):
        return None
    # Avoid FFT flushing very small nonzero inputs to zero. Their reference
    # handling remains available without adding numerical promises here.
    if 0 < maximum < 1e-100 or (0 < abs(kernel_sum) < 1e-100):
        return None
    if interpolate and invalid.all():
        return None
    return kernel64, kernel_sum, invalid


def convolve(
    array,
    kernel,
    boundary="fill",
    fill_value=0.0,
    nan_treatment="interpolate",
    normalize_kernel=True,
    mask=None,
    preserve_nan=False,
    normalization_zero_tol=1e-8,
):
    """Convolve like :func:`astropy.convolution.convolve`.

    Large real arrays and supported finite kernels use FFT convolution.
    Missing-data interpolation requires nonnegative, stable kernel support;
    signed kernels support finite data or explicit missing-value filling.
    Rounding differs from direct summation; unsupported cases use Astropy.
    """

    def fallback(reason="unsupported domain or reference backend"):
        record_dispatch("convolve", "astropy", reason)
        return _reference_convolve(
            array,
            kernel,
            boundary=boundary,
            fill_value=fill_value,
            nan_treatment=nan_treatment,
            normalize_kernel=normalize_kernel,
            mask=mask,
            preserve_nan=preserve_nan,
            normalization_zero_tol=normalization_zero_tol,
        )

    eligible = None
    if acceleration_enabled():
        eligible = _eligible(
            array,
            kernel,
            boundary,
            fill_value,
            nan_treatment,
            normalize_kernel,
            mask,
            preserve_nan,
            normalization_zero_tol,
        )
    if eligible is None:
        return fallback()
    kernel64, kernel_sum, invalid = eligible
    kernel64 = np.require(kernel64, dtype=np.float64, requirements=["C", "A"])
    values = np.require(array, dtype=np.float64, requirements=["C", "A"])
    has_invalid = invalid.any()
    interpolate = has_invalid and nan_treatment == "interpolate"
    weights = None
    if interpolate and np.count_nonzero(invalid) >= kernel64.size:
        # An all-missing rectangular stencil has exactly zero support for any
        # accepted nonnegative kernel. Detect it without first running FFTs.
        # Other zero-support patterns (e.g. kernels with zero entries) retain
        # the native denominator check. This does not narrow the fast domain.
        mode = {None: "constant", "fill": "constant", "extend": "nearest", "wrap": "wrap"}[boundary]
        support = _maximum_filter(~invalid, size=kernel64.shape, mode=mode, cval=1)
        if not support.all():
            return fallback("empty rectangular interpolation support")
    if has_invalid:
        values = values.copy()
        values[invalid] = 0.0 if interpolate else fill_value
    if interpolate:
        weights = np.asarray(~invalid, dtype=np.float64, order="C")
    if boundary in (None, "fill") and (boundary is None or fill_value == 0):
        crop_start = [length // 2 for length in kernel64.shape]
        if interpolate and boundary == "fill":
            # Fill pixels outside the array are valid, even when fill_value=0.
            # Explicit padding makes that distinction from missing input pixels.
            padding = tuple((length // 2, length // 2) for length in kernel64.shape)
            values = np.pad(values, padding, mode="constant", constant_values=fill_value)
            weights = np.pad(weights, padding, mode="constant", constant_values=1.0)
            crop_start = [length - 1 for length in kernel64.shape]
    else:
        padding = tuple((length // 2, length // 2) for length in kernel64.shape)
        crop_start = [length - 1 for length in kernel64.shape]
        if boundary == "fill":
            values = np.pad(values, padding, mode="constant", constant_values=fill_value)
            if weights is not None:
                weights = np.pad(weights, padding, mode="constant", constant_values=1.0)
        else:
            pad_mode = {"extend": "edge", "wrap": "wrap"}[boundary]
            values = np.pad(values, padding, mode=pad_mode)
            if weights is not None:
                weights = np.pad(weights, padding, mode=pad_mode)
    if interpolate:
        result = _native.convolve_fft_weighted(
            values,
            weights,
            kernel64,
            crop_start,
            list(array.shape),
            kernel_sum,
            _MIN_WEIGHT_FRACTION,
        )
        if result is None:
            return fallback("interpolation support is empty or numerically ambiguous")
        if not normalize_kernel:
            result *= kernel_sum
    else:
        result = _native.convolve_fft(values, kernel64, crop_start, list(array.shape))
        if normalize_kernel:
            result /= kernel_sum
    if boundary is None:
        for axis, length in enumerate(kernel64.shape):
            half_width = length // 2
            if half_width:
                low = [slice(None)] * array.ndim
                high = [slice(None)] * array.ndim
                low[axis] = slice(None, half_width)
                high[axis] = slice(-half_width, None)
                result[tuple(low)] = 0
                result[tuple(high)] = 0
    if preserve_nan and has_invalid:
        result[invalid] = np.nan
    record_dispatch("convolve", "rust")
    dtype = array.dtype if array.dtype.kind == "f" else np.dtype("float64")
    return np.array(result, dtype=dtype, order="C", copy=True)


_convolve_implementation = convolve
_convolve_signature = _signature(_convolve_implementation)


@_wraps(_convolve_implementation)
def convolve(*args, **kwargs):
    # Astropy's support_nddata wrapper accesses the named array before ordinary
    # Python binding. Invalid calls can therefore raise KeyError, not TypeError.
    # Let that original boundary handle every malformed call without unwrapping
    # valid NDData inputs into a newly admitted numeric domain.
    try:
        _convolve_signature.bind(*args, **kwargs)
    except TypeError:
        return _reference_convolve(*args, **kwargs)
    return _convolve_implementation(*args, **kwargs)


@_wraps(_reference_discretize)
def discretize_model(*args, **kwargs):
    # Leave argument validation, including invalid mode/ndim combinations,
    # at Astropy's public boundary. Only integration needs the optional scope.
    mode = args[3] if len(args) > 3 else kwargs.get("mode")
    if type(mode) is str and mode == "integrate" and acceleration_enabled():
        from astropy.modeling.models import Gaussian1D, Gaussian2D

        model = args[0] if args else kwargs.get("model")
        if type(model) is Gaussian1D or type(model) is Gaussian2D:
            from rastropy import accelerate_gaussian_integration

            with accelerate_gaussian_integration():
                return _reference_discretize(*args, **kwargs)
    return _reference_discretize(*args, **kwargs)


# Load the canonical shims and restore the public callable/module collision.
_bind_exports(__name__, "convolve", ("convolve", "convolve_fft", "interpolate_replace_nans"))
_bind_exports(__name__, "utils", ("discretize_model",))
