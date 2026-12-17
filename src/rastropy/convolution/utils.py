"""Keep package and deep imports of discretize_model on the same implementation."""

from astropy.convolution import utils as _reference

from . import discretize_model as discretize_model

__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
