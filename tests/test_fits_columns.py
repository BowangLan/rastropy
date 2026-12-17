"""Differential tests for fixed numeric FITS definitions and their lifetimes."""

import gc
import io
import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import ColDefs
from astropy.io.fits.column import Delayed
from astropy.table import Table

import rastropy as r
from rastropy import _native
from rastropy.table import Table as LocalTable

HEADER = ("fits.columns", "rust", "binary header")
RECORD = ("fits.columns", "python", "numeric record")


def make_file(form="E", n=11, *, dim=None, name="FLUX", extra=None):
    fields = [
        fits.Column(name="TIME", format="1D", unit="d", disp="D14.7"),
        fits.Column(name=name, format=form, dim=dim, unit="ct / s"),
        fits.Column(name="flag_3", format="J", disp="I7"),
    ]
    if extra is not None:
        fields.append(extra)
    hdu = fits.BinTableHDU.from_columns(fields, nrows=n)
    if n:
        hdu.data["TIME"] = np.arange(n) / 100
        hdu.data["flag_3"] = np.arange(n)
    buf = io.BytesIO()
    hdu.writeto(buf)
    return buf.getvalue()


def image(value):
    return type(value), value.dtype, value.shape, value.strides, value.flags.num, value.tobytes()


def cards(hdu):
    return [tuple((k, type(v), v) for k, v in vars(c).items()) for c in hdu.header._cards]


def columns(cols):
    states = []
    for col in cols:
        f = col.format
        a = col.array
        stored = ("pending", a.field) if type(a) is Delayed else image(a)
        state = [
            (k, type(v), v)
            for k, v in vars(col).items()
            if k not in ("array", "_parent_fits_rec", "_listeners", "_format")
        ]
        states.append(
            (
                type(col),
                tuple(vars(col)),
                state,
                type(f),
                str(f),
                tuple(vars(f).items()),
                stored,
                col._parent_fits_rec is None,
                col._listeners is not None and col._listeners.get(id(cols)) is cols,
            )
        )
    return type(cols), states


def exercise(raw, scope):
    with warnings.catch_warnings(record=True) as seen, scope:
        warnings.simplefilter("always")
        buf = io.BytesIO(raw)
        with fits.open(buf, memmap=False) as hdul:
            h = hdul[1]
            c = h.columns
            before = h._data_loaded, cards(h), columns(c)
            assert not h._data_loaded and c._listeners[id(h)] is h
            assert all(type(v.array) is Delayed for v in c)
            data = h.data
            assert h.columns is c and data.columns is c
            assert c._listeners[id(data)] is data
            assert all(col in data._col_weakrefs for col in c)
            after = cards(h), columns(c), image(data), [image(data.field(k)) for k in c.names]
            if len(data):
                data["flag_3"][0] = -111
                assert c["flag_3"].array[0] == -111
            assert c["flag_3"].unit is None
            c["flag_3"].unit = "ct"
            assert h.header["TUNIT3"] == "ct"
            copied = data.copy()
            restored = pickle.loads(pickle.dumps(data))
            sliced = data[::2]
            state = (cards(h), columns(c), image(copied), image(restored), image(sliced))
            out = io.BytesIO()
            hdul.writeto(out)
            retained = c["flag_3"]
            saved = out.getvalue()
    del data, c, h, hdul, sliced, copied, restored
    gc.collect()
    return (
        before,
        after,
        state,
        saved,
        image(retained.array),
        [(w.category, str(w.message)) for w in seen],
    )


@pytest.mark.parametrize("n", [0, 1, 31])
@pytest.mark.parametrize(
    "form,dim",
    [
        ("B", None),
        ("I", None),
        ("1J", None),
        ("K", None),
        ("E", None),
        ("1D", None),
        ("C", None),
        ("M", None),
        ("6E", "(3,2)"),
        ("6J", "(3, 1, 2)"),
        ("4D", None),
    ],
)
def test_columns_data_edits_and_lifetime(form, dim, n):
    raw = make_file(form, n, dim=dim)
    expected = exercise(raw, nullcontext())
    with r.capture_dispatch() as calls:
        actual = exercise(raw, r.accelerate_fits_columns())
    assert actual == expected
    assert calls[HEADER] == 1
    assert calls[RECORD] >= 1


def outcome(raw, alter=None):
    with warnings.catch_warnings(record=True) as seen, fits.open(io.BytesIO(raw)) as hdul:
        warnings.simplefilter("always")
        h = hdul[1]
        if alter:
            alter(h)
        try:
            c = h.columns
            result = columns(c), image(h.data)
        except (TypeError, ValueError, AssertionError, KeyError, fits.verify.VerifyError) as ex:
            result = type(ex), str(ex)
        return result, cards(h), [(w.category, str(w.message)) for w in seen]


@pytest.mark.parametrize(
    "edit",
    [
        ("TFORM2", "'BAD'"),
        ("TTYPE2", "'a''b'"),
        ("TTYPE2", "'-warn'"),
        ("TUNIT2", "'x: 2'"),
        ("TUNIT2", "'abc&'"),
        ("TUNIT2", "'new' ?"),
        ("TUNIT2", "'a'"),
        ("TUNIT2", "23"),
        ("TDISP1", "'BAD'"),
        ("TFIELDS", "0"),
        ("TFIELDS", "-1"),
        ("TFIELDS", "'bad'"),
    ],
)
def test_malformed_or_ambiguous_values(edit):
    key, replacement = edit
    raw = make_file()
    offset = raw.index(f"{key:<8}= ".encode())
    new = f"{key:<8}= {replacement:<70}".encode()
    raw = raw[:offset] + new + raw[offset + 80 :]
    expected = outcome(raw)
    with r.capture_dispatch() as calls, r.accelerate_fits_columns():
        assert outcome(raw) == expected
    if replacement != "'a'":
        assert calls[HEADER] == 0


def test_printable_ascii_and_unusual_column_cards():
    """Keep lazy caches, warning order, data and failures aligned on awkward cards."""
    printable = [chr(i) for i in range(32, 127)]
    units = [c + x for c in printable for x in ("", "a", "  ", "0.1", "/", " : 1")]
    units.extend("z" + c + "x" for c in printable)
    units.extend(["a:1", "a.b:1", "aa.b:0.3", " /yes", "t:2e-7", "a'+/ ", "''/", "'x'", "'&'"])
    variants = {
        "TUNIT2": units,
        "TDIM2": [
            "(0)",
            "(0,3)",
            "(1,1)",
            "(2,4)",
            "(a,b)",
            "(3,)",
            "(,1)",
            "3,2",
            "()",
            "(6)",
            "(" + "9" * 31 + ")",
            "(2,3)junk",
        ],
        "TDISP1": ["D10.3", "E", "Q", "f", "L", "F0.0", "E0.0e0", "F3.4", "BAD", " "],
        "TTYPE2": ["0x1", "0", "TIME", "_", "0" * 68, "_" * 68, "0" * 67],
    }
    base = make_file("6E", dim="(3,2)")
    with r.capture_dispatch() as calls:
        for key, values in variants.items():
            offset = base.index(f"{key:<8}= ".encode())
            for value in values:
                card = f"{key:<8}= '{value}'".ljust(80).encode()
                assert len(card) == 80
                raw = base[:offset] + card + base[offset + 80 :]
                expected = outcome(raw)
                with r.accelerate_fits_columns():
                    assert outcome(raw) == expected, (key, value)
    assert 0 < calls[HEADER] < sum(map(len, variants.values()))


@pytest.mark.parametrize(
    "alter",
    [
        lambda h: h.header["TFORM1"],
        lambda h: h.header.__setitem__("TUNIT2", "ph"),
        lambda h: h.header.append(("TTYPE2", "second")),
        lambda h: h.header.append(("TSCAL2", 2)),
        lambda h: h.header.append(("TDIM2", "(4,3)")),
        lambda h: h.header.append(("TNULL3", -999)),
        lambda h: h.header.cards["TTYPE2"].__setattr__("value", "NewName"),
    ],
)
def test_touched_or_extended_header(alter):
    raw = make_file()
    expected = outcome(raw, alter)
    with r.capture_dispatch() as calls, r.accelerate_fits_columns():
        assert outcome(raw, alter) == expected
    assert calls[HEADER] == 0


@pytest.mark.parametrize("form", ["8A", "L", "16X", "0E"])
def test_unsupported_formats(form):
    raw = make_file(form)
    expected = outcome(raw)
    with r.capture_dispatch() as calls, r.accelerate_fits_columns():
        assert outcome(raw) == expected
    assert calls[HEADER] == 0


def test_configuration_and_backend(monkeypatch):
    raw = make_file()
    with fits.conf.set_temp("strip_header_whitespace", False):
        expected = outcome(raw)
        with r.capture_dispatch() as calls, r.accelerate_fits_columns():
            assert outcome(raw) == expected
        assert not calls[HEADER]
    expected = outcome(raw)
    with r.capture_dispatch() as calls, r.accelerate_fits_columns():
        with r.use_backend("astropy"):
            assert outcome(raw) == expected
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert outcome(raw) == expected
        with monkeypatch.context() as m:
            m.setattr(_native, "fits_column_cards", lambda *args: pytest.fail())
            assert outcome(raw) == expected
        with monkeypatch.context() as m:
            original = fits.Column._verify_keywords
            m.setattr(fits.Column, "_verify_keywords", staticmethod(lambda **kw: original(**kw)))
            assert outcome(raw) == expected
    assert not calls[HEADER] and not calls[RECORD]


def test_nested_scope_threads_and_foreign_replacement():
    raw = make_file()
    initial = ColDefs._init_from_table, ColDefs._init_from_array
    expected = outcome(raw)
    try:
        with pytest.raises(RuntimeError, match="end"), r.capture_dispatch() as calls:
            with r.accelerate_fits_columns(), r.accelerate_fits_columns():
                assert outcome(raw) == expected
                assert Context().run(outcome, raw) == expected
                with ThreadPoolExecutor(1) as pool:
                    assert pool.submit(copy_context().run, outcome, raw).result() == expected
                ColDefs._init_from_table = foreign = object()
                raise RuntimeError("end")
        assert calls[HEADER] == 1
        assert ColDefs._init_from_table is foreign and ColDefs._init_from_array is initial[1]
    finally:
        ColDefs._init_from_table, ColDefs._init_from_array = initial


@pytest.mark.parametrize("fmt", ["fits", None])
def test_public_table_routes(tmp_path, fmt):
    path = tmp_path / "example.fits"
    path.write_bytes(make_file())
    expected = Table.read(path)
    with r.capture_dispatch() as calls:
        actual = LocalTable.read(path, format=fmt)
        with r.accelerate_fits():
            upstream = Table.read(path, format=fmt)
    for got in (actual, upstream):
        assert got.colnames == expected.colnames
        for name in expected.colnames:
            assert image(got[name]) == image(expected[name])
            assert got[name].unit == expected[name].unit
    assert calls[HEADER] == 2


def test_native_bytes_only():
    raw = b"TTYPE1  = 'TIME    '".ljust(80) + b"TFORM1  = 'D'".ljust(80)
    assert _native.fits_column_cards(raw, 1)[0] == (0, "TTYPE1", "name", "TIME    ", "'TIME    '")
    for bad in (raw[:-1], raw.replace(b"TIME", b"\xffIME"), raw + raw, b""):
        assert _native.fits_column_cards(bad, 1) is None
    with pytest.raises(TypeError):
        _native.fits_column_cards(np.frombuffer(raw, dtype="u1"), 1)


@pytest.mark.parametrize("kind", ["u1", "i2", "i4", "i8", "f4", "f8", "c8", "c16"])
@pytest.mark.parametrize("shape", [(), (2,), (2, 1, 3)])
def test_direct_coldefs_preserves_field_views_and_metadata(kind, shape):
    dtype = np.dtype([("Counter", ">i4"), ("measurement", ">" + kind, shape)])

    def run():
        a = np.zeros(10, dtype=dtype)[::-2]
        a["measurement"] = 3
        cols = ColDefs(a)
        first = columns(cols)
        field = cols["measurement"].array
        field[0] = 4
        return first, np.shares_memory(a, field), image(a), columns(cols)

    expected = run()
    with r.capture_dispatch() as calls, r.accelerate_fits_columns():
        assert run() == expected
    assert calls[RECORD] == 1


@pytest.mark.parametrize("kind", ["S3", "u2", "u4", "u8", "bool"])
def test_non_numeric_and_pseudo_unsigned_record_types(kind):
    values = np.zeros(15, dtype=[("i", "i2"), ("val", kind)])
    expected = columns(ColDefs(values))
    with r.capture_dispatch() as calls, r.accelerate_fits_columns():
        assert columns(ColDefs(values)) == expected
    assert calls[RECORD] == 0


def test_delayed_value_triggers_load_and_hdu_update(tmp_path):
    def run(path):
        path.write_bytes(make_file())
        with fits.open(path, mode="update", memmap=True) as hdul:
            tab = hdul[1]
            cols = tab.columns
            assert not tab._data_loaded
            first = float(cols[0].array[1])
            assert tab._data_loaded
            cols[1].array[0] = 3.25
            cols[1].unit = "Jy"
            hdul.flush()
        with fits.open(path) as hdul:
            state = columns(hdul[1].columns), image(hdul[1].data)
        return first, state, path.read_bytes()

    expected = run(tmp_path / "stock.fits")
    with r.capture_dispatch() as calls, r.accelerate_fits_columns():
        assert run(tmp_path / "scoped.fits") == expected
    assert calls[HEADER] >= 1
