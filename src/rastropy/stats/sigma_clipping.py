"""Canonical deep statistics exports for the isolated import prototype.

Global clipping wrappers; the SigmaClip classes remain reference classes.
Only this local module owns these bindings; Astropy modules are never modified.
"""

import importlib as _importlib

from . import sigma_clip as sigma_clip
from . import sigma_clipped_stats as sigma_clipped_stats

_reference = _importlib.import_module("astropy.stats.sigma_clipping")
__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
