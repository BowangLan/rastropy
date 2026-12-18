"""Accelerate the private separable filters used inside detect_cosmics."""

import sys
from functools import wraps
from hashlib import sha256
from pathlib import Path

import numpy as np

from . import _native
from ._config import record_dispatch

_FILTER = getattr(_native, "separable_median", None)
_ZEROS = np.zeros
_FLOAT = np.float32
# The 1.3.0 CPython 3.12 Linux x86-64 wheel in the CCDProc consumer lock.
_DETECTOR = "1bd42f880004e1b005112c5099de68f18cfe772335376e3dc1f1397c381cb01a"
_FILTERS = "6c8aa943c805d6d769c1217e4ea2e33211cdfc94434f4a6474e44cdd2cd804a3"


def _load():
    try:
        import astroscrappy as package
        from astroscrappy import astroscrappy as detector
        from astroscrappy.utils import median_utils as filters

        for module, expected in ((detector, _DETECTOR), (filters, _FILTERS)):
            if sha256(Path(module.__file__).read_bytes()).hexdigest() != expected:
                return None
    except (ImportError, OSError, TypeError, AttributeError):
        return None
    return package, detector, filters


_MODULES = _load()


def bindings(scope, active):
    if _MODULES is None or _FILTER is None:
        return ()
    package, detector, filters = _MODULES
    original = getattr(detector, "detect_cosmics", None)

    public = original

    def compatible():
        return (
            getattr(package, "__version__", None) == "1.3.0"
            and getattr(package, "detect_cosmics", None) is public
            and getattr(detector, "detect_cosmics", None) is original
            and getattr(original, "__globals__", None) is vars(detector)
            and sys.modules.get("astroscrappy") is package
            and sys.modules.get("astroscrappy.astroscrappy") is detector
            and sys.modules.get("astroscrappy.utils.median_utils") is filters
            and getattr(filters, "np", None) is np
            and np.zeros is _ZEROS
            and np.float32 is _FLOAT
            and getattr(_native, "separable_median", None) is _FILTER
        )

    if not compatible():
        return ()

    def binding(side):
        name = f"sepmedfilt{side}"
        func = getattr(detector, name, None)
        if (
            type(func) is not type(original)
            or getattr(func, "__globals__", None) is not vars(filters)
            or func.__name__ != name
            or func.__module__ != filters.__name__
            or getattr(filters, name, None) is not func
        ):
            return ()

        @wraps(func)
        def wrapper(*args, **kwargs):
            if (
                len(args) == 1
                and not kwargs
                and type(a := args[0]) is np.ndarray
                and a.ndim == 2
                and a.size >= 256
                and a.dtype is np.dtype("f4")
                and a.flags.aligned
                and a.flags.c_contiguous
                and active()
                and compatible()
                and getattr(detector, name, None) is wrapper
                and getattr(filters, name, None) is func
            ):
                out = _FILTER(a, side)
                if out is not None:
                    scope.separable_medians += 1
                    record_dispatch("astroscrappy." + name, "rust", "separable median")
                    return out
            return func(*args, **kwargs)

        return ((detector, name, wrapper, func),)

    entries = tuple(entry for side in (5, 7, 9) for entry in binding(side))
    if scope._fused_lacosmic and len(entries) == 3:
        from . import _lacosmic

        public = _lacosmic.wrap(scope, active, compatible, original, _MODULES, entries)
        if public is not original:
            return (*entries, (package, "detect_cosmics", public, original))
    return entries
