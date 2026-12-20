"""Shared runtime requirements for the measured point, event and BLS kernels."""

import astropy
import numpy as np

from ._config import acceleration_enabled


def runtime_issue():
    """Return the first unsupported runtime condition, or None."""
    if not acceleration_enabled():
        return "acceleration disabled by the selected backend or RASTROPY_DISABLE_ACCELERATION"
    if astropy.__version__ != "7.2.4":
        return "requires Astropy 7.2.4"
    if np.__version__ not in ("2.4.6", "2.5.5"):
        return "requires NumPy 2.4.6 or 2.5.5"
    return None
