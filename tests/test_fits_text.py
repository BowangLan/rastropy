"""Lazy FITS text conversion, writeback, storage and failure parity."""

import io
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import fitsrec
from astropy.table import QTable, Table
from astropy.utils.compat import chararray
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy
from rastropy import _fits_text, _native
from rastropy.table import QTable as FastQTable
from rastropy.table import Table as FastTable

N = 4096
DECODE = ("fits.decode_ascii", "rust", "fixed width")
ENCODE = ("fits.encode_ascii", "rust", "fixed width")
NUMBER = ("fits.ascii_numbers", "rust", "fixed width")
SAVED = (fitsrec.decode_ascii, fitsrec._ascii_encode, fitsrec.FITS_rec._convert_ascii)


def ref(key):
    return (key[0], "astropy", "reference")


def file_image(
    width, words, n=N, *, ascii_format=None, null=None, scale=None, neighbors=True, dim=None
):
    # Set exact bytes *after* header construction to include e.g. embedded
    # NULs, trailing blanks, non-ASCII fields and malformed numeric strings.
    table = fits.TableHDU if ascii_format else fits.BinTableHDU
    parts = [
        fits.Column(
            name="NAME", format=ascii_format or f"{width}A", ascii=bool(ascii_format), dim=dim
        )
    ]
    if neighbors:
        parts = [
            fits.Column(name="PRE", format="A1" if ascii_format else "B", ascii=bool(ascii_format)),
            *parts,
            fits.Column(
                name="POST", format="A2" if ascii_format else "2A", ascii=bool(ascii_format)
            ),
        ]
    hdu = table.from_columns(parts, nrows=n)
    i = 2 if neighbors else 1
    if null is not None:
        hdu.header[f"TNULL{i}"] = null
    if scale is not None:
        hdu.header[f"TSCAL{i}"] = scale
        hdu.header[f"TZERO{i}"] = 3.5
    fill = b" " if ascii_format else b"\0"

    def record(s):
        v = s.ljust(width, fill)
        assert len(v) == width
        return b"X" + v + b"AZ" if neighbors else v

    rows = b"".join(record(words[i % len(words)]) for i in range(n))
    assert len(rows) == hdu.header["NAXIS1"] * n
    return (
        fits.PrimaryHDU().header.tostring().encode()
        + hdu.header.tostring().encode()
        + rows
        + fill * (-len(rows) % 2880)
    )


def array(a):
    return (
        type(a),
        a.dtype,
        a.strides,
        a.shape,
        a.flags.num,
        a.tobytes(),
        type(a.base),
        None if a.base is None else (a.base.dtype, a.base.shape, a.base.strides, a.base.flags.num),
    )


def source(data):
    return data.tobytes(), tuple(data._converted), tuple(c._physical_values for c in data.columns)


def observe(payload, enabled, **options):
    stream = io.BytesIO(payload)
    with warnings.catch_warnings(record=True) as seen, rastropy.capture_dispatch() as calls:
        warnings.simplefilter("always")
        with (
            rastropy.accelerate_fits_text() if enabled else nullcontext(),
            fits.open(stream, **options) as hdus,
        ):
            data = hdus[1].data
            states = [source(data)]
            try:
                a = data["NAME"]
                states.append(source(data))
                b = data.field("name")
                states.extend(
                    [array(a), a is b, np.shares_memory(a, data), repr(a[:3]), source(data)]
                )
                if len(a):
                    states.extend([repr(a[0]), repr(a[-1]), array(a[::17])])
                    if a.dtype.kind == "U":
                        b[0] = "abc"
                        states.extend([array(a), source(data)])
            except Exception as exc:
                states.extend([(type(exc), str(exc)), source(data)])
            states.extend([hdus[1].header.tostring(), stream.tell(), stream.getvalue(), data.names])
    assert stream.closed
    assert (fitsrec.decode_ascii, fitsrec._ascii_encode, fitsrec.FITS_rec._convert_ascii) == SAVED
    return (states, [(x.category, str(x.message)) for x in seen]), calls


def compare(payload, expected, **kw):
    before, baseline = observe(payload, False, **kw)
    actual, calls = observe(payload, True, **kw)
    assert not baseline
    assert actual == before
    assert calls == expected
    return before[0]


@pytest.mark.parametrize("n", [0, 1, 4095, 4096, 4097])
@pytest.mark.parametrize("width", [1, 2, 8, 18, 61])
@pytest.mark.parametrize("neighbors", [True, False])
def test_boundaries(width, n, neighbors):
    image = file_image(
        width, [b"", b" " * width, b"\0" * (width - 1) + b"A"], n, neighbors=neighbors
    )
    compare(image, {DECODE if n >= N else ref(DECODE): 1})


@pytest.mark.parametrize(
    "word", [b"", b"a", b"abc ", b"\t", b"\r\n", b"\x7f", b" a\0b\0", b"\0xxx", b"xy  \t", b" " * 8]
)
def test_nul_space_and_width(word):
    states = compare(file_image(8, [word]), {DECODE: 1})
    assert states[2][0] is chararray
    assert states[2][6] is (np.ndarray if len(word.rstrip(b"\0")) == 8 else type(None))


@pytest.mark.parametrize("index", [0, 1, 4051, 4095])
@pytest.mark.parametrize("flag", [False, True])
def test_high_byte_and_bytes_mode(index, flag):
    vals = [b"abcdefgh"] * N
    vals[index] = b"a\0\xff"
    states = compare(file_image(8, vals), {} if flag else {ref(DECODE): 2}, character_as_bytes=flag)
    assert states[2][1].kind == "S" and states[4]


@pytest.mark.parametrize("dim", ["(4,2)", "(2,2,2)"])
def test_tdim(dim):
    image = file_image(8, [b"45  X   ", b"abc"], dim=dim)
    expected, _ = observe(image, False)
    got, _ = observe(image, True)
    assert got == expected


@pytest.mark.parametrize(
    "fmt,word",
    [
        ("I4", b"-123"),
        ("I6", b" +103"),
        ("I10", b"9999999999"),
        ("I6", b" -7"),
        ("I12", b"-2147483649"),
        ("I20", b"-9223372036854775808"),
        ("F11.5", b" -0.00"),
        ("F11.4", b" .003"),
        ("D21.8", b" 12.345D+02"),
        ("E16.4", b" -2.0e-12"),
        ("E20.6", b"4.94E-324"),
        ("D22.7", b"+3.42D-56"),
    ],
)
@pytest.mark.parametrize("scale", [None, 1.75])
def test_ascii_values_null_and_scale(fmt, word, scale):
    width = int(fmt[1:].split(".")[0])
    payload = file_image(
        width, [word, b"", b" NA", b" 0"], ascii_format=fmt, null="NA", scale=scale
    )
    before = compare(payload, {NUMBER: 1})
    assert before[2][0] is np.ndarray


@pytest.mark.parametrize(
    "fmt,bad",
    [
        ("I6", b"bad"),
        ("I6", b"\t3"),
        ("I20", b"9223372036854775808"),
        ("E12.4", b"1.2.4"),
        ("E12.4", b"nan"),
        ("E12.4", b"1D+999"),
        ("F12.3", b"+inf"),
        ("D12.4", b"\x80"),
        ("D12.4", b"1\0"),
    ],
)
def test_late_ascii_fallback(fmt, bad):
    width = int(fmt[1:].split(".")[0])
    payload = file_image(width, [b"1"] * (N - 1) + [bad], ascii_format=fmt)
    before, _ = observe(payload, False)
    got, calls = observe(payload, True)
    assert got == before
    assert calls[ref(NUMBER)] in (1, 2) and NUMBER not in calls


def edit(original, enabled, invalid=None, checksum=False):
    dst = io.BytesIO()
    history = []
    with rastropy.capture_dispatch() as calls, warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        with (
            rastropy.accelerate_fits_text() if enabled else nullcontext(),
            fits.open(io.BytesIO(original)) as h,
        ):
            a = h[1].data["NAME"]
            history.append(source(h[1].data))
            a[:] = np.resize([" new ", "p\0q", "end   "], len(a))
            if invalid is not None:
                a[invalid] = "xα"
            try:
                h.writeto(dst, checksum=checksum)
            except Exception as exc:
                history.append((type(exc), str(exc)))
            history.extend([source(h[1].data), array(a), dst.tell(), dst.getvalue()])
    return (history, [(x.category, str(x.message)) for x in seen]), calls


@pytest.mark.parametrize("bad", [None, 0, 1, 2032, N - 1])
@pytest.mark.parametrize("word", [b"original", b"short"])
def test_writeback_and_failure_prefix(bad, word):
    image = file_image(8, [word])
    before, _ = edit(image, False, bad)
    actual, calls = edit(image, True, bad)
    assert actual == before
    assert calls == {DECODE: 1, ENCODE if bad is None else ref(ENCODE): 1}
    if bad is not None:
        assert actual[0][1][0] is ValueError
    else:
        with fits.open(io.BytesIO(actual[0][-1])) as h:
            assert h[1].data["NAME"][0] == " new"
            assert np.all(h[1].data["POST"] == "AZ")


@pytest.mark.parametrize("mode", ["readonly", "update", "denywrite", "copyonwrite"])
@pytest.mark.parametrize("memmap", [True, False])
def test_disk_lifecycle(mode, memmap, tmp_path):
    payload = file_image(12, [b"alpha", b"beta"])

    def exercise(fast):
        path = tmp_path / f"{fast}.fits"
        path.write_bytes(payload)
        with (
            rastropy.capture_dispatch() as calls,
            rastropy.accelerate_fits_text() if fast else nullcontext(),
        ):
            with fits.open(path, mode=mode, memmap=memmap) as h:
                a = h[1].data["NAME"]
                a[0] = "changed"
                if mode == "update":
                    h.flush()
                    a[-1] = "second"
                state = (array(a), source(h[1].data), h[1].fileinfo()["filemode"])
        return (state, path.read_bytes(), repr(a[0])), calls

    exp, _ = exercise(False)
    got, calls = exercise(True)
    assert got == exp and calls[DECODE] == 1
    assert bool(calls[ENCODE]) == (mode == "update")


@pytest.mark.parametrize("cls,local", [(Table, FastTable), (QTable, FastQTable)])
@pytest.mark.parametrize("fmt", ["fits", None])
@pytest.mark.parametrize("mode", [None, True, False])
def test_table_entry(cls, local, fmt, mode, tmp_path):
    p = tmp_path / "spec.fits"
    p.write_bytes(file_image(8, [b"QSO  ", b"", b" STAR"]))
    opts = {} if mode is None else {"character_as_bytes": mode}
    expected = cls.read(p, format=fmt, **opts)
    with rastropy.capture_dispatch() as calls:
        t = local.read(p, format=fmt, **opts)
    assert type(t) is local
    assert t.meta == expected.meta and t.colnames == expected.colnames
    for k in t.colnames:
        assert array(t[k]) == array(expected[k])
        assert np.ma.getmaskarray(t[k]).tobytes() == np.ma.getmaskarray(expected[k]).tobytes()
    assert calls == ({DECODE: 2} if mode is False else {})  # NAME and POST


def test_scope_context_alias_and_exception(monkeypatch):
    payload = file_image(5, [b"abcde"])
    alias = fits.open

    def run():
        with rastropy.capture_dispatch() as c, alias(io.BytesIO(payload)) as h:
            assert h[1].data["NAME"][0] == "abcde"
        return c

    assert not run()
    with pytest.raises(RuntimeError, match="restore"), rastropy.accelerate_fits_text():
        with rastropy.accelerate_fits_text():
            assert run() == {DECODE: 1}
        with rastropy.use_backend("astropy"):
            assert not run()
        assert not Context().run(run)
        with ThreadPoolExecutor(1) as worker:
            assert not worker.submit(copy_context().run, run).result()
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        assert not run()
        raise RuntimeError("restore")
    assert SAVED == (fitsrec.decode_ascii, fitsrec._ascii_encode, fitsrec.FITS_rec._convert_ascii)


def test_replaced_method_survives(monkeypatch):
    def replacement(a):
        return SAVED[0](a)

    monkeypatch.setattr(fitsrec, "decode_ascii", SAVED[0])
    with rastropy.accelerate_fits_text():
        fitsrec.decode_ascii = replacement
    assert fitsrec.decode_ascii is replacement


def test_bad_buffers():
    a = np.empty(32, dtype="u1")
    with pytest.raises(ValueError):
        _native.fits_decode(a[:8].reshape(4, 2), a.view("u4"))
    with pytest.raises(ValueError):
        _native.fits_decode(a[:8].reshape(4, 2)[:, ::-1], np.empty(8, "u4"))
    with pytest.raises(ValueError):
        _native.fits_numbers(a[:8].reshape(4, 2)[:, ::-1], "i4", b"")
    assert _native.fits_encode(np.array([0x10000], dtype="u4")) is None


@given(st.lists(st.binary(max_size=13), min_size=1, max_size=14))
@settings(max_examples=40, deadline=None)
def test_arbitrary_octets(words):
    a = np.resize(np.array(words, dtype="S13"), N).view(chararray)
    try:
        refval = SAVED[0](a)
    except UnicodeDecodeError:
        assert _fits_text._decode(a) is None
    else:
        assert array(_fits_text._decode(a)) == array(refval)


def test_single_byte_ascii_numeric():
    compare(file_image(1, [b"1", b" ", b"0"], ascii_format="I1"), {NUMBER: 1})


@pytest.mark.parametrize(
    "marker,entry",
    [
        ("n/a", b"n/a"),
        ("ABCDE", b"ABC"),
        ("NA", b" 42"),
        ("E", b"D"),
        ("D", b"D"),
        ("0", b""),
        ("N/A", b"123"),
    ],
)
def test_marker_order_truncation_and_blank(marker, entry):
    raw = file_image(3, [entry, b"0", b" 1 "], ascii_format="I3", null=marker)
    expected, _ = observe(raw, False)
    got, dispatch = observe(raw, True)
    assert expected == got
    assert dispatch[ref(NUMBER) if marker in ("D", "ABCDE") else NUMBER]


@pytest.mark.parametrize("uppercase", [True, False])
def test_getdata_after_close_and_saved_alias(uppercase, tmp_path):
    get = fits.getdata
    p = tmp_path / "catalog.fits"
    p.write_bytes(file_image(8, [b"QSO", b"STAR"]))
    expected = get(p, 1, upper=uppercase)
    with rastropy.accelerate_fits_text(), rastropy.capture_dispatch() as calls:
        got = get(p, 1, upper=uppercase)
        assert got.dtype == expected.dtype
        assert array(got["NAME"]) == array(expected["NAME"])
        assert got["NAME"] is got.field("NAME")
    assert calls == {DECODE: 2}
    assert source(got) == source(expected)


def test_getdata_preloaded_cache():
    with fits.open(io.BytesIO(file_image(4, [b"ZTF"]))) as h:
        col = h[1].data["NAME"]
        with rastropy.accelerate_fits_text(), rastropy.capture_dispatch() as calls:
            assert h[1].data["name"] is col
            assert h[1].data["POST"][0] == "AZ"
        assert calls == {DECODE: 1}


@pytest.mark.parametrize("name", ["bytes", "unicode"])
def test_codec_input_has_no_overlap_or_negative_output(name):
    a = np.full(N, "a", dtype="U4").view(chararray)
    if name == "bytes":
        out = a.view("S4")[::4]
    else:
        out = np.empty(N, "S4").view(chararray)[::-1]
    assert _fits_text._encode(a, out) is None


def test_alias_restoration_on_external_assignment(monkeypatch):
    monkeypatch.setattr(fitsrec.FITS_rec, "_convert_ascii", SAVED[2])
    with rastropy.accelerate_fits_text():
        fitsrec.FITS_rec._convert_ascii = override = lambda *args: None
    assert fitsrec.FITS_rec._convert_ascii is override
