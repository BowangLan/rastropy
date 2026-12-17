"""Astropy NDData classes and guarded array resampling."""

from astropy import nddata as _reference
from astropy.nddata import *  # noqa: F403

from rastropy._compat import cache_loaded_aliases as _cache_aliases

from . import blocks as blocks
from . import utils as utils
from ._prepare import prepare_ccd_image as prepare_ccd_image
from .blocks import block_reduce as block_reduce
from .blocks import block_replicate as block_replicate
from .utils import overlap_slices as overlap_slices

_cache_aliases(_reference)
__all__ = [name for name in dir(_reference) if not name.startswith("_")]


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
