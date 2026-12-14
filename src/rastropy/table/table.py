"""Canonical deep table imports sharing the existing public accelerators.

Classes retain their existing ``rastropy.table`` definitions and serialization
identity. Other attributes are the original Astropy objects.
"""

import astropy.table.table as _reference_module

from . import QTable as QTable
from . import Table as Table

__all__ = list(
    getattr(
        _reference_module,
        "__all__",
        [name for name in vars(_reference_module) if not name.startswith("_")],
    )
)


def __getattr__(name):
    return getattr(_reference_module, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference_module)))
