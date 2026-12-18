"""Scoped CCDProc 2.5.1 spatial medians and cosmic-ray rejection."""

import inspect
from collections import OrderedDict
from functools import wraps
from hashlib import sha256
from pathlib import Path

import astropy
import ccdproc
import numpy as np
import scipy
from astropy.nddata import CCDData
from ccdproc import core
from scipy import ndimage

from . import _native
from ._config import record_dispatch
from ._table_scope import _canonical

_CORE_SHA = "8d50114286f405182a411c54fb2c7d5735b0c250b8a735a939658b6704be73fc"
_DEFAULT = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_DTYPES = tuple(map(np.dtype, ("i1", "u1", "i2", "u2", "i4", "u4", "f4", "f8")))
_MEDIAN = ndimage.median_filter
_MAXIMUM = ndimage.maximum_filter
_CLEAN = getattr(_native, "ccd_clean", None)


def _versions():
    return (
        ccdproc.__version__ == "2.5.1"
        and astropy.__version__ == "7.2.4"
        and np.__version__ == "2.5.5"
        and scipy.__version__ == "1.18.1"
    )


def _side(v):
    return type(v) is int and 3 <= v <= 15 and v % 2 == 1


def _plane(a, size):
    if (
        type(a) is not np.ndarray
        or a.ndim != 2
        or not 256 <= a.size <= 16_777_216
        or a.dtype not in _DTYPES
        or a.dtype.metadata is not None
        or not a.flags.aligned
        or not a.flags.c_contiguous
    ):
        return None
    # Promotion can flush subnormals or emit an extra invalid-cast warning for
    # signaling NaNs. Classify float32 bits before any floating-point operation.
    if a.dtype == np.float32:
        bits = a.view(np.uint32)
        exponent = bits & 0x7F800000
        if np.any((exponent == 0x7F800000) | ((bits != 0) & (exponent == 0))):
            return None
    result = _native.reflected_median_info(a.astype(np.float64, copy=False), size)
    if result is None:
        return None
    filtered, resolved = result
    return filtered.astype(a.dtype, copy=False), resolved


def _median(data, *args, **kwargs):
    if len(args) == 1 and not kwargs:
        size = args[0]
    elif not args and kwargs.keys() == {"size"}:
        size = kwargs["size"]
    else:
        return None
    if (
        type(size) is tuple
        and len(size) == 2
        and all(_side(v) for v in size)
        and size[0] == size[1]
    ):
        size = size[0]
    if not _side(size):
        return None
    if type(data) is CCDData:
        if type(data.meta) not in (dict, OrderedDict):
            return None
        meta = data.meta.copy()
        out = _plane(data.data, size)
        if out is not None:
            filtered, resolved = out
            return CCDData(filtered, meta=meta, unit=data.unit), resolved
        return None
    return _plane(data, size)


def _cosmic(ccd, error_image=None, thresh=5, mbox=11, gbox=0, rbox=0):
    # CCDProc handles CCDData itself. Its recursive call reaches this ndarray
    # path after uncertainty and shape checks and before the CCD copy and mask merge.
    if (
        type(ccd) is not np.ndarray
        or not _side(mbox)
        or type(rbox) is not int
        or rbox not in (0, mbox)
        or type(gbox) is not int
        or not 0 <= gbox <= 127
        or type(thresh) not in (int, float)
        or not -1e20 <= thresh <= 1e20
        or not (
            error_image is None
            or type(error_image) is float
            or (
                type(error_image) is np.ndarray
                and error_image.shape == ccd.shape
                and error_image.dtype in _DTYPES
                and error_image.dtype.metadata is None
            )
        )
    ):
        return None
    out = _plane(ccd, mbox)
    if out is None:
        return None
    median, resolved = out
    error = ccd.std() if error_image is None else error_image
    if (
        _CLEAN is not None
        and getattr(_native, "ccd_clean", None) is _CLEAN
        and ccd.dtype == np.float64
        and type(error) is np.ndarray
        and error.dtype == np.float64
        and error.flags.aligned
        and error.flags.c_contiguous
    ):
        result = _CLEAN(ccd, median, error, float(thresh), gbox, bool(rbox))
        if result is not None:
            record_dispatch("ccdproc.cosmicray_median", "rust", "residual and mask")
            return result, resolved
    flagged = (ccd - median) / error > thresh
    if gbox > 0:
        flagged = _MAXIMUM(flagged, gbox)
    cleaned = ccd.copy()
    if rbox:
        # SciPy 1.18.1 calls np.asarray on the masked replacement input.
        # That strips the new mask, yielding exactly the original data.
        # Both sizes and all the other filter arguments are then identical.
        cleaned[flagged] = median[flagged]
    return (cleaned, flagged), resolved


def _binding(name, implementation, scope, active):
    original = getattr(core, name)
    if getattr(ccdproc, name, None) is not original:
        return ()
    try:
        _canonical(original, {})
    except RuntimeError:
        return ()
    signature = inspect.signature(original)
    code = original.__code__
    defaults = original.__defaults__

    @wraps(original)
    def wrapper(*args, **kwargs):
        if (
            active()
            and _versions()
            and getattr(core, name, None) is wrapper
            and getattr(ccdproc, name, None) is wrapper
            and original.__code__ is code
            and original.__defaults__ is defaults
            and core.ndimage is ndimage
            and core.np is np
            and ndimage.median_filter is _MEDIAN
            and ndimage.maximum_filter is _MAXIMUM
            and core.CCDData is CCDData
            and np.geterr() == _DEFAULT
        ):
            try:
                bound = signature.bind(*args, **kwargs)
            except TypeError:
                pass
            else:
                answer = implementation(*bound.args, **bound.kwargs)
                if answer is not None:
                    # The residual division can raise after the filter has
                    # run. Count only completed calls in all three fields.
                    result, resolved = answer
                    scope.spatial_medians += 1
                    if resolved is not None:
                        scope.palette_medians += 1
                        scope.resolved_windows += resolved
                    record_dispatch("ccdproc." + name, "rust", "reflected spatial median")
                    return result
        return original(*args, **kwargs)

    return ((ccdproc, name, wrapper, original), (core, name, wrapper, original))


def bindings(scope, active):
    if not _versions():
        return ()
    from . import _ccd_deviation

    source = Path(core.__file__).read_bytes()
    if (
        sha256(source).hexdigest() != _CORE_SHA
        or getattr(_MEDIAN, "__module__", None) != "scipy.ndimage._filters"
        or getattr(_MAXIMUM, "__module__", None) != "scipy.ndimage._filters"
    ):
        return ()
    detector = ()
    if scope._lacosmic:
        from . import _separable_median

        detector = _separable_median.bindings(scope, lambda: active() and _versions())
    return (
        *detector,
        *_ccd_deviation.bindings(scope, lambda: active() and _versions(), source),
        *_binding("median_filter", _median, scope, active),
        *_binding("cosmicray_median", _cosmic, scope, active),
    )
