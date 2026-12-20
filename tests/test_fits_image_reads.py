"""End-to-end examples, including path and output errors before and after opening."""

import numpy as np
import pytest
from astropy.io import fits

import rastropy as rt
from examples.fits_image_reads import add_frames, crop_cube, flag_counts, images, science_chips


@pytest.fixture
def paths(tmp_path):
    collection = []
    for i in range(3):
        path = tmp_path / f"chip_{i}.fits"
        frame = np.arange(110, dtype="f4").reshape(10, 11) + i / 2
        flags = np.array([0, 256, 255, 257, 65535, 1 + i], dtype="u2").view("i2")
        fits.HDUList(
            [
                fits.PrimaryHDU(),
                fits.ImageHDU(frame),
                fits.ImageHDU(),
                fits.ImageHDU(flags),
                fits.ImageHDU(np.zeros((3, 4), dtype="i4")),
            ]
        ).writeto(path)
        collection.append(path)
    return collection


def test_shapes_counts_and_lifetime(paths):
    original = images(paths, ext=1)
    assert flag_counts(paths) == [3] * 3
    with rt.accelerate_fits_getdata():
        assert flag_counts(paths) == [3] * 3
        rows = images(paths, header=True)
        first, second = science_chips(paths[0])
    assert [r[0].tobytes() for r in rows] == [x.tobytes() for x in original]
    assert [r[1]["BITPIX"] for r in rows] == [-32] * 3
    assert first.tobytes() == original[0].tobytes() and second.shape == (3, 4)
    assert not second.any()


@pytest.mark.parametrize("fn,kw", [(add_frames, {}), (crop_cube, dict(x=5, y=4, half=3))])
def test_exact_output_and_no_overwrite(paths, tmp_path, fn, kw):
    ref = tmp_path / "reference.fits"
    out = tmp_path / "output.fits"
    fn(paths, ref, **kw)
    with rt.accelerate_fits_getdata():
        assert fn(iter(paths), out, **kw) is None
        with pytest.raises(OSError, match="already exists"):
            fn(paths, out, **kw)
    assert ref.read_bytes() == out.read_bytes()
    arr = np.asarray(images(paths))
    expected = arr.sum(axis=0, dtype="f8") if fn is add_frames else arr[:, 1:7, 2:8]
    actual = fits.getdata(out)
    np.testing.assert_array_equal(actual, expected)
    assert actual.dtype.str == (">f8" if fn is add_frames else ">f4")


@pytest.mark.parametrize("x,y,h", [(0, 4, 1), (6, 0, 1), (5, 6, 0), (10, 4, 2), (2, 10, 2)])
def test_must_fit_every_image(paths, tmp_path, x, y, h):
    out = tmp_path / "invalid.fits"
    with rt.accelerate_fits_getdata(), pytest.raises(ValueError, match="Window must fit"):
        crop_cube(paths, out, x=x, y=y, half=h)
    assert not out.exists()


def test_missing_and_misaligned_input(paths, tmp_path):
    out = tmp_path / "sum.fits"
    other = tmp_path / "other.fits"
    with rt.accelerate_fits_getdata(), pytest.raises(FileNotFoundError):
        add_frames([*paths, other], out)
    assert not out.exists()
    fits.PrimaryHDU(np.zeros(11, dtype="i4")).writeto(other)
    with rt.accelerate_fits_getdata(), pytest.raises(ValueError, match="Image shapes differ"):
        add_frames([*paths, other], out)
    assert not out.exists()
