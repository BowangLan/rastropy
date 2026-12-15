"""Offline consumer test with changing science values and fixed WCS grids."""

import sys

import astropy
import numpy as np
import pytest
from astropy.wcs import WCS

import rastropy as r


@pytest.mark.skipif(
    sys.platform != "linux" or astropy.__version__ != "7.2.4" or np.__version__ != "2.5.5",
    reason="locked WCS reuse profile",
)
@pytest.mark.parametrize("projection", ["SIN", "TAN"])
def test_new_flux_reuses_only_geometry(projection):
    pytest.importorskip("reproject")
    from reproject import reproject_interp
    from reproject.mosaicking import reproject_and_coadd

    def model(kind, x):
        w = WCS(naxis=2)
        w.wcs.ctype = ["RA---" + kind, "DEC--" + kind]
        w.wcs.crval = [275.19, -16.17]
        w.wcs.cdelt = [-1 / 3600, 1 / 3600]
        w.wcs.crpix = [x, 79.5]
        return w

    def pipeline():
        rng = np.random.default_rng(269)
        tiles = [(rng.standard_normal((160, 170)), model(projection, x)) for x in (84.5, 112.25)]
        target = model("TAN", 130.5)

        def combine():
            return reproject_and_coadd(
                tiles, target, shape_out=(160, 240), reproject_function=reproject_interp
            )

        first = combine()
        tiles[0][0][20:70, 30:90] += 2
        second = combine()
        tiles[1][1].wcs.crpix[0] += 7.75
        return first, second, combine()

    expected = pipeline()
    assert not np.array_equal(expected[0][0], expected[1][0])
    assert np.array_equal(expected[0][1], expected[1][1])
    assert not np.array_equal(expected[1][1], expected[2][1])
    with r.reuse_wcs_transforms() as scope:
        actual = pipeline()
        assert scope.hits >= 8 and scope.stores >= 8
    assert scope.restored and scope.retained_bytes == 0
    for pair, reference in zip(actual, expected, strict=True):
        for a, b in zip(pair, reference, strict=True):
            assert type(a) is type(b)
            assert (a.shape, a.strides, a.dtype) == (b.shape, b.strides, b.dtype)
            assert (a.flags.writeable, a.flags.owndata) == (b.flags.writeable, b.flags.owndata)
            assert a.tobytes() == b.tobytes()
