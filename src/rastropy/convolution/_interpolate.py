"""NaN replacement with direct convolution at just the missing pixels."""

import astropy
import astropy.convolution as reference
import numpy as np

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_ORIGINAL = reference.interpolate_replace_nans
_CONVOLVE = reference.convolve
_ERRORS = {"divide": "warn", "over": "warn", "under": "ignore", "invalid": "warn"}
_DTYPES = {4: np.dtype("f4"), 8: np.dtype("f8")}


def _sparse(array, kernel, options, *, owned=False):
    from . import _STANDARD_KERNEL_TYPES

    if (
        type(array) is not np.ndarray
        or array.dtype.kind != "f"
        or array.dtype.itemsize not in _DTYPES
        or not 1 <= array.ndim <= 3
        or not 1 <= array.size <= 1 << 27
        or any(type(k) is not str for k in options)
        or not options.keys() <= {"boundary", "fill_value", "mask", "normalization_zero_tol"}
        or np.geterr() != _ERRORS
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or not _native.short_stack_fp_supported()
    ):
        return None
    mode = options.get("boundary", "fill")
    if mode is None:
        mode = "valid"
    elif type(mode) is not str or mode not in ("fill", "extend", "wrap"):
        return None
    fill = options.get("fill_value", 0.0)
    tol = options.get("normalization_zero_tol", 1e-8)
    if (
        type(fill) not in (float, int)
        or (type(fill) is int and abs(fill) > 10**30)
        or type(tol) not in (float, int)
        or not 0 <= tol <= 1e-4
    ):
        return None

    if any(type(kernel) is cls for cls in _STANDARD_KERNEL_TYPES):
        kernel = getattr(kernel, "array", None)
    if (
        type(kernel) is not np.ndarray
        or kernel.ndim != array.ndim
        or kernel.dtype.kind not in "fiu"
        or kernel.dtype.itemsize > 8
        or not 1 <= kernel.size <= 1 << 20
        or not np.isfinite(kernel).all()
    ):
        return None
    mask = options.get("mask")
    data = np.require(array, dtype=_DTYPES[array.dtype.itemsize], requirements=["C", "A"])
    if mask is not None:
        if (
            type(mask) is not np.ndarray
            or mask.dtype.kind not in "biu"
            or mask.shape != array.shape
        ):
            return None
        # A mask removes neighbors from the convolution but does not
        # introduce additional replacement sites in the caller's array.
        data = data.copy()
        # Keep the bits of existing NaNs. A signaling float32 NaN must
        # reach the native guard even if it is masked, since the original
        # widens the array (and may warn) before applying the mask.
        data[(mask != 0) & ~np.isnan(data)] = np.nan
    weights = np.require(kernel, dtype=np.float64, requirements=["C", "A"])
    run = _native.interpolate_f32 if data.dtype.itemsize == 4 else _native.interpolate_f64
    patch = run(data, weights, mode, float(fill))
    if patch is None:
        return None
    positions, values = patch
    # The CCD reader can donate a fresh buffer it has not exposed. Public
    # interpolation always copies, including when there are no gaps.
    out = array if owned else array.copy()
    if positions.size:
        target = out.reshape(-1)
        if mask is not None:
            original = np.isnan(target[positions])
            positions, values = positions[original], values[original]
        target[positions] = values
    return out


def interpolate_replace_nans(array, kernel, convolve=_CONVOLVE, **kwargs):
    """Copy the array, interpolating NaNs from their original neighbors.

    Eligible float32 and float64 spectra, images and cubes use a sparse
    direct convolution with the default Astropy callback. Custom callbacks,
    empty support and unsupported inputs use the original Astropy helper.
    """
    if convolve is _CONVOLVE and acceleration_enabled():
        result = _sparse(array, kernel, kwargs)
        if result is not None:
            record_dispatch("interpolate_replace_nans", "rust")
            return result
    record_dispatch("interpolate_replace_nans", "astropy")
    return _ORIGINAL(array, kernel, convolve, **kwargs)
