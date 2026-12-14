"""Canonical deep imports sharing the existing Rastropy SkyCoord class.

Other public and private names remain original Astropy objects, including base
classes, helpers and registries.  No coordinate source is executed twice.
"""

from astropy.coordinates import sky_coordinate as _reference

from rastropy.coordinates import SkyCoord as SkyCoord  # noqa: PLC0414

__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
