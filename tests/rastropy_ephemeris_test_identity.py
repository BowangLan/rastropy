"""Portable identity checks; release validation supplies the trusted Main digest.

Without that external pin, the existing helper proves origin/continuity only.
No old private artifact digest or private package version is accepted here.
"""

from rastropy_test_identity import assert_runtime_identity

import rastropy
from rastropy import _native


def assert_ephemeris_runtime_identity():
    assert_runtime_identity()
    info = _native.ephemeris_cache_info()
    assert info["crate_version"] == rastropy.__version__
    assert info["debug_assertions"] is False
    assert _native.EphemerisCache.__module__ == "rastropy._native"
