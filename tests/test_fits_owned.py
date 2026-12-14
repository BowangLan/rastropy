"""Differential checks of private buffer decoding under accelerate_fits."""

import io
import warnings
from contextlib import nullcontext

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import getdata
from astropy.io.fits.hdu.image import _ImageBaseHDU

from rastropy import _native, accelerate_fits, capture_dispatch, use_backend

READ = ("fits.scale", "rust", "private read")


def array(a):
    return (type(a), a.dtype.str, a.shape, a.strides, a.flags.num, a.base is None, a.tobytes())


def snapshot(h):
    return (
        h._data_loaded,
        h._modified,
        h.header._modified,
        h.header.tostring(),
        h._bitpix,
        h._bscale,
        h._bzero,
        h._file.tell(),
        h._file.closed,
    )


def compare(fn, expect):
    def exercise(ctx):
        with ctx, warnings.catch_warnings(record=True) as seen, capture_dispatch() as calls:
            warnings.simplefilter("always")
            try:
                result = fn()
            except (OSError, ValueError, IndexError, TypeError) as e:
                result = (type(e), str(e))
        return (result, [(x.category, str(x.message)) for x in seen]), calls

    before = vars(_ImageBaseHDU)["_get_scaled_image_data"]
    ref, none = exercise(nullcontext())
    got, hits = exercise(accelerate_fits())
    assert vars(_ImageBaseHDU)["_get_scaled_image_data"] is before
    assert got == ref and not none
    assert bool(hits[READ]) == expect
    with use_backend("astropy"):
        alt, nohits = exercise(accelerate_fits())
        assert alt == ref and not nohits
    return got


@pytest.mark.parametrize("dtype", ["i1", "u2", "u4", "u8", ">u2", ">u4", ">u8"])
@pytest.mark.parametrize("shape", [(128,), (4096,), (17, 257), (3, 31, 79), (1, 2, 6, 12, 8, 5)])
@pytest.mark.parametrize("ext", [0, 1])
def test_private_file(tmp_path, dtype, shape, ext):
    path = tmp_path / "sample.fits"
    a = (
        np.random.default_rng(250)
        .integers(0, 256, np.prod(shape) * np.dtype(dtype).itemsize, dtype="u1")
        .view(dtype)
        .reshape(shape)
    )
    a.flat[:2] = [np.iinfo(dtype).min, np.iinfo(dtype).max]
    if ext:
        fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(a)]).writeto(path)
    else:
        fits.writeto(path, a)
    content = path.read_bytes()

    def run():
        x, h = getdata(path, ext, header=True, memmap=False)
        assert np.array_equal(x, a)
        with fits.open(path, memmap=False) as hdus:
            hd = hdus[ext]
            start = snapshot(hd)
            cut = hd.section[...]
            step = snapshot(hd)
            y = hd.data
            end = snapshot(hd)
            assert y is hd.data and np.array_equal(a, y)
            assert y.flags.owndata and not np.shares_memory(y, cut)
            details = (array(x), h.tostring(), start, array(cut), step, array(y), end)
            x.fill(0)
            y.fill(1)
        assert hd._file.closed and path.read_bytes() == content
        return details

    result, warn = compare(run, a.nbytes >= 4096)
    assert len(result) == 7 and not warn


@pytest.mark.parametrize(
    "kind", ["gzip", "memory", "update", "memmap", "strict", "blank", "signed", "raw", "float"]
)
def test_do_not_reuse(tmp_path, kind):
    a = np.arange(65536, dtype="u2").reshape(256, 256)
    path = tmp_path / ("trial.fits.gz" if kind == "gzip" else "trial.fits")
    h = fits.PrimaryHDU(a.astype("i2") if kind == "signed" else a)
    if kind == "blank":
        h.header["BLANK"] = 0
    h.writeto(path)
    raw = path.read_bytes()

    def read():
        source = io.BytesIO(raw) if kind == "memory" else path
        mm = {"memmap": None, "strict": True}.get(kind, False)
        with fits.open(
            source,
            memmap=mm,
            mode="update" if kind == "update" else "readonly",
            do_not_scale_image_data=kind == "raw",
            uint=kind != "float",
        ) as hdus:
            return array(hdus[0].data)

    compare(read, False)


@pytest.mark.parametrize("cut", [1, 2880, 4608])
def test_truncated_file(tmp_path, cut):
    p = tmp_path / "short.fits"
    fits.writeto(p, np.ones(8192, dtype="u2"))
    data = p.read_bytes()[:-cut]
    p.write_bytes(data)

    def read():
        return array(getdata(p, memmap=False))

    compare(read, len(data) >= 2880 + 16384)


def test_override_and_raw_safety(tmp_path):
    a = np.arange(65536, dtype="u2")
    path = tmp_path / "raw.fits"
    fits.writeto(path, a)

    def run():
        with fits.open(path, memmap=False) as records:
            h = records[0]
            buf = h._get_raw_data(a.shape, "i2", h._data_offset)
            h._get_raw_data = lambda *args: buf
            snapshot = buf.tobytes()
            out = h.data
            assert np.array_equal(out, a) and buf.tobytes() == snapshot
            return array(out)

    compare(run, False)


@pytest.mark.parametrize("width", [1, 2, 4, 8])
def test_decode_all_bytes(width):
    x = np.arange(65536, dtype=">u2").view("u1").copy()
    before = x.copy()
    _native.fits_decode_owned(x, width)
    expected = before.reshape(-1, width)
    expected[:, 0] ^= 128
    assert x.tobytes() == expected[:, ::-1].tobytes()
    x.flags.writeable = False
    with pytest.raises(ValueError):
        _native.fits_decode_owned(x, width)


@pytest.mark.parametrize(
    "a,width",
    [
        (np.zeros(16, "u1"), 3),
        (np.zeros(17, "u1"), 2),
        (np.zeros(32, "u1")[::2], 2),
        (np.zeros(0, "u1"), 1),
    ],
)
def test_decode_invalid(a, width):
    with pytest.raises(ValueError):
        _native.fits_decode_owned(a, width)
    assert not a.any()
