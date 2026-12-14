"""Canonical downsampling import; other helpers retain their Astropy identity."""

from astropy.timeseries import downsample as _reference

from rastropy.timeseries import aggregate_downsample as aggregate_downsample

__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
