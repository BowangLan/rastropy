"""Canonical deep statistics exports for the isolated import prototype.

Guarded biweight wrappers; covariance/correlation remain reference objects.
Only this local module owns these bindings; Astropy modules are never modified.
"""

import importlib as _importlib

from .robust import biweight_location as biweight_location
from .robust import biweight_midvariance as biweight_midvariance
from .robust import biweight_scale as biweight_scale

_reference = _importlib.import_module("astropy.stats.biweight")
__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
