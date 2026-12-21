"""Shared runtime requirements for the measured point, event and BLS kernels."""

import functools
import importlib
import platform
import sys

import astropy
import numpy as np

from . import _TIMESERIES_REFERENCE
from ._config import acceleration_enabled

ARM64 = platform.machine().lower() in ("arm64", "aarch64")
# The build selects the reference. An installed Astropy version cannot
# switch the full package into the two-scope preview or vice versa.
PREVIEW8 = _TIMESERIES_REFERENCE == "8.0.3"
# Astropy's ABI3 wheels contract four operations in bls.c. Version alone
# does not identify a source build's contraction settings. See the checks
# and exact instruction sites in docs/benchmarks/arm_timeseries.
_ARM_BLS = {
    "linux": "b5d07f3627a8d06133cd44adaa21ba6f438fdb9bba9c7513125b02f55c009b99",
    "darwin": "36f4d4372b5ea584ec7c7b175baba224a34273a6c78cb1cca97c37bcb40a627c",
}
if PREVIEW8:
    # Whole-file digests, even where the executable sections are identical.
    # See docs/benchmarks/astropy8_replay/wheels.json for the six wheels.
    _ARM_BLS = {
        "linux": "64ef7050bb253d3d5e04e3d8589cfb6d6dbe3a977d76f2795c1ddfdbfa4420e4",
        "darwin": "d17e511e9dd480a8d4f229b722ab587916b60f80f4192cd5558fbea5d73265fe",
    }
_X86_BLS8 = "a6aad0a3ef569787116319a13ebfef76edfff24165612cdac283004679630b8c"
_BLOCKS8 = "9d922d69ab0836413480f421614d86750eb9bca2012c8542a03bf9df57b8b950"
_BLS_SOURCE8 = {
    "core": "5a56ba45dfcfc7be3f602417d2b72b0296129d475bbe4b107f0b96d2023111a3",
    "methods": "5fbe8cbc64e3b7de7bdde230795078c42edfe50123c38ced5af376d9d211dd22",
}


def runtime_issue():
    """Return the first unsupported runtime condition, or None."""
    if not acceleration_enabled():
        return "acceleration disabled by the selected backend or RASTROPY_DISABLE_ACCELERATION"
    if astropy.__version__ != _TIMESERIES_REFERENCE:
        return f"requires Astropy {_TIMESERIES_REFERENCE}"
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


@functools.lru_cache(maxsize=8)
def _binary_matches(path, expected):
    """Installed modules are assumed unchanged for the life of this process."""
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
        return f"requires a verified Astropy {_TIMESERIES_REFERENCE} ARM64 BLS binary"
    return None


@functools.lru_cache(maxsize=4)
def _source_matches(name, digest):
    try:
        source = getattr(importlib.import_module(name), "__file__", None)
    except ImportError:
        return False
    return type(source) is str and _binary_matches(source, digest)


def blocks_source_issue():
    if not _source_matches("astropy.stats.bayesian_blocks", _BLOCKS8):
        return "requires the verified Astropy 8.0.3 Bayesian Blocks source"
    return None


def bls_issue(native, impl):
    if not PREVIEW8:
        return arm_bls_issue(native, impl)
    if ARM64:
        issue = arm_bls_issue(native, impl)
        if issue:
            return issue
    else:
        issue = blocks_fp_issue(native)
        if issue:
            return issue
        path = getattr(impl, "__file__", None)
        if type(path) is not str or not _binary_matches(path, _X86_BLS8):
            return "requires a verified Astropy 8.0.3 Linux x86-64 BLS binary"
    for name, digest in _BLS_SOURCE8.items():
        if not _source_matches("astropy.timeseries.periodograms.bls." + name, digest):
            return "requires the verified Astropy 8.0.3 BLS sources"
    return None
