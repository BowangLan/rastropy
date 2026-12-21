"""Shared runtime requirements for the measured point, event and BLS kernels."""

import functools
import platform
import sys

import astropy
import numpy as np

from ._config import acceleration_enabled

ARM64 = platform.machine().lower() in ("arm64", "aarch64")
# Astropy's ABI3 wheels contract four operations in bls.c. Version alone
# does not identify a source build's contraction settings. See the checks
# and exact instruction sites in docs/benchmarks/arm_timeseries.
_ARM_BLS = {
    "linux": "b5d07f3627a8d06133cd44adaa21ba6f438fdb9bba9c7513125b02f55c009b99",
    "darwin": "36f4d4372b5ea584ec7c7b175baba224a34273a6c78cb1cca97c37bcb40a627c",
}


def runtime_issue():
    """Return the first unsupported runtime condition, or None."""
    if not acceleration_enabled():
        return "acceleration disabled by the selected backend or RASTROPY_DISABLE_ACCELERATION"
    if astropy.__version__ != "7.2.4":
        return "requires Astropy 7.2.4"
    if np.__version__ not in ("2.4.6", "2.5.5"):
        return "requires NumPy 2.4.6 or 2.5.5"
    return None


def blocks_fp_issue(native):
    """Read controls on each calling thread. Never cache the floating-point state."""
    if ARM64:
        probe = getattr(native, "arm_timeseries_fp_supported", None)
        if not probe or not probe():
            return "requires default ARM64 floating-point controls on Linux or macOS"
    elif not native.short_stack_fp_supported():
        return "requires a compatible Linux x86-64 floating-point environment"
    return None


@functools.lru_cache(maxsize=2)
def _binary_matches(path, expected):
    """An imported extension is assumed unchanged for the life of this process."""
    import hashlib

    try:
        with open(path, "rb") as library:
            return hashlib.file_digest(library, "sha256").hexdigest() == expected
    except (OSError, ValueError):
        return False


def arm_bls_issue(native, impl):
    """Only contract operations against a reference binary known to do so."""
    if not ARM64:
        return None
    reason = blocks_fp_issue(native)
    if reason:
        return reason
    path = getattr(impl, "__file__", None)
    expected = _ARM_BLS.get(sys.platform)
    if not expected or type(path) is not str or not _binary_matches(path, expected):
        return "requires a verified Astropy 7.2.4 ARM64 BLS binary"
    return None
