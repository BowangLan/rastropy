"""Keep deep and public imports of the coordinate batch helper consistent."""

from astropy.coordinates import funcs as _reference

from ._batch import concatenate as concatenate
from ._solar import get_sun as get_sun

__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
