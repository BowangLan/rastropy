"""Public FITS reduction examples, including bit combinations and output collisions."""

import numpy as np
import pytest
from astropy.io import fits

import rastropy as rt
from examples.unsigned_fits import levels, mean_bias, quality_counts
from rastropy import _fits_getdata


def test_quality_word_counts_include_other_flags(tmp_path):
    paths = []
    for i, values in enumerate(([0, 3, 2**31, 2**32 - 1], [1, 0, 1 + 2**31, 5])):
        path = tmp_path / f"dq{i}.fits"
        pixels = np.array([values], dtype="u4")
        fits.HDUList(
            [
                fits.PrimaryHDU(),
                fits.ImageHDU(pixels.astype("f4")),
                fits.ImageHDU(pixels.astype("f4")),
                fits.ImageHDU(pixels, name="DQ"),
            ]
        ).writeto(path)
        paths.append(path)
    ref = quality_counts(paths)
    with rt.accelerate_fits_getdata(unsigned=True), rt.capture_dispatch() as calls:
        assert quality_counts(paths) == ref == [2, 3]
    if _fits_getdata._SUPPORTED:
        assert calls == {("fits.getdata", "rust", "unsigned copy"): 2}


def test_levels_and_mean_match_the_saved_bytes(tmp_path):
    paths = []
    a = np.array([[0, 32767, 65535], [1, 2, 4]], "u2")
    b = np.full_like(a, 65535)
    for i, values in enumerate((a, b, b)):
        path = tmp_path / f"bias{i}.fits"
        fits.writeto(path, values)
        paths.append(path)
    ref, output = tmp_path / "stock.fits", tmp_path / "mean.fits"
    mean_bias(paths, ref)
    expected = levels(paths)
    with rt.accelerate_fits_getdata(unsigned=True):
        assert levels(paths) == expected
        assert expected == [(0, 65535, 98309 / 6)] + [(65535, 65535, 65535.0)] * 2
        mean_bias(paths, output)
        with pytest.raises(OSError, match="already exists"):
            mean_bias(paths, output)
    assert output.read_bytes() == ref.read_bytes()
    np.testing.assert_array_equal(fits.getdata(output), (a.astype("i4") + 2 * 65535) / 3)


def test_failures_leave_no_partial_file(tmp_path):
    a, b, out = (tmp_path / f"{k}.fits" for k in ("a", "b", "out"))
    fits.writeto(a, np.ones((1, 2), dtype="u2"))
    fits.writeto(b, np.ones((2, 1), dtype="u2"))
    with rt.accelerate_fits_getdata(unsigned=True):
        with pytest.raises(ValueError, match="Need at least one"):
            mean_bias([], out)
        with pytest.raises(ValueError, match="shapes differ"):
            mean_bias([a, b], out)
        with pytest.raises(IndexError):
            quality_counts([a])
    assert not out.exists()
