"""Fused CCD overscan subtraction and flat-response masking."""

import os

import astropy
import numpy as np
from astropy.io import fits

from rastropy import _native
from rastropy._config import acceleration_enabled, record_dispatch

_PREPARE = getattr(_native, "prepare_ccd", None)
_DEFAULT_ERRORS = {"divide": "warn", "over": "warn", "invalid": "warn", "under": "ignore"}


def _field(source):
    if type(source) is np.ndarray:
        if source.dtype.type is not np.uint16 or source.dtype.metadata is not None:
            raise TypeError("expected a uint16 CCD array")
        return source, False
    if not isinstance(source, (str, os.PathLike)):
        raise TypeError("expected a uint16 CCD array or FITS path")
    # Keep file opening, HDU selection, and header handling in Astropy.
    # Only borrow mapped bytes and never write to either input.
    data, header = fits.getdata(source, header=True, memmap=True, do_not_scale_image_data=True)
    if not (
        type(data) is np.ndarray
        and data.dtype == np.dtype(">i2")
        and header.get("BITPIX") == 16
        and header.get("BZERO") == 32768
        and header.get("BSCALE", 1) == 1
        and "BLANK" not in header
    ):
        raise TypeError("expected a pseudo-unsigned 16-bit FITS image without BLANK")
    return data, True


def _slice(section, length):
    if not isinstance(section, slice) or section.step not in (1, None):
        raise TypeError("expected a unit-step slice")
    a, b, _ = section.indices(length)
    if a >= b:
        raise ValueError("empty CCD section")
    return a, b


def _reference(image, flat, data, bias, window, limits):
    def corrected(src):
        a, stored = src
        if stored:
            a = a.view(">u2") ^ np.uint16(0x8000)
        zero = a[:, slice(*bias)].mean(axis=1, dtype="f4")
        return a[:, slice(*data)].astype("f4") - zero[:, None]

    response = corrected(flat)
    response /= np.median(response)
    result = corrected(image)
    result[(response < limits[0]) | (response > limits[1])] = np.nan
    y0, y1, x0, x1 = window
    return result[y0:y1, x0 - data[0] : x1 - data[0]].copy()


def _fast(image, flat, data, bias, window, limits):
    width = bias[1] - bias[0]
    if (
        _PREPARE is None
        or not acceleration_enabled()
        or astropy.__version__ != "7.2.4"
        or np.__version__ != "2.5.5"
        or np.geterr() != _DEFAULT_ERRORS
        or width > 64
        or width & (width - 1)
        or image[1] != flat[1]
        or image[0].size > 1 << 27
        or not all(
            a.flags.c_contiguous and a.flags.aligned and (stored or a.dtype.isnative)
            for a, stored in (image, flat)
        )
    ):
        return None
    y0, y1, x0, x1 = window
    out = np.zeros((y1 - y0, x1 - x0), np.float32)
    norm = _PREPARE(
        image[0].view("=u2"), flat[0].view("=u2"), out, data, bias, window, limits, image[1]
    )
    return None if norm is None else out


def prepare_ccd_image(
    image, flat, *, data_columns, overscan, window=None, limits=(0.8, 1.2), kernel=None
):
    """Subtract row overscan, flag low/high flat response and optionally repair.

    Supply two same-shape, two-dimensional uint16 arrays or local paths
    to pseudo-unsigned 16-bit FITS images. Both column slices index the
    original frames. The optional (rows, columns) window indexes the
    trimmed field. The flat median always includes the entire trimmed
    field. Limits are inclusive float32 ratios to that median. Bad pixels
    are NaN unless a kernel is supplied for Astropy-style interpolation
    within the window. The result is an independent float32 array.

    This is an additional convenience function. It applies a response
    mask, without dividing science counts by the flat. Keep the NaNs
    for a quality mask if you need to distinguish interpolated pixels.
    """
    flat = _field(flat)
    image = _field(image)
    if image[0].ndim != 2 or image[0].shape != flat[0].shape:
        raise ValueError("CCD and flat must be matching two-dimensional images")
    rows, cols = image[0].shape
    data = _slice(data_columns, cols)
    bias = _slice(overscan, cols)
    if data[0] < bias[1] and bias[0] < data[1]:
        raise ValueError("overscan and data columns must be disjoint")
    if window is None:
        window = (slice(None), slice(None))
    if type(window) is not tuple or len(window) != 2:
        raise TypeError("window must be a pair of slices")
    y0, y1 = _slice(window[0], rows)
    x0, x1 = _slice(window[1], data[1] - data[0])
    rect = (y0, y1, x0 + data[0], x1 + data[0])
    low, high = limits
    if (
        not all(
            isinstance(v, (int, float, np.integer, np.floating)) and -1e30 <= v <= 1e30
            for v in (low, high)
        )
        or low > high
    ):
        raise ValueError("expected ordered finite limits within +/-1e30")
    cuts = (np.float32(low), np.float32(high))
    out = _fast(image, flat, data, bias, rect, cuts)
    if out is None:
        out = _reference(image, flat, data, bias, rect, cuts)
        record_dispatch("prepare_ccd_image", "numpy")
    else:
        record_dispatch("prepare_ccd_image", "rust")
    if kernel is None:
        return out

    from astropy.convolution import interpolate_replace_nans as original

    from rastropy.convolution._interpolate import _sparse

    if acceleration_enabled():
        result = _sparse(out, kernel, {}, owned=True)
        if result is not None:
            record_dispatch("interpolate_replace_nans", "rust")
            return result
    record_dispatch("interpolate_replace_nans", "astropy")
    return original(out, kernel)
