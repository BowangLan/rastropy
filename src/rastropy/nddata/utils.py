"""Cutout geometry with Astropy owning the image, WCS and error semantics."""

import hashlib as _hashlib
import threading as _threading
from contextlib import contextmanager as _contextmanager
from contextvars import ContextVar as _ContextVar
from functools import wraps as _wraps
from pathlib import Path as _Path

import astropy as _astropy
import numpy as _np
from astropy import nddata as _nd
from astropy.nddata import utils as _ref
from astropy.nddata.utils import *  # noqa: F403

from rastropy import _native
from rastropy._config import acceleration_enabled as _enabled
from rastropy._config import record_dispatch as _record

__all__ = list(_ref.__all__)
_original = _ref.overlap_slices
_ceil, _floor, _round, _rint = _np.ceil, _np.floor, _np.round, _np.rint
_owner = _ContextVar("rastropy_cutout_owner", default=None)
_modes = {"partial": 0, "trim": 1, "strict": 2}
_ints = (int, _np.int64, _np.int32)
_coords = (*_ints, float, _np.float64)


def _supported():
    if _astropy.__version__ != "7.2.4" or not hasattr(_native, "stamp_intervals"):
        return False
    try:
        digest = _hashlib.sha256(_Path(_ref.__file__).read_bytes()).hexdigest()
        return (
            digest == "c2ee962975f33b6fa73337bd933f5412c8d6a5fdb08be774fae44ad93329cb58"
            and _original.__globals__ is vars(_ref)
            and _original.__code__.co_name == "overlap_slices"
        )
    except (OSError, AttributeError, TypeError):
        return False


_SUPPORTED = _supported()


def _intervals(large, small, pos, mode, method):
    if type(large) is not tuple or len(large) != 2 or type(mode) is not str or mode not in _modes:
        return None
    if method is _ceil:
        rounding = 0
    elif method is _floor:
        rounding = 1
    elif method is _round or method is _rint:
        rounding = 2
    else:
        return None
    if type(small) is _np.ndarray and small.shape == (2,) and small.dtype == _np.int64:
        small = tuple(small)
    if (
        type(small) is not tuple
        or len(small) != 2
        or type(pos) is not tuple
        or len(pos) != 2
        or type(large[0]) is not int
        or type(large[1]) is not int
        or type(small[0]) not in _ints
        or type(small[1]) not in _ints
        or type(pos[0]) not in _coords
        or type(pos[1]) not in _coords
    ):
        return None
    # PyO3 conversions can decline negative/oversize Python integers.
    try:
        return _native.stamp_intervals(large, small, pos, _modes[mode], rounding)
    except (TypeError, OverflowError):
        return None


@_wraps(_original)
def overlap_slices(
    large_array_shape, small_array_shape, position, mode="partial", *, limit_rounding_method=_ceil
):
    if _SUPPORTED and _enabled():
        pair = _intervals(
            large_array_shape, small_array_shape, position, mode, limit_rounding_method
        )
        if pair is not None:
            (i, j, a, b), (k, end, c, d) = pair
            _record("nddata.overlap_slices", "rust", "intervals")
            return (slice(i, j), slice(k, end)), (slice(a, b), slice(c, d))
    return _original(
        large_array_shape,
        small_array_shape,
        position,
        mode,
        limit_rounding_method=limit_rounding_method,
    )


@_contextmanager
def _scope(photutils=False):
    if not (
        _SUPPORTED
        and _enabled()
        and _threading.current_thread() is _threading.main_thread()
        and _owner.get() is None
        and _ref.overlap_slices is _original
        and _nd.overlap_slices is _original
    ):
        yield
        return
    identity = object()

    def active():
        return (
            _owner.get() is identity
            and _threading.current_thread() is _threading.main_thread()
            and _ref.overlap_slices is scoped
            and _nd.overlap_slices is scoped
        )

    @_wraps(_original)
    def scoped(*args, **kwargs):
        if active():
            return overlap_slices(*args, **kwargs)
        return _original(*args, **kwargs)

    bindings = [
        (_ref, "overlap_slices", _original, scoped),
        (_nd, "overlap_slices", _original, scoped),
    ]
    if photutils:
        import photutils as package

        if package.__version__ == "3.1.1":
            from ._centroid import bindings as extra

            bindings.extend(extra(active, _original, scoped))
    token = _owner.set(identity)
    try:
        for module, name, _, replacement in bindings:
            setattr(module, name, replacement)
        yield
    finally:
        _owner.reset(token)
        for module, name, original, replacement in reversed(bindings):
            if getattr(module, name, None) is replacement:
                setattr(module, name, original)


def __getattr__(name):
    return getattr(_ref, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_ref)))
