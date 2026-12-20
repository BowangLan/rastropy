"""Local FITS images must retain the entire Astropy pixel view, base and header."""

import contextvars
import gc
import inspect
import io
import mmap
import sys
import warnings
import weakref
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import convenience
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _fits_getdata as impl
from rastropy import _native

ORIGINAL = fits.getdata
SCOPE = rt.accelerate_fits_getdata
ACTIVE = pytest.mark.skipif(not impl._SUPPORTED, reason="qualified image reader only")
FAST = ("fits.getdata", "rust", "image")
HEADER = ("fits.getdata", "rust", "image and header")
SLOW = ("fits.getdata", "astropy", "outside local image domain")
TYPES = ("u1", "i2", "i4", "i8", "f4", "f8")
BLOCK = 2880


def pixels(dtype, shape):
    # Byte patterns include finite values, infinities, signed zeros and NaN payloads.
    dt = np.dtype(dtype).newbyteorder(">")
    a = np.arange(np.prod(shape) * dt.itemsize, dtype=np.uint8).view(dt)
    if dt.kind == "f" and a.size >= 5:
        a[:4] = [0.0, -0.0, -np.inf, np.inf]
        a.view(">" + ("u4" if dt.itemsize == 4 else "u8"))[4] = (
            0x7FC01234 if dt.itemsize == 4 else 0x7FF8000000001234
        )
    return a.reshape(shape)


def write(path, a, primary=True, extra=0):
    hdus = [fits.PrimaryHDU(a)] if primary else [fits.PrimaryHDU(), fits.ImageHDU(a, name="SCI")]
    h = hdus[-1].header
    h["EXPID"] = "first"
    h.append(("EXPID", "again", "duplicate"), end=True)
    h["INSTRUME"] = "Detector"
    h["EXPTIME"] = 12.5
    h["LONGSTR"] = "text" * 60
    h.add_history("reduced")
    for i in range(extra):
        h[f"X{i}"] = i
    fits.HDUList(hdus).writeto(path)


def header_state(h):
    def scalar(v):
        return type(v), v.hex() if type(v) is float else v

    return (
        type(h),
        tuple(vars(h)),
        type(h._cards),
        h._modified,
        tuple((type(c), tuple((k, scalar(v)) for k, v in vars(c).items())) for c in h._cards),
        tuple(
            (type(index), index.default_factory, list(index.items()))
            for index in (h._keyword_indices, h._rvkc_indices)
        ),
    )


def edit(h):
    start = header_state(h)
    exposure = h["EXPTIME"]
    saved = h.copy()
    h["EXPID", 1] = ("new", "replaced")
    h.comments["INSTRUME"] = "camera"
    h.append(("FIRST", exposure))
    del h["EXPTIME"]
    h.add_history("analyzed")
    return start, exposure, header_state(h), h.tostring(), header_state(saved), saved.tostring()


def metadata(a):
    states = []
    while isinstance(a, np.ndarray):
        states.append((type(a), a.dtype, a.dtype.str, a.shape, a.strides, a.flags.num, a.tobytes()))
        a = a.base
    if isinstance(a, mmap.mmap):
        states.append((type(a), len(a), a.tell(), a.closed))
    else:
        states.append(type(a))
    return states


def state(obj):
    if isinstance(obj, tuple):
        return (type(obj), state(obj[0]), header_state(obj[1]), obj[1].tostring())
    if isinstance(obj, np.ndarray):
        return metadata(obj)
    return type(obj), obj


def observe(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        try:
            value = fn(*args, **kwargs)
        except Exception as exc:
            observed = ("error", type(exc), exc.args, str(exc))
        else:
            observed = ("ok", state(value))
    return observed, [(n.category, str(n.message)) for n in notes]


def compare(path, *args, direct=False, **kw):
    baseline = observe(ORIGINAL, path, *args, **kw)
    with rt.capture_dispatch() as log, SCOPE():
        accelerated = observe(fits.getdata, path, *args, **kw)
    assert accelerated == baseline
    route = (HEADER if kw.get("header") is True else FAST) if direct else SLOW
    assert log == ({route: 1} if impl._SUPPORTED else {})
    return baseline


@pytest.mark.parametrize("dtype", TYPES)
@pytest.mark.parametrize("shape", [(7,), (6, 5), (2, 1, 4), (3, 2, 5, 8)])
@pytest.mark.parametrize("mapping", [None, True, False])
@pytest.mark.parametrize("primary", [False, True])
def test_unscaled_arrays_and_headers(tmp_path, dtype, shape, mapping, primary):
    a = pixels(dtype, shape)
    path = tmp_path / "observation.fits"
    write(path, a, primary)
    before = path.read_bytes()
    ext = int(not primary)
    with rt.capture_dispatch() as calls, SCOPE():
        x, h = ORIGINAL(path, ext, header=True, memmap=mapping)
        y, g = fits.getdata(path, ext=ext, header=True, memmap=mapping)
        z = convenience.getdata(str(path), memmap=mapping)
    assert calls == ({FAST: 1, HEADER: 1} if impl._SUPPORTED else {})
    assert metadata(x) == metadata(y) == metadata(z)
    assert type(x) is np.ndarray and x.shape == shape and x.dtype == a.dtype
    assert x.tobytes() == a.tobytes()
    assert edit(h) == edit(g)
    # A writable raw byte view must not change another return or the input.
    assert not np.shares_memory(x, y) and not np.shares_memory(y, z)
    y.view("u1").flat[0] ^= 255
    assert x.tobytes() == z.tobytes() != y.tobytes()
    assert path.read_bytes() == before
    x.view("u1").flat[0] ^= 255
    assert metadata(x) == metadata(y)
    if impl._SUPPORTED:
        if mapping is False:
            assert y.base.flags.owndata and y.base.ndim == 1
        else:
            assert isinstance(y.base.base, mmap.mmap) and y.base.base.size() == len(before)


@pytest.fixture
def sample(tmp_path):
    path = tmp_path / "new image α.fits"
    write(path, pixels("f4", (7, 18)), False)
    return path


@pytest.mark.parametrize(
    "mode",
    ("str", "relative", "path", "subclass", "bytes", "buffer", "opened", "symlink", "missing"),
)
def test_path_forms_and_stream_state(sample, mode, monkeypatch):
    monkeypatch.chdir(sample.parent)

    class Named(str):
        pass

    if mode in ("buffer", "opened"):

        def run(fn):
            with io.BytesIO(sample.read_bytes()) if mode == "buffer" else sample.open("rb") as f:
                outcome = observe(fn, f, 1, header=True)
                return outcome, f.closed, None if f.closed else f.tell()

        expected = run(ORIGINAL)
        with rt.capture_dispatch() as log, SCOPE():
            assert run(fits.getdata) == expected
        assert log == ({SLOW: 1} if impl._SUPPORTED else {})
        return
    link = Path("redirect.fits")
    link.symlink_to(sample)
    path = dict(
        str=str(sample),
        relative=sample.name,
        path=sample,
        subclass=Named(sample),
        bytes=bytes(sample),
        symlink=link,
        missing=Path("lost.fits"),
    )[mode]
    compare(path, 1, header=True, direct=mode in ("str", "relative", "path", "symlink"))


@pytest.mark.parametrize(
    "args,kw",
    [
        ((), dict(ext="SCI")),
        (("SCI", 1), {}),
        ((("SCI", 1),), {}),
        ((), dict(extname="SCI", extver=1)),
        ((0,), {}),
        ((-1,), {}),
        ((False,), {}),
        ((np.int64(1),), {}),
        ((1,), dict(ext=1)),
        ((1, 2), {}),
        ((127,), {}),
        ((128,), {}),
        ((1.0,), {}),
        ((), dict(ext=None)),
        ((), dict(extver=1)),
        ((), dict(memmap=1)),
        ((), dict(lower=True)),
        ((), dict(upper=True)),
        ((), dict(view=np.matrix)),
        ((), dict(view=np.ndarray)),
        ((), dict(header=1)),
        ((), dict(do_not_scale_image_data=True)),
        ((), dict(checksum=True)),
        ((), dict(ignore_missing_end=True)),
        ((), dict(lazy_load_hdus=False)),
        ((), dict(weird_option=0)),
        ((), dict(mode="update")),
    ],
)
def test_unhandled_options_and_failures(sample, args, kw):
    compare(sample, *args, **kw)


@pytest.mark.parametrize("primary", [True, False])
@pytest.mark.parametrize("dtype", ["i1", "u2", "u4", "u8"])
@pytest.mark.parametrize("mapping", [None, False, True])
def test_scaled_arrays_and_strict_mapping(tmp_path, dtype, mapping, primary):
    path = tmp_path / "scaled.fits"
    write(path, pixels(dtype, (2, 3)), primary)
    result = compare(path, memmap=mapping, header=True)
    if mapping:
        assert result[0][0] == "error" and result[0][1] is ValueError


def test_empty_primary_does_not_skip_to_arbitrary_image(tmp_path):
    path = tmp_path / "extension.fits"
    fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(), fits.ImageHDU(pixels("i4", (6,)))]).writeto(
        path
    )
    assert compare(path)[0][0] == "error"
    for n in (0, 1):
        assert compare(path, n)[0][0] == "error"
    compare(path, 2, direct=True)


def test_explicit_images_after_other_payloads(tmp_path):
    path = tmp_path / "multiband.fits"
    table = fits.BinTableHDU.from_columns(
        [fits.Column(name="IND", format="J", array=np.arange(20010, dtype="i4"))]
    )
    fits.HDUList(
        [
            fits.PrimaryHDU(pixels("f8", (10, 5000))),
            table,
            fits.ImageHDU(np.arange(8, dtype="u4")),
            fits.ImageHDU(pixels("f4", (5, 7)), name="flux"),
        ]
    ).writeto(path)
    compare(path, direct=True, header=True)
    compare(path, 1)
    compare(path, 2, header=True)
    compare(path, 3, direct=True, header=True)
    compare(path, ext=3, direct=True, memmap=False)


@pytest.mark.parametrize("additional", [0, 1, 35, 36, 120, 240, 300, 480, 529, 560, 576])
def test_header_block_bound(sample, tmp_path, additional):
    path = tmp_path / "large.fits"
    write(path, pixels("f4", (41, 42)), False, additional)
    with fits.open(path) as hdus:
        n = hdus[1].fileinfo()["datLoc"] - hdus[1].fileinfo()["hdrLoc"]
    compare(path, 1, memmap=False, header=True, direct=n <= 16 * BLOCK)
    compare(path, direct=n <= 16 * BLOCK)


@pytest.mark.parametrize(
    "damage",
    [
        "short",
        "empty",
        "padding",
        "blank",
        "missing",
        "bad_end",
        "wrong_length",
        "zero",
        "five",
        "gzip",
        "checksum",
    ],
)
def test_damaged_or_unhandled_data(sample, damage):
    binary = sample.read_bytes()
    if damage == "short":
        binary = binary[:-1]
    elif damage == "empty":
        binary = b""
    elif damage == "padding":
        binary = binary[:-BLOCK]
    elif damage == "blank":
        i = binary.index(b"EXPTIME =", BLOCK)
        binary = binary[:i] + b"BLANK   =                    0".ljust(80) + binary[i + 80 :]
    elif damage == "missing":
        binary = binary[:BLOCK]
    elif damage == "bad_end":
        start = binary.index(b"END " + b" " * 76, BLOCK)
        binary = binary[:start] + bytes(80) + binary[start + 80 :]
    elif damage == "wrong_length":
        binary = binary.replace(
            b"NAXIS2  =                    7", b"NAXIS2  =                 1000"
        )
    elif damage == "zero":
        fits.PrimaryHDU(np.empty((2, 0), dtype="i4")).writeto(sample, overwrite=True)
        binary = sample.read_bytes()
    elif damage == "five":
        fits.PrimaryHDU(np.zeros((1, 2, 1, 2, 3), dtype="i4")).writeto(sample, overwrite=True)
        binary = sample.read_bytes()
    elif damage == "gzip":
        import gzip

        binary = gzip.compress(binary)
    elif damage == "checksum":
        fits.PrimaryHDU(pixels("i4", (2, 3))).writeto(sample, overwrite=True, checksum=True)
        binary = sample.read_bytes()
    sample.write_bytes(binary)
    compare(sample, header=True, memmap=False, direct=damage == "checksum")


def test_default_fallback_checks_trailing_hdus(sample):
    sample.write_bytes(sample.read_bytes() + b" " * BLOCK)
    compare(sample, header=True)
    compare(sample, 1, direct=True, header=True)
    compare(sample, 0)


@pytest.mark.parametrize("i", [126, 127, 128])
def test_limit_applies_to_visited_hdus(tmp_path, i):
    path = tmp_path / "many.fits"
    hdus = [fits.PrimaryHDU(), fits.ImageHDU(np.array([1], dtype="i4"))]
    hdus.extend(fits.ImageHDU() for _ in range(i - 2))
    hdus.append(fits.ImageHDU(np.array([i], dtype="i4")))
    fits.HDUList(hdus).writeto(path)
    compare(path, 1, direct=True)
    compare(path, i, direct=i < 128)
    compare(path, direct=i < 128)


@ACTIVE
@pytest.mark.parametrize("mapping", [None, True, False])
def test_result_lifetime_and_replacement(sample, tmp_path, mapping):
    other = tmp_path / "different.fits"
    old = ORIGINAL(sample).copy()
    write(other, pixels("f8", (3, 5, 8)))
    new = ORIGINAL(other).copy()
    with SCOPE(), rt.capture_dispatch() as log:
        a, h = fits.getdata(sample, header=True, memmap=mapping)
        raw = weakref.ref(a.base)
        saved = weakref.ref(h)
        a[0, 0] = -11
        h["INSTRUME"] = "changed"
        b, g = fits.getdata(sample, header=True, memmap=mapping)
        assert b.tobytes() == old.tobytes()
        assert g["INSTRUME"] == "Detector"
        other.replace(sample)
        c = fits.getdata(sample, memmap=mapping)
        assert c.tobytes() == new.tobytes()
        sample.unlink()
        with pytest.raises(FileNotFoundError):
            fits.getdata(sample)
    assert log == {HEADER: 2, FAST: 1, SLOW: 1}
    assert b.tobytes() == old.tobytes() and c.tobytes() == new.tobytes()
    assert a[0, 0] == -11 and h["INSTRUME"] == "changed"
    del a, h
    gc.collect()
    assert raw() is None and saved() is None


@ACTIVE
def test_context_boundaries_and_threads(sample):
    expected = ORIGINAL(sample).tobytes()

    def read():
        with rt.capture_dispatch() as calls:
            assert fits.getdata(sample).tobytes() == expected
        return dict(calls)

    with pytest.raises(LookupError, match="done"), SCOPE():
        inner = fits.getdata
        assert inner is convenience.getdata and inner is not ORIGINAL
        assert inspect.signature(ORIGINAL) == inspect.signature(inner)
        with SCOPE():
            assert fits.getdata is inner and read() == {FAST: 1}
        assert contextvars.Context().run(read) == {SLOW: 1}
        with rt.use_backend("astropy"):
            assert read() == {SLOW: 1}
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(read).result() == {SLOW: 1}
            assert pool.submit(contextvars.copy_context().run, read).result() == {SLOW: 1}
        with rt.capture_dispatch() as calls:
            assert ORIGINAL(sample).tobytes() == expected
        assert not calls
        raise LookupError("done")
    assert fits.getdata is convenience.getdata is ORIGINAL
    with rt.capture_dispatch() as log:
        assert inner(sample).tobytes() == expected
    assert log == {SLOW: 1}
    with rt.use_backend("astropy"), SCOPE():
        assert fits.getdata is ORIGINAL


@ACTIVE
def test_do_not_overwrite_third_party_bindings(sample, monkeypatch):
    sentinel = object()

    def replacement(*args, **kwargs):
        return sentinel

    with monkeypatch.context() as m:
        m.setattr(fits, "getdata", replacement)
        with SCOPE():
            assert fits.getdata(sample) is sentinel
            assert convenience.getdata is ORIGINAL
    with monkeypatch.context() as m:
        m.setattr(convenience, "getdata", ORIGINAL)
        with SCOPE(), rt.capture_dispatch() as log:
            convenience.getdata = replacement
            assert fits.getdata(sample).tobytes() == ORIGINAL(sample).tobytes()
        assert log == {SLOW: 1}
        assert convenience.getdata is replacement and fits.getdata is ORIGINAL
    assert convenience.getdata is ORIGINAL


@ACTIVE
def test_live_dependencies_and_data_reader(sample, monkeypatch):
    expected = ORIGINAL(sample).tobytes()
    old = impl._FILE.readarray
    seen = []

    def read(self, *args, **kwargs):
        seen.append(self)
        return old(self, *args, **kwargs)

    with SCOPE(), rt.capture_dispatch() as log:
        for obj, key, new in (
            (_native, "fits_image_hdu", None),
            (_native, "fits_cards", None),
            (impl._FILE, "readarray", read),
            (
                impl._IMAGE,
                "_get_scaled_image_data",
                lambda self, *args: np.zeros((7, 18), dtype=">f4"),
            ),
        ):
            with monkeypatch.context() as m:
                m.setattr(obj, key, new)
                assert fits.getdata(sample).tobytes() == ORIGINAL(sample).tobytes()
        assert len(seen) == 2 and all(f.closed for f in seen)
        assert fits.getdata(sample).tobytes() == expected
    assert log == {SLOW: 4, FAST: 1}


@ACTIVE
@pytest.mark.parametrize(
    "config", ["use_memmap", "enable_uint", "lazy_load_hdus", "strip_header_whitespace"]
)
def test_settings(sample, config):
    with fits.conf.set_temp(config, False), SCOPE():
        assert fits.getdata is ORIGINAL
    with SCOPE(), rt.capture_dispatch() as log:
        with fits.conf.set_temp(config, False):
            assert metadata(fits.getdata(sample)) == metadata(ORIGINAL(sample))
        assert fits.getdata(sample).tobytes() == ORIGINAL(sample).tobytes()
    assert log == {SLOW: 1, FAST: 1}


@ACTIVE
def test_file_closes_on_read_error(sample, monkeypatch):
    descriptors = []

    class BadFile(impl._FILE):
        def readarray(self, *args, **kwargs):
            descriptors.append(self)
            raise OSError("read failed")

    with monkeypatch.context() as m:
        m.setattr(impl, "_FILE", BadFile)
        with pytest.raises(OSError, match="read failed"):
            impl._load(sample, (1, None), False)
    assert len(descriptors) == 1 and descriptors[0].closed and descriptors[0]._file.closed


def test_supported_build_and_aliases():
    if impl.info._SUPPORTED:
        assert impl._SUPPORTED
    assert sys.modules["astropy.io.fits"].getdata is ORIGINAL


@given(
    dtype=st.sampled_from(TYPES),
    axes=st.lists(st.integers(1, 12), min_size=1, max_size=4),
    primary=st.booleans(),
    mapping=st.sampled_from([True, False, None]),
    header=st.booleans(),
    extra=st.integers(0, 480),
    explicit=st.booleans(),
)
@settings(max_examples=54, deadline=None)
def test_generated_images(dtype, axes, primary, mapping, header, extra, explicit):
    shape = tuple(axes)
    with TemporaryDirectory() as out:
        path = Path(out) / "generated.fits"
        write(path, pixels(dtype, shape), primary, extra)
        args = (int(not primary),) if explicit else ()
        compare(path, *args, direct=True, header=header, memmap=mapping)


def test_missing_extend_only_with_one_complete_hdu(tmp_path):
    path = tmp_path / "single.fits"
    write(path, pixels("f4", (3, 2)))
    raw = path.read_bytes()
    i = raw.index(b"EXTEND  =")
    first = raw[:i] + b"COMMENT standalone image".ljust(80) + raw[i + 80 :]
    path.write_bytes(first)
    compare(path, header=True, direct=True)
    compare(path, 0, header=True, direct=True)
    with SCOPE():
        assert "EXTEND" not in fits.getdata(path, header=True)[1]
    secondary = tmp_path / "more.fits"
    write(secondary, pixels("u1", (5,)), primary=False)
    path.write_bytes(first + secondary.read_bytes()[BLOCK:])
    compare(path, header=True)
    compare(path, 1, header=True)
    with SCOPE():
        assert fits.getdata(path, header=True)[1]["EXTEND"]


def test_record_valued_hubble_fields(tmp_path):
    # HST cards store one distortion parameter per occurrence of a raw key.
    path = tmp_path / "camera.fits"
    science = fits.ImageHDU(pixels("f4", (109, 92)), name="SCI")
    for version, key in enumerate(("D2IM1", "D2IM2", "DP1", "DP2"), 1):
        for name, value in (("EXTVER", version), ("NAXES", 2), ("AXIS.1", 1), ("AXIS.2", 2)):
            card = fits.Card.fromstring(f"{key:<8}= '{name}: {value}' / field".ljust(80))
            science.header.append(card)
    fits.HDUList([fits.PrimaryHDU(), science]).writeto(path)
    compare(path, header=True, direct=True)
    compare(path, 1, header=True, direct=True)
    x = ORIGINAL(path, 1, header=True)[1]
    with SCOPE():
        y = fits.getdata(path, 1, header=True)[1]
    assert x["DP1.NAXES"] == y["DP1.NAXES"] == 2
    assert x["DP2.EXTVER"] == y["DP2.EXTVER"] == 4
    for h in (x, y):
        h["D2IM1.AXIS.2"] = 1
        del h["DP1.NAXES"]
    assert header_state(x) == header_state(y)
    assert x.tostring() == y.tostring()


def test_passive_checksum_is_not_verification(tmp_path):
    path = tmp_path / "instrument.fits"
    fits.PrimaryHDU(pixels("f4", (24, 90))).writeto(path, checksum=True)
    with path.open("r+b") as f:
        f.seek(2880)
        f.write(b"bad!")
    compare(path, header=True, direct=True)
    assert compare(path, checksum=True, header=True)[1]
    compare(path, checksum=False)


def headerlet(compress="F", length=2 * BLOCK):
    lines = [
        "XTENSION= 'HDRLET  '",
        "BITPIX  =                    8",
        "NAXIS   =                    1",
        f"NAXIS1  = {length:20}",
        "PCOUNT  =                    0",
        "GCOUNT  =                    1",
        f"COMPRESS= {compress:>20}",
        "EXTNAME = 'HDRLET  '",
        "EXTVER  =                    1",
        "END",
    ]
    header = "".join(s.ljust(80) for s in lines).ljust(BLOCK).encode()
    # A headerlet may contain cards that would be invalid in the enclosing file.
    return header + (b"SIMPLE  =                    F" + bytes(2 * BLOCK - 30))


@pytest.mark.parametrize("case", ["full", "compressed", "unaligned", "short", "unknown"])
def test_only_skip_valid_headerlet(sample, tmp_path, case):
    opaque = headerlet("T" if case == "compressed" else "F", 2 * BLOCK - int(case == "unaligned"))
    if case == "short":
        opaque = opaque[: 2 * BLOCK]
    if case == "unknown":
        opaque = opaque.replace(b"HDRLET  ", b"UNKNOWN ")
    sample.write_bytes(sample.read_bytes() + opaque)
    compare(sample, 1, direct=True, header=True)
    compare(sample, direct=case == "full", header=True)
    if case == "full":
        compare(sample, 2, header=True)
        other = tmp_path / "after.fits"
        write(other, pixels("i8", (3, 6)), primary=False)
        sample.write_bytes(sample.read_bytes() + other.read_bytes()[BLOCK:])
        compare(sample, 3, direct=True, header=True)
        compare(sample, direct=True)
        with rt.capture_dispatch() as calls, rt.accelerate_fits_info():
            assert fits.info(sample, False) == impl.info._ORIGINAL(sample, False)
        if impl.info._SUPPORTED:
            assert calls == {("fits.info", "astropy", "outside local summary domain"): 1}
