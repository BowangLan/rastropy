"""Canonical deep statistics exports for the isolated import prototype.

Histogram wrappers; width rules and private helpers remain reference objects.
Only this local module owns these bindings; Astropy modules are never modified.
"""

import importlib as _importlib

from ._histogram import calculate_bin_edges as calculate_bin_edges
from ._histogram import histogram as histogram

_reference = _importlib.import_module("astropy.stats.histogram")
__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
