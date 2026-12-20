"""Runnable single-open and repeated-read examples, including post-close use."""

import sys
from contextlib import nullcontext

import numpy as np
import pytest
from astropy.io import fits

import rastropy as rt
from examples import fits_open_images as example


@pytest.fixture
def exposures(tmp_path):
    result = []
    for i in (0, 1):
        path = tmp_path / f"exposure {i}.fits"
        values = np.array([0, 1, 32767, 32768, 65535, 3 + i], dtype=np.uint16)
        first = np.arange(24, dtype="f4").reshape(4, 6) + 100 * i
        flags = np.array([0, 256, 255, 257, 65535, 1 + 256 * i], dtype="u2").view("i2")
        fits.HDUList(
            [
                fits.PrimaryHDU(values),
                fits.ImageHDU(first, name="SCI"),
                fits.ImageHDU(),
                fits.ImageHDU(flags),
                fits.ImageHDU(first + 2, name="SCI"),
            ]
        ).writeto(path)
        result.append(path)
    return result


def context(separate, accelerated=True):
    if not accelerated:
        return nullcontext()
    return rt.accelerate_fits_getdata() if separate else rt.accelerate_fits_open()


@pytest.mark.parametrize("separate", (False, True))
@pytest.mark.parametrize("copy", (False, True))
def test_order_headers_and_repeated_index(exposures, separate, copy):
    options = dict(separate=separate, headers=True, copy=copy)
    expected = example.planes(exposures, (4, 1, 4), **options)
    with context(separate):
        result = example.planes(iter(exposures), iter((4, 1, 4)), **options)
        assert example.flag_counts(exposures, separate=separate) == [3, 4]
    for (a, ha), (b, hb) in zip(expected, result, strict=True):
        np.testing.assert_array_equal(a, b, strict=True)
        assert ha.tostring() == hb.tostring()
    assert [a[0, 0] for a, _ in result] == [2, 0, 2, 102, 100, 102]
    # Repeated indexing of one HDU returns the cached objects within one open.
    for i in (0, 1):
        assert (result[0][i] is result[2][i]) is (not separate)
        assert result[0][i] is not result[3][i]
    result[0][0][0, 0] = 9
    result[0][1]["MYTEST"] = True
    assert result[2][0][0, 0] == (2 if separate else 9)
    assert ("MYTEST" in result[2][1]) is (not separate)
    assert fits.getdata(exposures[0], ext=4)[0, 0] == 2


@pytest.mark.parametrize("separate", (False, True))
@pytest.mark.parametrize("accelerated", (False, True))
def test_sum_crop_and_errors(tmp_path, exposures, separate, accelerated):
    result = tmp_path / "sum.fits"
    cube = tmp_path / "cube.fits"
    rows = np.arange(1071, dtype="i2")[:, None]
    cols = np.arange(1100, dtype="i2")[None, :]
    pictures = []
    for i in (0, 1):
        path = tmp_path / f"image{i}.fits"
        fits.HDUList(
            [
                fits.PrimaryHDU(np.zeros(1, dtype="f4")),
                fits.ImageHDU(rows - cols + 7 * i),
            ]
        ).writeto(path)
        pictures.append(path)
    with context(separate, accelerated):
        with pytest.raises(ValueError, match="64 by 64"):
            example.crop_cube([*pictures, exposures[0]], cube, separate=separate)
        with pytest.raises(ValueError, match="shapes differ"):
            example.sum_frames([*exposures, pictures[0]], result, separate=separate)
        assert not cube.exists() and not result.exists()
        example.sum_frames(exposures, result, separate=separate)
        example.crop_cube(pictures, cube, separate=separate)
        for fn, inputs, target in (
            (example.sum_frames, exposures, result),
            (example.crop_cube, pictures, cube),
        ):
            original = target.read_bytes()
            with pytest.raises(OSError, match="already exists"):
                fn(inputs, target, separate=separate)
            assert target.read_bytes() == original
    expected = np.array([0, 2, 65534, 65536, 131070, 7], dtype=">f8")
    np.testing.assert_array_equal(fits.getdata(result), expected, strict=True)
    crop = rows[-64:] - cols[:, -64:]
    expected = np.stack([crop, crop + 7]).astype(">i2")
    np.testing.assert_array_equal(fits.getdata(cube), expected, strict=True)


@pytest.mark.parametrize("separate", (False, True))
def test_cli(exposures, separate, monkeypatch, capsys):
    def invoke(operation, *options):
        argv = [example.__file__, operation, *map(str, exposures), *options]
        if separate:
            argv.append("--getdata")
        monkeypatch.setattr(sys, "argv", argv)
        with context(separate):
            example.main()
        return capsys.readouterr().out.splitlines()

    assert invoke("shapes", "--ext", "1", "--ext", "4") == [
        f"{path} {n} (4, 6) >f4" for path in exposures for n in (1, 4)
    ]
    assert invoke("flags") == [f"{path} {i}" for path, i in zip(exposures, (3, 4), strict=True)]
    with pytest.raises(IndexError):
        invoke("shapes", "--ext", "100")
    for args in (("sum",), ("flags", "--ext", "1"), ("shapes", "--output", "unused")):
        with pytest.raises(SystemExit) as error:
            invoke(*args)
        assert error.value.code == 2
