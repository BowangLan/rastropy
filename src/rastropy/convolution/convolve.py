"""Canonical deep imports for the existing guarded convolution entry point."""

from importlib import import_module as _import_module

from . import convolve as convolve
from . import convolve_fft as convolve_fft
from . import interpolate_replace_nans as interpolate_replace_nans

_reference = _import_module("astropy.convolution.convolve")
__all__ = list(
    getattr(_reference, "__all__", [n for n in dir(_reference) if not n.startswith("_")])
)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
