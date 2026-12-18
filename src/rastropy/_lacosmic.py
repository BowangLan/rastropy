"""Opt-in detector fusion for the verified Astro-SCRAPPY wheel."""

import inspect
import sys
from functools import wraps
from hashlib import sha256
from pathlib import Path

import numpy as np

from . import _native
from ._config import record_dispatch

_KERNEL = getattr(_native, "lacosmic", None)
_IMAGES = "de704726ff82653d51f438d6e6db2d19912beb3354d317161fdad8c7e732cd57"
_ERRORS = dict(divide="warn", over="warn", under="ignore", invalid="warn")
_NUMPY = {
    key: getattr(np, key)
    for key in (
        "asarray",
        "empty",
        "empty_like",
        "sqrt",
        "logical_not",
        "logical_and",
        "logical_or",
        "uint8",
        "bool_",
        "geterr",
    )
}


def _images():
    try:
        from astroscrappy.utils import image_utils

        if sha256(Path(image_utils.__file__).read_bytes()).hexdigest() == _IMAGES:
            return image_utils
    except (ImportError, AttributeError, OSError, TypeError):
        pass
    return None


_IMAGE_UTILS = _images()


def _plane(x, types):
    return (
        type(x) is np.ndarray
        and x.ndim == 2
        and x.flags.c_contiguous
        and x.flags.aligned
        and any(x.dtype is kind for kind in types)
    )


def _try(p):
    a = p["indat"]
    if (
        not _plane(a, (np.dtype("f4"), np.dtype("f8")))
        or not 256 <= a.size <= 16_777_216
        or min(a.shape) < 9
        or a.shape[1] > 65536
        or p["inbkg"] is not None
        or p["invar"] is not None
        or p["sepmed"] is not True
        or p["verbose"] is not False
        or type(p["cleantype"]) is not str
        or p["cleantype"] != "meanmask"
        or type(p["fsmode"]) is not str
        or p["fsmode"] != "median"
        or type(p["niter"]) is not int
        or not 1 <= p["niter"] <= 16
        or p["psfk"] is not None
        or type(p["psfmodel"]) is not str
        or type(p["psfsize"]) is not int
        or not 1 <= p["psfsize"] <= 65536
    ):
        return None
    mask = p["inmask"]
    if mask is not None:
        if not _plane(mask, (np.dtype(bool), np.dtype("u1"))) or mask.shape != a.shape:
            return None
        mask = mask.view("u1")
    # Cython converts even the inactive PSF parameters on entry.
    params = []
    for name in (
        "gain",
        "readnoise",
        "sigclip",
        "sigfrac",
        "objlim",
        "satlevel",
        "psffwhm",
        "psfbeta",
    ):
        x = p[name]
        if type(x) not in (int, float, np.float32, np.float64):
            return None
        if type(x) is int and x.bit_length() > 40:
            return None
        x = float(x)
        if x != 0 and not 2**-16 <= x <= 1e10:
            return None
        params.append(x)
    return _KERNEL(a, mask, params[:6], p["niter"])


def wrap(scope, active, compatible, original, modules, entries):
    package, detector, filters = modules
    if _KERNEL is None or _IMAGE_UTILS is None or original.__name__ != "detect_cosmics":
        return original
    expected = {}
    for owner, names in (
        (detector, ("update_mask",)),
        (filters, ("median",)),
        (_IMAGE_UTILS, ("subsample", "rebin", "laplaceconvolve", "dilate3", "dilate5")),
    ):
        for name in names:
            func = getattr(detector, name, None)
            if (
                type(func) is not type(original)
                or getattr(func, "__globals__", None) is not vars(owner)
                or func.__name__ != name
                or getattr(owner, name, None) is not func
                or getattr(package, name, None) is not func
            ):
                return original
            expected[name] = func
    expected.update({name: wrapper for _, name, wrapper, _ in entries})
    signature = inspect.signature(original)
    defaults = original.__defaults__

    @wraps(original)
    def detect_cosmics(*args, **kwargs):
        if (
            active()
            and compatible()
            and getattr(_native, "lacosmic", None) is _KERNEL
            and original.__defaults__ is defaults
            and sys.modules.get("astroscrappy.utils.image_utils") is _IMAGE_UTILS
            and getattr(detector, "np", None) is getattr(_IMAGE_UTILS, "np", None) is np
            and all(getattr(detector, name, None) is func for name, func in expected.items())
            and all(getattr(filters, name, None) is func for _, name, _, func in entries)
            and all(getattr(np, key, None) is func for key, func in _NUMPY.items())
            and np.geterr() == _ERRORS
            and all(type(k) is str for k in kwargs)
        ):
            try:
                bound = signature.bind(*args, **kwargs)
            except TypeError:
                pass
            else:
                bound.apply_defaults()
                answer = _try(bound.arguments)
                if answer is not None:
                    mask, image, iterations = answer
                    scope.detectors += 1
                    scope.detector_iterations += iterations
                    record_dispatch("astroscrappy.detect_cosmics", "rust", "tiled detector")
                    return mask, image
        return original(*args, **kwargs)

    return detect_cosmics
