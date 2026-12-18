"""Canonical deep statistics exports for the isolated import prototype.

MAD and bootstrap wrappers. Other statistical utilities remain reference objects.
Only this local module owns these bindings; Astropy modules are never modified.
"""

import importlib as _importlib

from . import bootstrap as bootstrap
from . import mad_std as mad_std
from . import median_absolute_deviation as median_absolute_deviation

_reference = _importlib.import_module("astropy.stats.funcs")
__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
