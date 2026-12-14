"""Canonical deep operation imports sharing public join/unique functions."""

import astropy.table.operations as _reference_module

from . import join as join
from . import unique as unique
from . import vstack as vstack

__all__ = list(_reference_module.__all__)


def __getattr__(name):
    return getattr(_reference_module, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference_module)))
