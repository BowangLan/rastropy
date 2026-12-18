"""Public Astropy FITS writes, including observed failures and post-write state."""

import io
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context

import numpy as np
import pytest
from astropy import units as u
from astropy.io import fits
from astropy.io.fits import connect
from astropy.table import Column, MaskedColumn, Table

import rastropy as rt
from rastropy import _native

EVENT = ("fits.table_write", "rust", "fixed")


def state(t):
    return (
        tuple(sorted(vars(t))),
        t.primary_key,
        repr(vars(t).get("_meta")),
        [
            (
                c.name,
                c.dtype.str,
                c.shape,
                c.strides,
                c.flags.writeable,
                c.tobytes(),
                tuple(sorted(vars(c))),
                repr(c.meta),
                c.format,
                str(c.unit),
            )
            for c in t.itercols()
        ],
        [
            (tuple(c.name for c in ix.columns), np.asarray(ix.sorted_data()).tobytes())
            for ix in t.indices
        ],
    )


def write(t, dest=None, **kwargs):
    out = io.BytesIO() if dest is None else dest
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        try:
            result = t.write(out, format="fits", **kwargs)
        except Exception as exc:
            result = (type(exc), exc.args)
        return (
            result,
            [(w.category, str(w.message)) for w in messages],
            out.getvalue() if hasattr(out, "getvalue") else out.read_bytes(),
            out.tell() if hasattr(out, "tell") else None,
            state(t),
        )


def compare(factory, fast=True, **kwargs):
    expect = write(factory(), **kwargs)
    with rt.capture_dispatch() as calls, rt.accelerate_fits_tables():
        actual = write(factory(), **kwargs)
    assert actual == expect
    assert calls[EVENT] == int(fast)
    if fast:
        assert actual[0] is None


def data(n=4096):
    return Table({"id": np.arange(n, dtype=">i8"), "value": np.linspace(-1, 1, n)})


@pytest.mark.parametrize("n", (0, 1, 4095, 4096, 4097, 8192, 14400))
def test_admission_and_fits_block_boundaries(n):
    compare(lambda: data(n), fast=n >= 4096)


@pytest.mark.parametrize("dtype", ["u1", "i2", "i4", "i8", "f4", "f8"])
@pytest.mark.parametrize("order", "<>")
@pytest.mark.parametrize("mode", ["native", "strided", "reverse", "unaligned"])
def test_endian_views_and_every_bit_pattern_class(dtype, order, mode):
    def table():
        n = 8192
        dt = np.dtype(order + dtype)
        storage = np.random.default_rng(1118).bytes(n * dt.itemsize + 1)
        values = np.frombuffer(storage, dt, n, offset=int(mode == "unaligned"))
        if mode == "reverse":
            values = values[::-1]
        if mode == "strided":
            values = values[1::2]
        return Table([Column(values, name="flux", copy=False)], copy=False)

    compare(table)


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
def test_storage_bits_signaling_nan_signed_zeros_and_infinity(dtype):
    dt = np.dtype(dtype)
    word = np.dtype(dtype.replace("f", "u"))
    sign = 1 << (8 * dt.itemsize - 1)
    inf = 0x7F800000 if dt.itemsize == 4 else 0x7FF0000000000000
    bits = np.array([0, sign, 1, inf, inf + 1, sign + inf + 3, sign + inf, sign - 1], word)
    values = np.tile(bits.view(dt), 512)
    with np.errstate(all="raise"):
        compare(lambda: Table({"a": values}))


@pytest.mark.parametrize("width", [1, 2, 3, 4, 8, 19, 32, 257])
def test_fixed_text_and_odd_record_offsets(width):
    def table():
        t = data()
        strings = np.array(
            [b" ", b"\0", b"x ", b"a b", b"\xff", b"\0ab ", b" x", b"a \0b"], f"S{width}"
        )
        t.add_column(np.tile(strings, 512), name="name", index=0)
        t["code"] = np.arange(4096).astype("u1")
        return t

    compare(table)


def test_edits_index_and_existing_file(tmp_path):
    path = tmp_path / "index.fits"

    def run(active):
        t = data()
        t.add_index("id")
        path.write_bytes(b"existing")
        with (
            rt.capture_dispatch() as calls,
            rt.accelerate_fits_tables() if active else nullcontext(),
        ):
            denied = write(t, path)
            first = write(t, path, overwrite=True)
            t["id"][8] = 9000
            t["value"][9] = np.nan
            last = write(t, path, overwrite=True)
            loaded = Table.read(path)
            assert t.loc_indices[9000] == 8
            assert loaded["id"][8] == 9000 and np.ma.is_masked(loaded["value"][9])
        return (denied, first, last), calls

    expected, _ = run(False)
    actual, calls = run(True)
    assert expected == actual and calls[EVENT] == 3
    assert actual[0][0][0] is OSError and actual[0][2] == b"existing"
    assert actual[1][0] is None and actual[2][0] is None


@pytest.mark.parametrize(
    "new",
    [
        lambda dt=dt: Table({"id": np.arange(4096).astype(dt)})
        for dt in ("u2", "u4", "u8", "i1", "f2", "c8", "c16", "?", "U5")
    ]
    + [
        lambda: Table({"v": np.arange(8192).reshape(4096, 2)}),
        lambda: Table({"v": MaskedColumn(np.arange(4096), mask=np.arange(4096) % 2 == 0)}),
        lambda: Table({"a": np.zeros(4096) * u.Jy}),
        lambda: Table({"malformed\nname": np.zeros(4096)}),
        lambda: Table({"X": np.arange(4096)}, meta={"AUTHOR": "Survey"}),
        lambda: Table([Column(np.arange(4096), name="X", format="%04d")]),
    ],
)
def test_unhandled_schemas_keep_original_failures(new):
    compare(new, fast=False)


def test_named_hdu_append_and_public_conversion_stay_upstream(tmp_path):
    t = data()
    p = tmp_path / "catalog.fits"
    with rt.accelerate_fits_tables(), rt.capture_dispatch() as calls:
        t.write(p, name="first")
        t.write(p, append=True)
        hdu = connect.table_to_hdu(t, character_as_bytes=True)
        assert hdu.data.dtype["id"].isnative
        with fits.open(p) as hdus:
            assert len(hdus) == 3 and hdus[1].name == "FIRST"
    assert not calls


def test_context_threads_disabled_and_foreign_replacement(monkeypatch):
    current = connect.table_to_hdu
    with rt.capture_dispatch() as calls, rt.accelerate_fits_tables():
        with rt.accelerate_fits_tables():
            expected = write(data())
        with rt.use_backend("astropy"):
            assert write(data()) == expected
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(lambda: write(data())).result() == expected
        assert Context().run(lambda: write(data())) == expected
        with monkeypatch.context() as m:
            m.setattr(_native, "fits_pack", lambda *a: pytest.fail("replaced"))
            assert write(data()) == expected
        assert calls[EVENT] == 1
    assert connect.table_to_hdu is current
    with monkeypatch.context() as m:
        m.setattr(connect, "table_to_hdu", current)
        with pytest.raises(RuntimeError, match="abort"), rt.accelerate_fits_tables():
            connect.table_to_hdu = None
            raise RuntimeError("abort")
        assert connect.table_to_hdu is None
    assert connect.table_to_hdu is current


def test_native_layout_limits_and_private_output():
    raw = np.arange(16, dtype=np.uint8)
    raw.flags.writeable = False
    expected = np.array([[1, 0, 0], [3, 2, 1], [5, 4, 2], [7, 6, 3]], np.uint8)
    got = _native.fits_pack([(2, True, raw[:8]), (1, False, raw[:4])], 4)
    np.testing.assert_array_equal(got.reshape(-1, 3), expected)
    assert not np.shares_memory(got, raw)
    got[:] = 0
    np.testing.assert_array_equal(raw, np.arange(16))
    for bad in (
        [],
        [(0, False, raw)],
        [(1, True, raw)],
        [(2, False, raw[::2])],
        [(1, False, raw)] * 257,
        [(4097, False, raw)],
    ):
        with pytest.raises(ValueError, match="FITS buffers"):
            _native.fits_pack(bad, 16)


@pytest.mark.parametrize("mode", ["tables", "all"])
@pytest.mark.parametrize(
    "value", [b"abc123", b"ab cd ", b"    ", b"\0cd", b"ab \0cd", b"ab\xffcd1"]
)
def test_private_string_handling_and_file_bytes(mode, value):
    t = data()
    t["name"] = np.full(len(t), value, dtype="S6")
    expected = write(t)
    with (
        rt.accelerate_fits_tables() if mode == "tables" else rt.accelerate_fits(),
        rt.capture_dispatch() as calls,
    ):
        assert write(t) == expected
        assert calls[EVENT] == 1
        hdu = fits.table_to_hdu(t, character_as_bytes=True)
        assert "_scale_back_strings" not in vars(hdu.data)
        assert hdu.data.dtype["id"].isnative
        assert calls[EVENT] == 1


@pytest.mark.parametrize("n", [1, 4095, 4096, 4097])
def test_empty_lazy_and_overridden_columns(n):
    t = data(n)
    del t["id"]._meta
    expected = write(t)
    other = data(n)
    del other["id"]._meta
    with rt.accelerate_fits_tables(), rt.capture_dispatch() as calls:
        assert write(other) == expected
        assert calls[EVENT] == int(n >= 4096)
