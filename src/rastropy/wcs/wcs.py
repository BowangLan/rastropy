"""Canonical deep WCS imports sharing the existing public WCS subclass."""

import astropy.wcs.wcs as _reference_module

from . import WCS as WCS

__all__ = list(_reference_module.__all__)


def __getattr__(name):
    return getattr(_reference_module, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference_module)))
