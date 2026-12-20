"""Drop-in Astropy WCS utilities with first-pass celestial mapping."""

import threading as _threading
from contextlib import nullcontext as _nullcontext
from functools import wraps as _wraps

from astropy.wcs import utils as _reference

from .._config import acceleration_enabled as _enabled
from .._config import record_dispatch as _record
from .._config import use_backend as _backend
from . import WCS as _Local
from ._axes import proj_plane_pixel_scales as proj_plane_pixel_scales

__all__ = list(_reference.__all__)
_original = _reference.pixel_to_pixel
_local_methods = (_Local._all_pix2world, _Local._all_world2pix)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))


@_wraps(_original, assigned=("__name__", "__qualname__", "__doc__", "__annotations__"))
def pixel_to_pixel(wcs_in, wcs_out, *inputs):
    """Use the ordinary Astropy function outside the complete mapping domain."""
    fn = _reference.pixel_to_pixel
    if (
        len(inputs) != 2
        or not _enabled()
        or fn is not _original
        or _threading.current_thread() is not _threading.main_thread()
    ):
        return fn(wcs_in, wcs_out, *inputs)

    from . import _grid, _mapping

    x, y = inputs
    local = type(wcs_in) is _Local or type(wcs_out) is _Local
    if local and (
        _Local._all_pix2world is not _local_methods[0]
        or _Local._all_world2pix is not _local_methods[1]
        or any(
            getattr(_Local, name, None) is not getattr(_mapping.WCS, name)
            for name in _mapping._METHODS
            if name not in ("_all_pix2world", "_all_world2pix")
        )
    ):
        return fn(wcs_in, wcs_out, x, y)
    # The separate low-level TAN accelerator has a tolerance contract. Here
    # both the reference sample and every projected block must use WCSLIB.
    with _backend("astropy") if local else _nullcontext():
        if (
            fn is _mapping._DIRECT
            and _mapping._plane(x)
            and x.size >= _grid._MIN
            and _grid.ready()
            and _mapping._standard()
            and _mapping._key(wcs_in, wcs_out, x, y, False, local=_Local) is not None
        ):
            result = _grid.project(
                fn, wcs_in, wcs_out, x.reshape(-1), y.reshape(-1), False, _grid.partitions(x.size)
            )
            if result is not None:
                _record("wcs.pixel_to_pixel", "rust", "tiled mapping")
                return _mapping._views(result, x.shape)
        return fn(wcs_in, wcs_out, x, y)
