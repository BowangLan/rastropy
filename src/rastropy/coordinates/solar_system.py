"""Match public coordinate imports while keeping the original ephemeris state."""

from astropy.coordinates import solar_system as _reference

from ._solar import get_body as get_body

__all__ = list(_reference.__all__)


def __getattr__(name):
    return getattr(_reference, name)


def __dir__():
    return sorted(set(globals()) | set(dir(_reference)))
