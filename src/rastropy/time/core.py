"""Canonical deep imports sharing the existing Rastropy Time class.

All other names are the original Astropy objects.  This module does not execute
Astropy source under a second namespace or register any additional formats.
"""

from astropy.time import core as _reference

from rastropy.time import Time as Time  # noqa: PLC0414

__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
