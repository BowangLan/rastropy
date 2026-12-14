"""Preserve original zero bits and near-zero residuals through TAN fallback."""

import astropy.wcs as reference
import numpy as np
import pytest
from rastropy_test_identity import package_runtime_identity  # noqa: F401

from rastropy import capture_dispatch
from rastropy.wcs import WCS

N = 8192


def models(origin, inverse):
    result = []
    for cls in (WCS, reference.WCS):
        wcs = cls(naxis=2)
        wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
        wcs.wcs.crval = [180.0, 0.0]
        # WCSLIB's FITS pixel is CRPIX; origin0 subtracts one on return.
        wcs.wcs.crpix = [float(1 - origin), float(1 - origin)] if inverse else [32.0, 64.0]
        wcs.wcs.cdelt = [-0.25, 0.25]
        wcs.wcs.set()
        result.append(wcs)
    return result


@pytest.mark.parametrize("origin", [0, 1])
@pytest.mark.parametrize("inverse", [False, True])
def test_reference_point_bits_and_input_roundtrip(origin, inverse):
    candidate, original = models(origin, inverse)
    row = [180.0, 0.0] if inverse else [31.0 + origin, 63.0 + origin]
    coordinates = np.tile(np.array([row], dtype=np.float64), (N, 1))
    reference_coordinates = coordinates.copy()
    method = "all_world2pix" if inverse else "all_pix2world"
    expected = getattr(original, method)(reference_coordinates, origin)
    if inverse:
        # WCSLIB can retain tiny nonzero inverse residuals even at CRVAL.
        # Preserve those bits as well as zeros; do not normalize the output.
        assert np.all(np.abs(expected) < 1e-6)
    else:
        assert np.all(expected[:, 1] == 0.0)
    with capture_dispatch() as audit:
        actual = getattr(candidate, method)(coordinates, origin)
    np.testing.assert_array_equal(actual.view(np.uint64), expected.view(np.uint64))
    np.testing.assert_array_equal(
        coordinates.view(np.uint64), reference_coordinates.view(np.uint64)
    )
    assert actual.flags.owndata and actual.base is None
    assert any(backend == "astropy" for (_, backend, _) in audit)
    assert not any(backend == "rust" for (_, backend, _) in audit)
