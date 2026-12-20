"""FITS pseudo-unsigned pixel words, owned arrays, lazy headers and strict mappings."""

import io
import os
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import convenience
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _fits_getdata as direct
from rastropy import _native

ORIGINAL = fits.getdata
ACTIVE = pytest.mark.skipif(not direct._SUPPORTED, reason="qualified FITS stack only")
PRIVATE = ("fits.getdata", "rust", "unsigned private read")
COPIED = ("fits.getdata", "rust", "unsigned copy")
PLAIN = ("fits.getdata", "rust", "image")
SLOW = ("fits.getdata", "astropy", "outside local image domain")
BLOCK = 2880
TYPES = ("u2", "u4", "u8")


def write(path, a, primary=True):
    hd = [fits.PrimaryHDU(a)] if primary else [fits.PrimaryHDU(), fits.ImageHDU(a, name="DQ")]
    h = hd[-1].header
    h["OBJECT"] = "test object"
    h["EXPID"] = "A"
    h.append(("EXPID", "B"), end=True)
    h["LONGSTR"] = "calibrated " * 20
    h.add_history("saved as FITS")
    fits.HDUList(hd).writeto(path)
    return path


def header_state(h):
    return (
        type(h),
        tuple(vars(h)),
        h._modified,
        tuple(
            (type(card), tuple((k, type(v), repr(v)) for k, v in vars(card).items()))
            for card in h._cards
        ),
        tuple(
            (type(d), d.default_factory, list(d.items()))
            for d in (h._keyword_indices, h._rvkc_indices)
        ),
    )


def changed(h):
    before = header_state(h)
    obj = h["OBJECT"]
    expected = h.copy()
    h["EXPID", 1] = ("edit", "changed")
    h.comments["BSCALE"] = "retained"
    h.add_history("converted to physical unsigned pixels")
    del h["OBJECT"]
    return before, obj, header_state(h), h.tostring(), expected.tostring()


def storage(a):
    return type(a), a.shape, a.dtype.str, a.strides, a.flags.num, type(a.base), a.tobytes()


def observe(fn, path, *args, **kw):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            result = fn(path, *args, **kw)
            if type(result) is tuple:
                a, h = result
                record = storage(a), header_state(h), h.tostring(), header_state(h)
            else:
                record = storage(result)
            response = ("ok", record)
        except Exception as exc:
            response = ("error", type(exc), exc.args, str(exc))
    return response, [(e.category, str(e.message)) for e in w]


def compare(path, *args, expected=SLOW, **kw):
    ref = observe(ORIGINAL, path, *args, **kw)
    with rt.capture_dispatch() as log, rt.accelerate_fits_getdata(unsigned=True):
        got = observe(fits.getdata, path, *args, **kw)
    assert got == ref
    assert log == ({expected: 1} if direct._SUPPORTED else {})
    assert fits.getdata is convenience.getdata is ORIGINAL
    return ref


def pattern(dtype, shape):
    a = np.random.default_rng(376).integers(0, np.iinfo(dtype).max, shape, dtype=dtype)
    half = 1 << (a.itemsize * 8 - 1)
    a.flat[: min(6, a.size)] = [0, 1, half - 1, half, half + 1, 2 * half - 1][: a.size]
    return a


@pytest.mark.parametrize("dtype", TYPES)
@pytest.mark.parametrize(
    "shape", ((1,), (1, 1), (1, 7), (11, 1, 3), (2, 1, 1, 1), (32, 11), (31, 23, 4), (2, 5, 7, 4))
)
@pytest.mark.parametrize("primary", [False, True])
@pytest.mark.parametrize("mapping", [None, False, True])
def test_unsigned_fits_words_and_independent_headers(tmp_path, dtype, shape, primary, mapping):
    data = pattern(dtype, shape)
    p = write(tmp_path / "星团.fits", data, primary)
    seen = p.read_bytes()
    ext = 0 if primary else 1
    kw = {"memmap": mapping, "header": True}
    name = PRIVATE if mapping is False else COPIED
    ref = compare(p, ext, expected=SLOW if mapping else name, **kw)
    if mapping:
        assert ref[0][:2] == ("error", ValueError)
        assert "Cannot load a memory-mapped image" in ref[0][3]
        return
    assert ref[0][0] == "ok"
    stock, h = ORIGINAL(p, **kw)
    with rt.capture_dispatch() as log, rt.accelerate_fits_getdata(unsigned=True):
        actual, g = fits.getdata(str(p), **kw)
        other = convenience.getdata(p, ext=ext, memmap=mapping)
    assert log == ({name: 2} if direct._SUPPORTED else {})
    assert storage(stock) == storage(actual) == storage(other)
    assert type(actual) is np.ndarray and actual.base is None and actual.flags.owndata
    assert actual.flags.writeable and actual.flags.c_contiguous and actual.dtype.isnative
    assert actual.dtype == data.dtype and actual.tobytes() == data.tobytes()
    assert changed(h) == changed(g)
    actual.view("u1").flat[0] ^= 0x80
    assert other.tobytes() == stock.tobytes() != actual.tobytes()
    assert p.read_bytes() == seen
    p.unlink()
    assert other.tobytes() == data.tobytes()


@pytest.mark.parametrize("mapping", [False, None])
def test_every_uint16_bit_pattern_in_storage_order(tmp_path, mapping):
    p = tmp_path / "all.fits"
    values = np.arange(65536, dtype=np.uint16)
    write(p, values.reshape(256, 256))
    raw = np.frombuffer(p.read_bytes(), dtype=">u2", offset=BLOCK, count=65536)
    np.testing.assert_array_equal(raw, values ^ 32768)
    compare(p, header=True, memmap=mapping, expected=PRIVATE if mapping is False else COPIED)
    with rt.accelerate_fits_getdata(unsigned=True):
        np.testing.assert_array_equal(fits.getdata(p, memmap=mapping).ravel(), values, strict=True)


def card(path, index, value):
    with path.open("r+b") as stream:
        stream.seek(index * 80)
        stream.write(value.ljust(80).encode("ascii"))


def replace_scale(path, scale, zero, extra=None):
    content = path.read_bytes()
    for key, value in (("BSCALE", scale), ("BZERO", zero)):
        i = content.index(key.ljust(8).encode()) // 80
        card(path, i, f"{key:<8}= {value:>20} / test" if value is not None else "COMMENT replaced")
    if extra is not None:
        card(path, content.index(b"OBJECT  ") // 80, extra)


@pytest.mark.parametrize(
    "value", ("1", "1.", "1.0", "1.0000000000000000", "1.0000000E+00", "1E+00")
)
@pytest.mark.parametrize("zero", ("32768", "32768.", "32768.000000000000", "32768.000E+00"))
def test_exact_float_spelling_and_primed_detector_filter(tmp_path, value, zero):
    path = write(tmp_path / "frame.fits", pattern("u2", (12, 23)))
    replace_scale(path, value, zero, "FILTER  = 'g'      '            / Filter description")
    compare(path, 0, expected=COPIED, header=True)
    with rt.accelerate_fits_getdata(unsigned=True):
        _, h = fits.getdata(path, header=True)
    _, g = ORIGINAL(path, header=True)
    assert h["FILTER"] == g["FILTER"] == "g'"
    assert h["BZERO"] == g["BZERO"] == 32768
    assert h["BSCALE"] == g["BSCALE"] == 1
    assert header_state(h) == header_state(g)


@pytest.mark.parametrize(
    ("scale", "zero", "extra"),
    [
        ("1", "0", None),
        ("2", "32768", None),
        ("1", "32767", None),
        ("1.0000000000000001", "32768", None),
        ("0.9999999999999999", "32768", None),
        ("1", "32768.000000000001", None),
        ("1", "3276.8E+01", None),
        ("+1", "32768", None),
        ("1", "0032768", None),
        ("1", "2147483648", None),
        ("1", None, None),
        (None, "32768", None),
        ("1", "32768", "BLANK   =                   -1"),
        ("1", "32768", "BSCALE  =                    1"),
        ("1", "32768", "BZERO   =                32768"),
        ("1", "32768", "FILTER  = 'g'      'X"),
    ],
)
def test_rejected_scales_have_original_behavior(tmp_path, scale, zero, extra):
    p = write(tmp_path / "scaled.fits", pattern("u2", (33, 35)))
    replace_scale(p, scale, zero, extra)
    for mapping in (True, False, None):
        compare(p, header=True, memmap=mapping)


@ACTIVE
def test_composite_file_skips_pseudo_planes_without_changing_plain_views(tmp_path):
    p = tmp_path / "multi.fits"
    data = [pattern(k, (32, 63)) for k in TYPES]
    raw = np.arange(2016, dtype="i2").reshape(32, 63)
    hdus = [
        fits.PrimaryHDU(),
        *(fits.ImageHDU(a, name=f"IM{i}") for i, a in enumerate(data)),
        fits.ImageHDU(raw),
    ]
    fits.HDUList(hdus).writeto(p, checksum=True)
    compare(p, header=True, expected=COPIED)
    for i in range(1, 4):
        compare(p, i, header=True, memmap=False, expected=PRIVATE)
        compare(p, ext=i, memmap=True)
    for mapping in (None, True, False):
        compare(p, 4, memmap=mapping, expected=PLAIN)
    compare(p, 5)
    compare(p, "IM1")
    compare(p, uint=False)
    compare(p, ext=2, ignore_blank=True)
    compare(p, ext=3, do_not_scale_image_data=True)
    compare(p, ext=1, checksum=True)
    compare(p, ext=3, scale_back=False, header=True)


@ACTIVE
def test_observable_failures_stream_positions_and_disabled_backend(tmp_path):
    data = pattern("u2", (10, 12))
    p = write(tmp_path / "test.fits", data)
    blob = p.read_bytes()
    for mode in (0, 3):
        streams = [io.BytesIO(blob), io.BytesIO(blob)]
        for stream in streams:
            stream.seek(mode)
        standard = observe(ORIGINAL, streams[0], header=True)
        with rt.capture_dispatch() as hits, rt.accelerate_fits_getdata(unsigned=True):
            got = observe(fits.getdata, streams[1], header=True)
        assert standard == got and hits == {SLOW: 1}
        assert streams[0].closed == streams[1].closed
        if not streams[0].closed:
            assert streams[0].tell() == streams[1].tell()
            assert streams[0].getvalue() == streams[1].getvalue() == blob
    compare(p, 1, ext=1)
    compare(p, ext=-1)
    compare(p, memmap=1)
    compare(p, ext=np.int32(0))
    compare(p, view=list)
    compare(p, header=1)
    compare(p, 1, 1)
    compare(p, memmap=np.bool_(True))
    for value in (1, 0, "yes", None, np.bool_(True)):
        with pytest.raises(TypeError, match="unsigned must be a bool"):
            with rt.accelerate_fits_getdata(unsigned=value):
                pass
    assert fits.getdata is ORIGINAL
    for size in (0, 79, BLOCK - 1, BLOCK, BLOCK + 103, len(blob) - 1):
        p.write_bytes(blob[:size])
        compare(p, header=True)
    p.unlink()
    compare(p)


@ACTIVE
def test_context_changes_aliases_and_fresh_pixels(tmp_path, monkeypatch):
    p = tmp_path / "fresh.fits"
    one = pattern("u4", (3, 8))
    two = np.bitwise_not(one)
    write(p, one)
    alias = fits.getdata
    with rt.accelerate_fits_getdata(), rt.capture_dispatch() as seen:
        outer = fits.getdata
        with rt.accelerate_fits_getdata(unsigned=True):
            assert fits.getdata is outer
            assert np.array_equal(fits.getdata(p), one)
        assert seen == {SLOW: 1}
    with pytest.raises(RuntimeError, match="end"), rt.capture_dispatch() as calls:
        with rt.accelerate_fits_getdata(unsigned=True):
            inner = fits.getdata
            a = fits.getdata(p)
            with rt.accelerate_fits_getdata():
                assert fits.getdata is inner
                b = fits.getdata(p, memmap=False)
            replacement = write(tmp_path / "new.fits", two)
            os.replace(replacement, p)
            c = fits.getdata(p)
            assert a.tobytes() == b.tobytes() == one.tobytes()
            assert c.tobytes() == two.tobytes()
            assert alias(p).tobytes() == c.tobytes()
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert pool.submit(copy_context().run, inner, p).result().tobytes() == c.tobytes()
            with rt.use_backend("astropy"):
                assert inner(p).tobytes() == c.tobytes()
            with monkeypatch.context() as m:
                m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
                assert inner(p).tobytes() == c.tobytes()
            with fits.conf.set_temp("enable_uint", False):
                assert storage(inner(p)) == storage(alias(p))
            raise RuntimeError("end")
    assert fits.getdata is alias is convenience.getdata is ORIGINAL
    assert calls[COPIED] == 2 and calls[PRIVATE] == 1
    assert calls[SLOW] == 4
    with rt.capture_dispatch() as hits:
        assert np.array_equal(inner(p), two)
        assert hits == {SLOW: 1}


@ACTIVE
@pytest.mark.parametrize("key", ["fits_unsigned_hdu", "fits_pixels", "fits_decode_owned"])
def test_late_binding_changes_and_exception_restoration(tmp_path, monkeypatch, key):
    p = write(tmp_path / "hi.fits", pattern("u8", (16, 17)))

    def unexpected(*args):
        raise AssertionError("changed native binding")

    with rt.accelerate_fits_getdata(unsigned=True), rt.capture_dispatch() as seen:
        with monkeypatch.context() as m:
            m.setattr(_native, key, unexpected)
            assert storage(fits.getdata(p)) == storage(ORIGINAL(p))
        assert np.array_equal(fits.getdata(p), ORIGINAL(p))
    assert seen == {SLOW: 1, COPIED: 1}
    with monkeypatch.context() as m:
        m.setattr(fits, "getdata", ORIGINAL)
        with rt.accelerate_fits_getdata(unsigned=True):
            fits.getdata = unexpected
        assert fits.getdata is unexpected and convenience.getdata is ORIGINAL


@ACTIVE
@pytest.mark.parametrize("mapping", [None, False])
def test_conversion_failure_closes_descriptor(tmp_path, monkeypatch, mapping):
    p = write(tmp_path / "file.fits", pattern("u2", (7, 5)))
    captured = []

    def fail(f, shape, dtype, offset):
        captured.append(f)
        raise OSError("conversion failed")

    monkeypatch.setattr(direct, "_unsigned_image", fail)
    with (
        pytest.raises(OSError, match="conversion failed"),
        rt.accelerate_fits_getdata(unsigned=True),
    ):
        fits.getdata(p, memmap=mapping)
    assert len(captured) == 1 and captured[0]._file.closed and fits.getdata is ORIGINAL


@ACTIVE
def test_large_plan_limits_before_opening_pixel_storage():
    def header(n):
        h = fits.Header()
        for key, v in (
            ("SIMPLE", True),
            ("BITPIX", 16),
            ("NAXIS", 1),
            ("NAXIS1", n),
            ("EXTEND", True),
            ("BSCALE", 1),
            ("BZERO", 32768),
        ):
            h[key] = v
        return h.tostring().encode("ascii")

    for count in (2**29 - 1, 2**29, 2**29 + 1):
        h = header(count)
        size = BLOCK + ((count * 2 + BLOCK - 1) // BLOCK) * BLOCK
        plan = _native.fits_unsigned_hdu(h, size, True)
        assert plan == (size, BLOCK, (16, [count], True))

        class Prefix(io.BytesIO):
            def read(self, n):
                block = super().read(n)
                return block.ljust(n, b"\0")

        found = direct._locate(Prefix(h), size, 0, False, unsigned=True)
        assert (found is None) == (count > 2**29)


@settings(derandomize=True, deadline=None, max_examples=72)
@given(
    dtype=st.sampled_from(TYPES),
    shape=st.lists(st.integers(1, 12), min_size=1, max_size=4).map(tuple),
    primary=st.booleans(),
    header=st.booleans(),
    mapping=st.sampled_from([None, True, False]),
    explicit=st.booleans(),
    seed=st.integers(min_value=0, max_value=2**32 - 1),
)
def test_generated_inputs(dtype, shape, primary, header, mapping, explicit, seed):
    with TemporaryDirectory() as folder:
        dt = np.dtype(dtype)
        raw = np.random.default_rng(seed).bytes(int(np.prod(shape)) * dt.itemsize)
        a = np.frombuffer(raw, dtype=dt).copy().reshape(shape)
        path = write(Path(folder) / "data.fits", a, primary)
        args = (int(not primary),) if explicit else ()
        name = SLOW if mapping else (PRIVATE if mapping is False else COPIED)
        compare(path, *args, expected=name, header=header, memmap=mapping)
