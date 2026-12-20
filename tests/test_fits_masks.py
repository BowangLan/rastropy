"""FITS numeric masks on byte-packed data, including lazy columns and table edits."""

import io
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import connect
from astropy.table import MaskedColumn, QTable, Table
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _fits_masks as masks
from rastropy import _fits_valid as valid
from rastropy import _native

READ = ("fits.table_read", "rust", "numeric masks")
ORIGINAL = connect.read_table_fits
F32 = [0, 1, 0x7F7FFFFF, 0x7F800000, 0x7F800001, 0x7FC00000, 0x7FFFFFFF]
F64 = [
    0,
    1,
    0x7FEFFFFFFFFFFFFF,
    0x7FF0000000000000,
    0x7FF0000000000001,
    0x7FF8000000000000,
    0x7FFFFFFFFFFFFFFF,
]


def values(component, size):
    raw = F32 if component == 4 else F64
    signed = raw + [x | (1 << (8 * component - 1)) for x in raw]
    return np.resize(np.array(signed, f">u{component}"), size)


@pytest.mark.parametrize("width,pair", [(4, False), (4, True), (8, False), (8, True)])
@pytest.mark.parametrize("repeat", [1, 2, 7, 16])
@pytest.mark.parametrize("n", [1, 7, 8, 9, 4097])
def test_packed_mask_bit_order_nan_payloads_and_unaligned_fields(width, pair, repeat, n):
    dt = np.dtype(f">c{2 * width}" if pair else f">f{width}")
    bundle = dt.itemsize * repeat
    stride = 3 + bundle + 2
    raw = np.zeros((n, stride), "u1")
    words = values(width, n * repeat * (1 + pair))
    raw[:, 3:-2] = words.view("u1").reshape(n, bundle)
    expected = np.isnan(words.view(dt)).ravel()
    before = raw.tobytes()
    raw.flags.writeable = False
    (bits,) = _native.fits_numeric_masks(raw.ravel(), stride, [(3, bundle, width, pair)])
    if expected.any():
        np.testing.assert_array_equal(bits, np.packbits(expected), strict=True)
        assert not np.shares_memory(bits, raw)
    else:
        assert bits is None
    assert raw.tobytes() == before


@settings(max_examples=96, derandomize=True, deadline=None)
@given(
    component=st.sampled_from([4, 8]),
    pair=st.booleans(),
    n=st.integers(1, 4200),
    repeat=st.integers(1, 9),
    prefix=st.integers(0, 15),
    seed=st.integers(0, 2**32 - 1),
)
def test_raw_words_generated_masks(component, pair, n, repeat, prefix, seed):
    rng = np.random.default_rng(seed)
    step = component * (1 + pair)
    size = step * repeat
    stride = prefix + size + 1
    raw = np.frombuffer(rng.bytes(n * stride), dtype="u1")
    field = np.ndarray((n, repeat), f">{'c' if pair else 'f'}{step}", raw, prefix, (stride, step))
    expected = np.isnan(field)
    (result,) = _native.fits_numeric_masks(raw, stride, [(prefix, size, component, pair)])
    if expected.any():
        np.testing.assert_array_equal(result, np.packbits(expected), strict=True)
    else:
        assert result is None


def test_bad_native_input_declines_without_modifying_raw():
    raw = np.arange(64, dtype="u1")
    before = raw.tobytes()
    ok = (0, 8, 4, True)
    for buf in (raw[::2], raw[::-1], raw[:0], raw[:63]):
        assert _native.fits_numeric_masks(buf, 8, [ok]) is None
    for spec in ([], [ok, ok], [(0, 4, 8, False)], [(0, 8, 8, True)], [(1, 8, 4, False)]):
        assert _native.fits_numeric_masks(raw, 8, spec) is None
    assert raw.tobytes() == before


def fixture(n=4099, *, ext="SOURCES", extra=False, fresh=False, badunit=False):
    index = np.arange(n, dtype="i4")
    flags = index.copy()
    flags[1::19] = -1
    f = np.resize(np.array([0.0, -0.0, -1.0, np.inf, -np.inf, 42.0], "f4"), n)
    cube = np.arange(3 * n, dtype="f8").reshape(n, 3)
    z = (np.arange(n * 2, dtype="f4") * 1j).reshape(n, 2)
    if not fresh:
        f[4::17] = np.nan
        cube[::33, 1] = np.nan
        z.imag[::13, 1] = np.nan
        z.real[1::8, 0] = np.nan
    letter = np.resize(np.array([b"x", b"", b"   ", b"\t", b"  A"], "S5"), n)
    cols = [
        fits.Column(name="flag", format="B", array=index.astype("u1")),
        fits.Column(name="flux", format="E", array=f, unit="nonsense_" if badunit else "Jy"),
        fits.Column(name="wave", format="3D", array=cube, unit="nm"),
        fits.Column(name="label", format="5A", array=letter),
        fits.Column(name="quality", format="J", array=flags, null=-1),
        fits.Column(name="value", format="2C", array=z),
        fits.Column(name="empty", format="M", array=np.full(n, np.nan + 1j, dtype="c16")),
        fits.Column(name="index", format="J", array=index),
    ]
    h = fits.BinTableHDU.from_columns(cols, name=ext)
    h.header["ORIGIN"] = "generated"
    h.header.add_history("first")
    h.header.add_history("second")
    out = io.BytesIO()
    fits.HDUList([fits.PrimaryHDU(), h, *([h.copy()] if extra else [])]).writeto(out)
    return out.getvalue()


def storage(a):
    data = np.asarray(a)
    if data.dtype.hasobject:
        # Variable-length FITS fields hold arrays. The raw bytes of their
        # object array would compare process addresses instead of the values.
        payload = tuple(storage(x) for x in data.flat)
    else:
        payload = data.tobytes()
    return type(a), a.dtype, a.shape, a.strides, a.flags.num, payload


def snapshot(t):
    return (
        type(t),
        t.masked,
        t.meta,
        t.colnames,
        [
            (
                storage(c),
                c.tobytes() if isinstance(c, MaskedColumn) and not c.dtype.hasobject else None,
                repr(c.unit),
                c.info.format,
                c.info.description,
                c.info.meta,
                storage(c.mask) if hasattr(c, "mask") else None,
                repr(c.fill_value) if isinstance(c, MaskedColumn) else None,
            )
            for c in t.itercols()
        ],
    )


def observed(cls, source, kw, active, edit):
    with (
        warnings.catch_warnings(record=True) as log,
        rt.capture_dispatch() as calls,
        rt.accelerate_fits_tables(masks=True) if active else nullcontext(),
    ):
        warnings.simplefilter("always")
        try:
            t = cls.read(source, **kw)
        except Exception as ex:
            result = ("error", type(ex), ex.args, str(ex))
        else:
            result = ["ok", snapshot(t)]
            if edit:
                t["flux"].mask[4] = False
                t["flux"][0] = 3.5
                t["wave"].mask[0, 0] = True
                t["quality"].fill_value = -2
                t["label"].mask[0] = True
                t.add_index("index")
                t["index"][0] = -5
                result.extend([snapshot(t), t.loc_indices[-5], snapshot(t[::3])])
                output = io.BytesIO()
                t.write(output, format="fits")
                result.append(output.getvalue())
        state = None
        if isinstance(source, io.BytesIO):
            state = "closed" if source.closed else (source.tell(), source.getvalue())
    assert connect.read_table_fits is ORIGINAL
    return (result, state, [(a.category, str(a.message)) for a in log]), calls


def compare(raw, expected=True, cls=Table, edit=False, **kwargs):
    def source():
        return io.BytesIO(raw) if type(raw) is bytes else raw

    kw = {"format": "fits", **kwargs} if type(raw) is bytes else kwargs
    stock, _ = observed(cls, source(), kw, False, edit)
    got, calls = observed(cls, source(), kw, True, edit)
    assert got == stock
    assert calls[READ] == int(expected and masks.supported())
    return stock


@pytest.mark.parametrize("n", [0, 1, 4095, 4096, 4097, 8193])
@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("hdu", [None, 1, "SOURCES"])
def test_threshold_vectors_complex_integer_null_text_and_metadata(n, cls, hdu):
    kw = {} if hdu is None else {"hdu": hdu}
    result, _, _ = compare(fixture(n), expected=n >= 4096, cls=cls, **kw)
    assert result[0] == "ok"


def test_automatic_format_paths_edit_and_write(tmp_path):
    path = tmp_path / "photometry.fits"
    raw = fixture()
    path.write_bytes(raw)
    for p in (str(path), path, raw):
        result, _, _ = compare(p, edit=True)
        assert result[0] == "ok"
    assert path.read_bytes() == raw


@pytest.mark.parametrize(
    "opts",
    [
        dict(memmap=True),
        dict(character_as_bytes=False),
        dict(mask_invalid=False),
        dict(strip_spaces=True),
        dict(astropy_native=True),
        dict(hdu=3),
        dict(hdu=0),
        dict(hdu=True),
        dict(hdu="missing"),
        dict(hdu=("SOURCES", 1)),
        dict(hdu="sources"),
        dict(format="made-up"),
        dict(badopt="error"),
    ],
)
def test_declined_options_keep_warnings_and_failures(opts):
    compare(fixture(), expected=False, **opts)


@pytest.mark.parametrize("strict", ["silent", "warn", "raise"])
def test_unit_parsing_warnings_and_failure(strict):
    result, _, _ = compare(fixture(badunit=True), unit_parse_strict=strict)
    assert result[0] == ("error" if strict == "raise" else "ok")


def test_multi_hdu_and_open_table_state_are_owned_by_astropy():
    compare(fixture(extra=True), expected=False)
    with fits.open(io.BytesIO(fixture()), character_as_bytes=True, memmap=False) as hdus:
        for src in (hdus, hdus[1]):
            compare(src, expected=False, format="fits")


def test_no_global_numpy_patch_and_context_restoration(monkeypatch):
    raw = fixture()
    before = np.isnan

    def read():
        with rt.capture_dispatch() as seen:
            Table.read(io.BytesIO(raw), format="fits")
            return seen[READ]

    with pytest.raises(TypeError, match="masks must be a bool"):
        with rt.accelerate_fits_tables(masks=1):
            pass
    with pytest.raises(RuntimeError, match="interrupt"):
        with rt.accelerate_fits_tables(masks=True), ThreadPoolExecutor(1) as pool:
            assert np.isnan is before and connect.np is np
            assert pool.submit(copy_context().run, read).result() == 0
            with rt.accelerate_fits_tables(masks=True):
                assert read() == int(masks.supported())
            with rt.use_backend("astropy"):
                assert read() == 0
            raise RuntimeError("interrupt")
    assert connect.read_table_fits is ORIGINAL and np.isnan is before
    with rt.accelerate_fits_tables(masks=True):
        monkeypatch.setattr(
            _native, "fits_numeric_masks", lambda *_: (_ for _ in ()).throw(AssertionError())
        )
        assert read() == 0
    assert connect.read_table_fits is ORIGINAL


def test_clean_values_and_dirty_vectors_select_actual_views(monkeypatch):
    if not masks.supported():
        pytest.skip("qualified FITS stack")
    original = masks._NumericTests.isnan
    seen = []

    def record(self, a):
        value = original(self, a)
        seen.append((a.shape, value is False))
        if value is False:
            assert not np.isnan(a).any()
        else:
            np.testing.assert_array_equal(value, np.isnan(a), strict=True)
        return value

    monkeypatch.setattr(masks._NumericTests, "isnan", record)
    compare(fixture(fresh=True))
    assert seen == [((4099,), True), ((4099, 3), True), ((4099, 2), True), ((4099,), False)]
    seen.clear()
    compare(fixture())
    assert len(seen) == 4 and not any(flag for _, flag in seen)


def test_bad_layout_and_unrelated_fields_use_stock():
    array = np.array([[np.nan, 1.0], [-1.0, 0.0]])
    tests = masks._NumericTests({array.ctypes.data: (array.dtype, array.shape, (8, 16), None)})
    for x in (array, array[1:], array.view("i8"), array.view(np.ma.MaskedArray)):
        np.testing.assert_array_equal(tests.isnan(x), np.isnan(x))
    with fits.open(io.BytesIO(fixture()), character_as_bytes=True, memmap=False) as hdus:
        records = hdus[1].data
        assert valid._layout(records, numeric=True)
        records._converted["flux"] = np.zeros(len(records))
        assert valid._layout(records, numeric=True) is None
        assert masks.reader(records) is None


@pytest.mark.parametrize("hdu", [None, 1, 2, "PHOTOMETRY", "EVENTS", "missing", "UNKNOWN", 3])
def test_other_hdus_native_logicals_and_flag_bytes(hdu):
    n = 4103
    flags = np.zeros((n, 32), bool)
    flags[::7, 0] = True
    flags[1::9, -1] = True
    a = np.arange(n, dtype="f4")
    a[1::20] = np.nan
    b = np.full((n, 3), -np.inf, dtype="f8")
    b[::11, 1] = np.nan
    photometry = fits.BinTableHDU.from_columns(
        [
            fits.Column(name="dup", format="L", array=flags[:, 0]),
            fits.Column(name="flux", format="E", array=a),
            fits.Column(name="good", format="3L", array=flags[:, :3]),
        ],
        name="PHOTOMETRY",
    )
    events = fits.BinTableHDU.from_columns(
        [
            fits.Column(name="event", format="32X", array=flags),
            fits.Column(name="coefficient", format="3D", dim="(3)", array=b),
            fits.Column(name="class", format="5X", array=flags[:, :5]),
        ],
        name="EVENTS",
    )
    out = io.BytesIO()
    fits.HDUList([fits.PrimaryHDU(), photometry, events]).writeto(out)
    stock, _, _ = compare(out.getvalue(), hdu in (1, 2, "PHOTOMETRY", "EVENTS"), hdu=hdu)
    assert stock[0] == ("error" if hdu in (3, "missing", "UNKNOWN") else "ok")


def test_duplicate_names_use_first_match():
    raw = fixture(extra=True)
    result, _, _ = compare(raw, hdu="SOURCES")
    assert result[0] == "ok"
    compare(raw, hdu=("SOURCES", 1), expected=False)


@pytest.mark.parametrize("field", ["logical", "bits", "scalar", "tdim", "heap", "unsigned"])
def test_unsupported_fields_and_absent_numeric_work(field):
    n = 4096
    col = {
        "logical": fits.Column(name="only", format="L", array=np.zeros(n, bool)),
        "bits": fits.Column(name="only", format="16X", array=np.zeros((n, 16), bool)),
        "scalar": fits.Column(name="only", format="J", array=np.arange(n)),
        "tdim": fits.Column(name="only", format="4E", dim="(2,2)", array=np.ones((n, 2, 2))),
        "heap": fits.Column(name="only", format="PE()", array=np.ones((n, 2))),
        "unsigned": fits.Column(name="only", format="I", bzero=32768, array=np.arange(n)),
    }[field]
    cols = [col]
    if field in ("heap", "unsigned"):
        cols.append(fits.Column(name="flux", format="E", array=np.arange(n)))
    out = io.BytesIO()
    fits.BinTableHDU.from_columns(cols).writeto(out)
    compare(out.getvalue(), expected=False)


@pytest.mark.parametrize("key", [1, "SOURCES"])
@pytest.mark.parametrize("factory", [str, lambda p: p])
def test_positional_table_extension_keeps_logical_state(tmp_path, key, factory):
    path = tmp_path / "table.fits"
    raw = fixture(extra=True)
    path.write_bytes(raw)
    stock = Table.read(factory(path), key)
    with rt.accelerate_fits_tables(masks=True), rt.capture_dispatch() as calls:
        candidate = Table.read(factory(path), key)
        assert calls[READ] == int(masks.supported())
    assert snapshot(stock) == snapshot(candidate)
    assert path.read_bytes() == raw


def test_replaced_unpack_and_reader_defer_without_overwriting_other_bindings(monkeypatch):
    raw = fixture()
    # Save the pre-scope binding for teardown, before dispatch is installed.
    monkeypatch.setattr(connect, "read_table_fits", ORIGINAL)

    def other_reader(*args, **kwargs):
        return ORIGINAL(*args, **kwargs)

    with rt.accelerate_fits_tables(masks=True), rt.capture_dispatch() as calls:
        monkeypatch.setattr(np, "unpackbits", lambda *_a, **_k: pytest.fail("changed unpack"))
        t = Table.read(io.BytesIO(raw), format="fits")
        assert t["flux"].mask[4] and not calls[READ]
        connect.read_table_fits = other_reader
    assert connect.read_table_fits is other_reader


@pytest.mark.parametrize("width", [4, 8])
@pytest.mark.parametrize("complex_pair", [True, False])
def test_arbitrary_nan_payloads_through_table_reader_and_mask_edits(width, complex_pair):
    n = 4101
    fmt = {(4, False): "E", (8, False): "D", (4, True): "C", (8, True): "M"}[width, complex_pair]
    dt = f">{'c' if complex_pair else 'f'}{width * (1 + complex_pair)}"
    data = values(width, n * 2 * (1 + complex_pair)).view(dt).reshape(n, 2)
    out = io.BytesIO()
    fits.BinTableHDU.from_columns(
        [
            fits.Column(name="flag", format="B", array=np.zeros(n, "u1")),
            fits.Column(name="obs", format="2" + fmt, array=data),
        ]
    ).writeto(out)
    with np.errstate(all="raise"):
        result, _, _ = compare(out.getvalue())
        assert result[0] == "ok"
        with rt.accelerate_fits_tables(masks=True):
            column = Table.read(io.BytesIO(out.getvalue()), format="fits")["obs"]
    assert np.asarray(column).tobytes() == data.tobytes()
    original = np.isnan(data)
    np.testing.assert_array_equal(column.mask, original, strict=True)
    selected = column[::2]
    selected.mask[0, 0] = not original[0, 0]
    assert column.mask[0, 0] != original[0, 0]
    assert np.asarray(column).tobytes() == data.tobytes()


def test_numeric_masks_keep_null_integer_without_missing_values_masked():
    n = 4096
    stream = io.BytesIO()
    fits.BinTableHDU.from_columns(
        [
            fits.Column(name="ok", format="I", null=-1, array=np.arange(n)),
            fits.Column(name="flux", format="D", array=np.zeros(n)),
        ]
    ).writeto(stream)
    raw = stream.getvalue()
    compare(raw)
    with rt.accelerate_fits_tables(masks=True):
        t = Table.read(io.BytesIO(raw), format="fits")
    assert isinstance(t["ok"], MaskedColumn) and t["ok"].fill_value == -1
    assert not np.any(t["ok"].mask) and not isinstance(t["flux"], MaskedColumn)


def test_sky_map_masks_edges_poles_and_no_overwrite(tmp_path):
    from examples.catalog_counts import counts, write_map

    t = Table()
    t["RA"] = MaskedColumn(
        [0.0, -0.0, 0.5, 90.0, 1.0, 359.999, 360.0, -0.5, np.nan, np.inf, 1.25, 88.0, 36.0, 77.0],
        mask=[i == 12 for i in range(14)],
    )
    t["DEC"] = MaskedColumn(
        [-90.0, -89.99, -90.0, 0.0, -0.001, 90.0, 90.0, -1.0, 1.0, -2.0, np.nan, 90.1, 8.0, 33.0],
        mask=[i == 13 for i in range(14)],
    )
    expected = np.zeros((180, 360), np.int64)
    expected[0, 359] = 3
    expected[90, 269] = 1
    expected[89, 358] = 1
    expected[179, 0] = 1
    np.testing.assert_array_equal(expected, counts(t))
    p = tmp_path / "map.fits"
    assert write_map(t, p) == 6
    before = p.read_bytes()
    with fits.open(p) as hdus:
        assert len(hdus) == 1 and hdus[0].header["CTYPE1"] == "RA---CAR"
        assert hdus[0].header["CDELT1"] == -1 and hdus[0].header["CDELT2"] == 1
        np.testing.assert_array_equal(hdus[0].data, expected)
    with pytest.raises(OSError):
        write_map(t, p)
    assert p.read_bytes() == before
    with pytest.raises(ValueError, match="scalar floating-point"):
        counts(Table(dict(RA=np.ones((5, 3)), DEC=np.zeros(5))))
