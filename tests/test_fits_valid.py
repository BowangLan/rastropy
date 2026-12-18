"""Compare real Table.read masks, metadata and failures with installed Astropy."""

import gc
import io
import warnings
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import connect
from astropy.table import MaskedColumn, Table

import rastropy as rt
from rastropy import _fits_pack, _fits_valid, _native

READ = ("fits.table_read", "rust", "complete")


def encoded(*cols, extra=False):
    out = io.BytesIO()
    h = fits.BinTableHDU.from_columns(cols)
    h.header["SURVEY"] = "test"
    h.header.add_history("sample")
    hdus = [fits.PrimaryHDU(), h]
    if extra:
        hdus.append(h.copy())
    fits.HDUList(hdus).writeto(out)
    return out.getvalue()


def fixture(n=4096):
    return encoded(
        fits.Column(name="id", format="B", array=np.arange(n, dtype="u1")),
        fits.Column(name="ra", format="D", array=np.linspace(-5, 30, n), unit="deg"),
        fits.Column(name="name", format="9A", array=np.full(n, b"Obj 42")),
    )


def observe(table):
    return (
        type(table),
        table.meta,
        table.masked,
        [
            (
                type(c),
                c.name,
                c.dtype,
                c.shape,
                c.strides,
                c.flags.num,
                c.tobytes(),
                np.asarray(c).tobytes(),
                np.ma.getmaskarray(c).tobytes(),
                repr(c.fill_value) if isinstance(c, MaskedColumn) else None,
                c.unit,
                c.format,
                c.description,
                c.meta,
            )
            for c in table.itercols()
        ],
    )


def read(raw, active, **kw):
    source = io.BytesIO(raw)
    with (
        warnings.catch_warnings(record=True) as notices,
        rt.capture_dispatch() as audit,
        rt.accelerate_fits_tables() if active else nullcontext(),
    ):
        warnings.simplefilter("always")
        try:
            t = Table.read(source, format="fits", **kw)
        except Exception as error:
            value = (type(error), error.args)
        else:
            value = [observe(t)]
            if len(t) and "id" in t.colnames:
                t["id"][0] = 17
                t.add_index("id")
                t["id"][0] = 18
                value.extend([observe(t), np.asarray(t.loc_indices[18]).tobytes()])
        state = None if source.closed else (source.tell(), source.getvalue())
    return (value, [(w.category, str(w.message)) for w in notices], state), audit


def compare(raw, fast, **kw):
    expected, _ = read(raw, False, **kw)
    actual, calls = read(raw, True, **kw)
    assert actual == expected
    assert calls[READ] == int(fast)
    if fast:
        assert isinstance(actual[0], list)
    return actual


@pytest.mark.parametrize("n", [0, 1, 4095, 4096, 4097, 65536])
def test_public_reader_boundary_and_subsequent_index_mutation(n):
    compare(fixture(n), n >= 4096)


@pytest.mark.parametrize("fmt", ["E", "D", "C", "M", "3E", "2D", "2C", "3M"])
@pytest.mark.parametrize("bad", ["none", "nan", "inf", "negative", "imaginary"])
def test_first_middle_last_and_vector_components(fmt, bad):
    complex_ = fmt[-1] in "CM"
    dt = complex if complex_ else float
    n = 4103
    shape = (n, int(fmt[0])) if len(fmt) > 1 else (n,)
    x = np.arange(np.prod(shape), dtype=dt).reshape(shape)
    x.flat[1] = -0.0
    if bad == "nan":
        x.flat[0] = np.nan
    elif bad == "inf":
        x.flat[x.size // 2] = np.inf
    elif bad == "negative":
        x.flat[-1] = -np.inf
    elif bad == "imaginary":
        x.flat[-1] = complex(7, np.nan) if complex_ else -np.nan
    raw = encoded(fits.Column(name="flux", format=fmt, array=x))
    compare(raw, bad == "none", hdu=1)


@pytest.mark.parametrize(
    "value,fast",
    [
        (b"", False),
        (b"  ", False),
        (b"\t", False),
        (b" x", False),
        (b"a b", True),
        (b"~", True),
        (b"!", True),
    ],
)
def test_text_predicate_checks_each_row(value, fast):
    v = np.full(5001, b"nonempty", dtype="S9")
    v[-1] = value
    compare(encoded(fits.Column(name="s", format="9A", array=v)), fast)


@pytest.mark.parametrize(
    "opts",
    [
        {"memmap": True},
        {"mask_invalid": False},
        {"strip_spaces": True},
        {"character_as_bytes": False},
        {"hdu": 0},
        {"hdu": 3},
        {"hdu": "bad"},
        {"astropy_native": True},
    ],
)
def test_nondefault_requests_and_hdu_warnings(opts):
    compare(fixture(), False, **opts)


@pytest.mark.parametrize("case", ["integer", "null", "offset", "logical", "dim", "extra", "bit"])
def test_unsupported_layouts(case):
    x = np.zeros(4096)
    c = fits.Column(name="value", format="D", array=x)
    other = {
        "integer": fits.Column(name="i", format="J", array=x),
        "null": fits.Column(name="i", format="I", null=0, array=x),
        "offset": fits.Column(name="i", format="J", bzero=100, array=x),
        "logical": fits.Column(name="i", format="L", array=x),
        "dim": fits.Column(name="i", format="2E", dim="(2)", array=np.zeros((4096, 2))),
        "bit": fits.Column(name="i", format="8X", array=np.zeros((4096, 8))),
    }.get(case)
    cols = [c, other] if other is not None else [c]
    if case == "integer":
        cols = [other]
    compare(encoded(*cols, extra=case == "extra"), False)


@pytest.mark.parametrize("drop", [1, 4000, 80000])
def test_truncated_input_and_external_stream_state(drop):
    # A one-byte cut removes only block padding. Astropy still loads every record.
    result = compare(fixture()[:-drop], drop == 1)
    if drop == 1:
        assert result[1] and "truncated" in result[1][0][1]


def test_only_reader_owned_hdus_and_files_qualify(tmp_path):
    p = tmp_path / "source.fits"
    p.write_bytes(fixture())
    stock = observe(Table.read(p))
    with rt.capture_dispatch() as audit, rt.accelerate_fits_tables():
        for src in [p, str(p), io.BytesIO(p.read_bytes())]:
            assert observe(Table.read(src)) == stock
        assert audit[READ] == 3
        with fits.open(p, character_as_bytes=True, memmap=False) as hdus:
            for src in (hdus, hdus[1]):
                assert observe(Table.read(src, format="fits")) == stock
            assert audit[READ] == 3


def test_scope_nesting_worker_foreign_replacement_and_disable(monkeypatch):
    original = connect.read_table_fits
    raw = fixture()

    def go():
        with rt.capture_dispatch() as audit, rt.accelerate_fits_tables():
            Table.read(io.BytesIO(raw))
        return audit[READ]

    with rt.accelerate_fits_tables():
        assert go() == 1
        with ThreadPoolExecutor(1) as pool:
            assert pool.submit(go).result() == 0
        assert Context().run(go) == 0
        with monkeypatch.context() as patch:
            patch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert go() == 0
        with monkeypatch.context() as patch:
            patch.setattr(_native, "fits_all_valid", lambda *a: True)
            assert go() == 0
    assert connect.read_table_fits is original
    with monkeypatch.context() as patch:
        patch.setattr(connect, "read_table_fits", original)
        with rt.accelerate_fits_tables():
            connect.read_table_fits = None
        assert connect.read_table_fits is None
    assert connect.read_table_fits is original


def test_native_declines_strides_and_untrusted_layouts():
    raw = np.zeros(16, dtype="u1")
    assert _native.fits_all_valid(raw, 8, [(8, 8)])
    assert not _native.fits_all_valid(raw[::2], 8, [(8, 8)])
    for stride, layout in [
        (0, [(8, 8)]),
        (16, [(15, 4)]),
        (8, [(8, 3)]),
        (8, [(7, 1), (2, 1)]),
        (7, [(7, 1)]),
    ]:
        assert not _native.fits_all_valid(raw, stride, layout)


@pytest.mark.parametrize("retain", [False, True])
def test_private_record_release_and_retained_column_survival(retain):
    t = Table.read(io.BytesIO(fixture()))
    t["ra"].unit = None
    t.meta.clear()
    h = _fits_pack._pack(t)
    assert not h.data._col_weakrefs
    assert len(h.data.base._col_weakrefs) == 3
    view, base = weakref.ref(h.data), weakref.ref(h.data.base)
    h.writeto(io.BytesIO())
    col = h.columns["ra"] if retain else None
    del h
    gc.collect()
    assert view() is None and base() is None
    if retain:
        assert col.array.tobytes() == t["ra"].tobytes()
        col.array[0] = 1
        assert t["ra"][0] != 1


def test_fully_cached_hdu_with_conversion_declines():
    with fits.open(io.BytesIO(fixture()), character_as_bytes=True, memmap=False) as hdus:
        a = hdus[1].data
        assert _fits_valid._complete(a)
        a._converted["ra"] = np.full(len(a), np.nan)
        assert not _fits_valid._complete(a)


@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize("backend", ["auto", "astropy"])
@pytest.mark.parametrize("n", [4095, 4096, 4203])
def test_drop_in_import_read_edit_write_and_repeat(tmp_path, explicit, backend, n):
    from rastropy.table import Table as Local

    x = np.arange(n)
    raw = encoded(
        fits.Column(name="id", format="K", array=x),
        fits.Column(name="flux", format="D", array=x / 32),
        fits.Column(name="target", format="8A", array=np.full(n, b"Obj")),
    )
    source = tmp_path / "in.fits"
    source.write_bytes(raw)
    options = {"format": "fits"} if explicit else {}
    before = (connect.read_table_fits, connect.table_to_hdu)

    def run(cls, filename):
        t = cls.read(source, **options)
        assert type(t) is cls
        t["id"][12] = 77
        t.meta.clear()
        # Compare the instance state apart from the declared local subclass.
        first = observe(t)[1:]
        t.write(filename, **options)
        body = filename.read_bytes()
        with pytest.raises(OSError) as exc:
            t.write(filename, **options)
        assert filename.read_bytes() == body
        t["flux"][-1] = np.nan
        t.write(filename, overwrite=True, **options)
        result = cls.read(filename, **options)
        assert type(result["flux"]) is MaskedColumn and result["flux"].mask[-1]
        return first, body, exc.value.args, filename.read_bytes(), observe(result)[1:]

    dest = tmp_path / "out.fits"
    expected = run(Table, dest)
    dest.unlink()
    with rt.use_backend(backend), rt.capture_dispatch() as audit:
        assert run(Local, dest) == expected
    expected = int(backend == "auto" and n >= 4096)
    assert audit[READ] == expected
    assert audit["fits.table_write", "rust", "fixed"] == 3 * expected
    assert audit["fits.table_release", "python", "parent"] == 3 * expected
    assert (connect.read_table_fits, connect.table_to_hdu) == before
    assert source.read_bytes() == raw


@pytest.mark.parametrize("which", ["subclass", "overridden", "thread", "QTable"])
def test_drop_in_writer_respects_overrides_and_thread_ownership(which, monkeypatch):
    from rastropy.table import QTable
    from rastropy.table import Table as Local

    class Custom(Local):
        pass

    data = {"id": np.arange(4096), "flux": np.ones(4096)}
    cls = {"subclass": Custom, "QTable": QTable}.get(which, Local)
    if which == "overridden":
        monkeypatch.setattr(
            Local, "as_array", lambda self, *a, **kw: Table.as_array(self, *a, **kw)
        )

    def save(table):
        with rt.capture_dispatch() as calls:
            stream = io.BytesIO()
            table.write(stream, format="fits")
        return stream.getvalue(), calls["fits.table_write", "rust", "fixed"]

    with ThreadPoolExecutor(1) as pool:
        actual = pool.submit(save, cls(data)).result() if which == "thread" else save(cls(data))
    assert actual == save(Table(data))
