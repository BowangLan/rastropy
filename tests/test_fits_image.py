"""Public FITS operations, state transitions and failure paths against Astropy."""

import io
import struct
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.io import fits
from astropy.io.fits import Header, ImageHDU, PrimaryHDU, getdata, getheader, writeto
from astropy.io.fits.hdu.base import _ValidHDU
from astropy.nddata import CCDData, StdDevUncertainty

import rastropy as ra
from rastropy import _native


@pytest.fixture(autouse=True)
def freeze_clock(monkeypatch):
    monkeypatch.setattr(_ValidHDU, "_get_timestamp", lambda self: "2000-03-01T00:01:02")


def compare(f):
    def run(scope):
        with scope, warnings.catch_warnings(record=True) as records, ra.capture_dispatch() as calls:
            warnings.simplefilter("always")
            result = f()
        return (
            result,
            [(w.category, str(w.message), w.filename, w.lineno) for w in records],
        ), calls

    expected, old = run(nullcontext())
    actual, new = run(ra.accelerate_fits())
    assert old == {} and actual == expected
    return actual[0], {k for k, backend, _ in new if backend == "rust"}


def check(data, start=0):
    total = int(start) + sum(x for (x,) in struct.iter_unpack(">I", data + bytes(-len(data) % 4)))
    return 0 if not total else 1 + (total - 1) % 0xFFFFFFFF


def array(a):
    return type(a), a.dtype.str, a.shape, a.strides, a.flags.num, type(a.base), a.tobytes()


def state(hdu):
    return (
        hdu._data_loaded,
        hdu._modified,
        hdu.header._modified,
        hdu.header.tostring(),
        hdu._bitpix,
        hdu._bzero,
        hdu._bscale,
        hdu._blank,
        hdu._checksum_valid,
        hdu._datasum_valid,
    )


DTYPES = ("u1", "i1") + tuple(
    bo + kind for bo in "<>" for kind in ("u2", "u4", "u8", "i2", "i4", "i8", "f4", "f8")
)


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize("ext", [False, True])
@pytest.mark.parametrize("readonly", [False, True])
def test_image_roundtrip(dtype, ext, readonly):
    # Arbitrary bit patterns cover NaN payloads, infinities, endpoints and signed zeros.
    base = np.random.default_rng(123).bytes(8193 * np.dtype(dtype).itemsize)

    def exercise():
        a = np.frombuffer(base, dtype).copy()
        if a.dtype.kind == "f":
            a[:5] = [np.inf, -np.inf, np.nan, -0.0, 0.0]
        else:
            a[:4] = [np.iinfo(dtype).min, np.iinfo(dtype).max, 0, 1]
        a.flags.writeable = not readonly
        before = array(a)
        hdu = (ImageHDU if ext else PrimaryHDU)(a)
        hdu.header["OBJECT"] = "M 17"
        buf = io.BytesIO()
        hdu.writeto(buf, checksum=True)
        assert array(a) == before and hdu.data is a
        full = buf.getvalue()
        assert check(full) == 0xFFFFFFFF
        with fits.open(io.BytesIO(full), memmap=False, checksum=True) as hdus:
            h = hdus[int(ext)]
            first = state(h)
            assert h.verify_checksum() == 1
            section = array(h.section[1:7001])
            second = state(h)
            out = h.data
            assert out is h.data
            assert out.tobytes() == a.astype(out.dtype).tobytes()
            # Astropy removes BZERO and BSCALE on signed byte access.
            assert h.verify_datasum() == 1 and h.verify_checksum() == int(dtype != "i1")
            assert check(full[h._data_offset :]) == int(h.header["DATASUM"])
            return (full, first, section, second, state(h), array(out), state(hdu), array(a))

    _, calls = compare(exercise)
    pseudo = dtype == "i1" or dtype[1:2] == "u"
    assert {"fits.header", "fits.checksum", "fits.datasum"} <= calls
    assert ("fits.write" in calls) == ("fits.scale" in calls) == pseudo


@pytest.mark.parametrize("size", [0, 1, 15, 2047, 2048, 2049, 8193, 65536])
def test_public_unsigned(size):
    a = np.arange(size, dtype=np.uint16)

    def exercise():
        buf = io.BytesIO()
        writeto(buf, a, checksum=True)
        data = buf.getvalue()
        h = getheader(io.BytesIO(data))
        out = getdata(io.BytesIO(data))
        assert np.array_equal(a, out)
        return data, h.tostring(), array(out)

    _, calls = compare(exercise)
    assert ("fits.scale" in calls) == ("fits.write" in calls) == (size >= 2048)


@pytest.mark.parametrize("seed", [0, 1, np.uint32(2**31), 2**32 - 1])
def test_ones_complement(seed):
    hdu = PrimaryHDU()
    for n in (*range(20), 4095, 4096, 4097, 8191):
        for blob in (bytes(n), b"\xff" * n, np.random.default_rng(n).bytes(n)):
            raw = np.frombuffer(blob, "u1")
            result, calls = compare(lambda: hdu._compute_checksum(raw, seed))
            assert type(result) is np.uint32 and result == check(blob, seed)
            assert calls == {"fits.checksum"}


def failed(call):
    try:
        call()
    except Exception as exc:
        return type(exc), str(exc)
    raise AssertionError("unexpected success")


@pytest.mark.parametrize("seed", [-1, 1 << 32, "wrong"])
def test_invalid_seed(seed):
    _, calls = compare(
        lambda: failed(lambda: PrimaryHDU()._compute_checksum(np.arange(8, dtype="u1"), seed))
    )
    assert not calls


@pytest.mark.parametrize("damage", [0, 1, 2])
def test_verification_failures(damage):
    s = io.BytesIO()
    writeto(s, np.arange(8193, dtype="u2"), Header({"OBJECT": "M 17"}), checksum=True)
    b = bytearray(s.getvalue())
    if damage:
        b[3000 if damage == 1 else b.index(b"M 17") + 2] ^= 2

    def exercise():
        with fits.open(io.BytesIO(b), checksum=True) as hdus:
            h = hdus[0]
            initial = state(h)
            h.data
            return initial, h.verify_datasum(), h.verify_checksum(), state(h)

    value, calls = compare(exercise)
    assert value[1:3] == (int(damage != 1), int(damage == 0))
    assert "fits.checksum" in calls


@pytest.mark.parametrize(
    "option", ["blank", "blank0", "ignore", "uint", "fraction", "strict", "float8"]
)
def test_scaling_fallback(tmp_path, option):
    path = tmp_path / "exposure.fits"
    h = PrimaryHDU(np.arange(8192, dtype="u2"))
    if option.startswith("blank"):
        h.header["BLANK"] = 0 if option == "blank0" else -32768
    if option in ("fraction", "float8"):
        h = PrimaryHDU(np.arange(8192, dtype="u1"))
        h.header["BZERO"] = -128.0 if option == "float8" else 1.25
    h.writeto(path)

    def exercise():
        with fits.open(
            path,
            memmap=option == "strict",
            uint=option != "uint",
            do_not_scale_image_data=option == "ignore",
        ) as hs:
            first = state(hs[0])
            value = (
                failed(lambda: hs[0].data) if option in ("strict", "float8") else array(hs[0].data)
            )
            return first, value, state(hs[0])

    _, calls = compare(exercise)
    assert "fits.scale" not in calls


def test_update_close_and_file_errors(tmp_path):
    path = tmp_path / "image.fits"

    def exercise():
        path.unlink(missing_ok=True)
        missing = failed(lambda: getdata(path))
        a = np.arange(16384, dtype="u2").reshape(128, 128)
        writeto(path, a, checksum=True)
        collision = failed(lambda: writeto(path, a))
        index = failed(lambda: getheader(path, 5))
        with fits.open(path, mode="update", memmap=False, checksum=True) as hdus:
            h = hdus[0]
            before = state(h)
            h.data[23, 42] = 65535
            h.header["OBJECT"] = "M 17"
            mid = state(h)
        assert getdata(path)[23, 42] == 65535
        return missing, collision, index, before, mid, path.read_bytes(), state(h)

    _, calls = compare(exercise)
    assert {"fits.write", "fits.scale", "fits.header"} <= calls


def test_ccddata_extensions():
    def exercise():
        a = np.arange(16384, dtype="u2").reshape(128, 128)
        ccd = CCDData(a, unit=u.adu, mask=(a % 7 == 0), uncertainty=StdDevUncertainty(a**0.5))
        sink = io.BytesIO()
        ccd.write(sink, format="fits", checksum=True)
        out = CCDData.read(io.BytesIO(sink.getvalue()), format="fits", checksum=True)
        return (
            sink.getvalue(),
            out.header.tostring(),
            out.unit,
            array(out.data),
            array(out.mask),
            type(out.uncertainty),
            array(out.uncertainty.array),
        )

    _, calls = compare(exercise)
    assert {"fits.header", "fits.write", "fits.scale", "fits.datasum"} <= calls


def header_state(h):
    return (
        type(h),
        h._modified,
        [vars(c).copy() for c in h._cards],
        dict(h._keyword_indices),
        dict(h._rvkc_indices),
    )


@pytest.mark.parametrize(
    "image",
    [
        "DP1     = 'AXIS.1: 1'",
        "HIERARCH ESO DET CHIP = 'A'",
        "OBJECT  = 'one&'".ljust(80) + "CONTINUE  'two&'".ljust(80) + "CONTINUE  'three'",
        "CONTINUE  'abc'",
        "KEY     = 'AXIS.1: 4.5' / val",
        "COMMENT two",
        "HISTORY first",
        "",
        "END     =                    1",
        "END",
        "lower   = 'text'",
        "odd card",
        "SIMPLE  =                    T",
        "OBJ_NAME= 'short'",
        "BAD=A   =                   32",
        "HIERARCH= 'period'",
        "HIERARCH Anything With Spaces = 1",
        "KEY     = '12: 3'",
    ],
)
@pytest.mark.parametrize("as_bytes", [True, False])
def test_header_cards(image, as_bytes):
    pieces = [
        image,
        "OBJECT  = 'abc'",
        "OBJECT  = 'abc'",
        "COMMENT x",
        "HISTORY y",
        " ".ljust(80),
        "END",
        "NEVER   =                    1",
    ]
    text = "".join(x.ljust(80) for x in pieces).ljust(2880)

    def exercise():
        header = Header.fromstring(text.encode() if as_bytes else text)
        before = header_state(header)
        assert "NEVER" not in header
        header["NEW"] = 4
        return before, header.tostring(), header_state(header)

    _, calls = compare(exercise)
    assert calls == {"fits.header"}


@pytest.mark.parametrize(
    "data,sep",
    [
        ("KEY=3", ""),
        ("K=5\nEND\n" * 160, "\n"),
        (bytes(2880), ""),
        (("A" * 2879 + "é"), ""),
        (b" " * 2879, ""),
    ],
)
def test_header_decline(data, sep):
    _, calls = compare(lambda: header_state(Header.fromstring(data, sep=sep)))
    assert not calls


@pytest.mark.parametrize("layout", ["strided", "unaligned", "metadata", "fortran", "subclass"])
def test_alternate_layouts(layout):
    a = np.arange(8192, dtype="u2").reshape(64, 128)

    class Image(np.ndarray):
        pass

    a = {
        "strided": a[:, ::2],
        "unaligned": np.frombuffer(b"\0" + a.tobytes(), dtype="u2", offset=1).reshape(a.shape),
        "metadata": a.view(np.dtype("u2", metadata={"key": 3})),
        "fortran": a.T,
        "subclass": a.view(Image),
    }[layout]

    def exercise():
        buf = io.BytesIO()
        writeto(buf, a, checksum=True)
        return buf.getvalue(), array(a)

    _, calls = compare(exercise)
    assert calls.isdisjoint({"fits.write", "fits.datasum"})


def test_ownership_and_restore(monkeypatch):
    a = PrimaryHDU(np.arange(4096, dtype="u4"))

    def routes(fn):
        with ra.capture_dispatch() as c:
            fn()
        return bool(c)

    old = (Header.fromstring, PrimaryHDU._calculate_datasum, PrimaryHDU._compute_checksum)
    with pytest.raises(RuntimeError, match="stop"), ra.accelerate_fits():
        saved = a._calculate_datasum
        with ra.accelerate_fits():
            assert routes(saved)
        with ra.use_backend("astropy"):
            assert not routes(saved)
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert not routes(saved)
        with ThreadPoolExecutor(1) as pool:
            assert not pool.submit(copy_context().run, routes, saved).result()
        with monkeypatch.context() as m:
            m.setattr(_native, "fits_image_sum", None)
            assert not routes(saved)
        raise RuntimeError("stop")
    assert old == (Header.fromstring, PrimaryHDU._calculate_datasum, PrimaryHDU._compute_checksum)
    assert not routes(saved)


def test_external_replacement():
    original = vars(Header)["fromstring"]
    replacement = classmethod(lambda cls, data, sep="": cls())
    try:
        with ra.accelerate_fits():
            Header.fromstring = replacement
        assert vars(Header)["fromstring"] is replacement
    finally:
        Header.fromstring = original


def test_pixel_buffers_reject_without_writing():
    a = np.arange(32, dtype=np.uint8)
    for x, y, w in (
        (a, a, 1),
        (a[:-2], a[2:], 2),
        (a[::2], a[1::2], 1),
        (a, a.copy(), 3),
        (a, a[:-1].copy(), 2),
        (a, np.frombuffer(bytes(32), np.uint8), 1),
    ):
        before = y.tobytes()
        with pytest.raises(ValueError):
            _native.fits_pixels(x, y, w, True, True)
        assert y.tobytes() == before
    for x, w in ((a, 3), (a[:-1], 2), (a[::2], 1)):
        with pytest.raises(ValueError):
            _native.fits_image_sum(x, w, True, True, 0)
