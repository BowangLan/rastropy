"""Compare the FITS record cache, bit representation, writeback and failures."""

import io
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy.io import fits
from astropy.io.fits import column, fitsrec
from astropy.table import QTable, Table
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as r
from rastropy import _native
from rastropy.table import QTable as FastQTable
from rastropy.table import Table as FastTable

DECODE = ("fits.unpack_bits", "rust", "binary table X")
ENCODE = ("fits.pack_bits", "rust", "binary table X")
ORIGINALS = (fitsrec._unwrapx, fitsrec._wrapx)


def snapshot(v):
    return type(v), v.shape, v.dtype.str, v.strides, v.flags.num, v.tobytes()


def fixture(width=13, rows=257):
    # Set padding bits as well. Reading must ignore them, while flushing
    # an accessed column must clear them without touching its neighbors.
    n = (width + 7) // 8
    raw = np.random.default_rng(288 + width).integers(0, 256, (rows, n + 5), dtype="u1")
    cols = [
        fits.Column(name=k, format=f)
        for k, f in [("PRE", "3B"), ("FLAGS", f"{width}X"), ("POST", "I")]
    ]
    out = io.BytesIO()
    fits.BinTableHDU.from_columns(cols, nrows=rows, name="EVENTS").writeto(out)
    data = bytearray(out.getvalue())
    data[5760 : 5760 + raw.size] = raw.tobytes()
    return bytes(data), raw


def reference(raw, width):
    return np.unpackbits(raw[:, 3:-2], axis=1, count=width, bitorder="big")


@pytest.mark.parametrize(
    "width", [1, 2, 7, 8, 9, 13, 16, 24, 31, 32, 33, 63, 64, 65, 79, 255, 4095, 4096]
)
def test_load_store_cache_and_aliases(width):
    payload, raw = fixture(width)

    def run(scope):
        log = []
        with warnings.catch_warnings(record=True) as seen, scope:
            warnings.simplefilter("always")
            with fits.open(io.BytesIO(payload), memmap=False) as hd:
                table = hd[1].data
                assert not table._converted
                field = table["FLAGS"]
                assert table._converted["FLAGS"] is table.field(1) is table["flags"] is field
                assert not np.shares_memory(field, table)
                assert field.tobytes() == reference(raw, width).tobytes()
                log.append(snapshot(field))
                # A basic slice shares cache entries. A fancy-index copy does not.
                view, copy = table[1::2], table[[1, 3, 7]]
                assert np.shares_memory(view["FLAGS"], field)
                assert not np.shares_memory(copy["FLAGS"], field)
                before = copy["FLAGS"].copy()
                view["FLAGS"][:, -1] ^= True
                assert np.array_equal(copy["FLAGS"], before)
                assert table.tobytes() == raw.tobytes()
                for idx in range(2):
                    field[idx, 0] ^= True
                    target = io.BytesIO()
                    hd.writeto(target)
                    actual = np.frombuffer(
                        target.getvalue(), dtype="u1", count=raw.size, offset=5760
                    )
                    expected = raw.copy()
                    expected[:, 3:-2] = np.packbits(field, axis=1, bitorder="big")
                    assert actual.tobytes() == expected.tobytes()
                    assert table["FLAGS"] is field
                    log.append(
                        (
                            target.getvalue(),
                            table.tobytes(),
                            snapshot(field),
                            tuple(table._converted),
                        )
                    )
        return log, [(w.category, str(w.message)) for w in seen]

    stock = run(nullcontext())
    with r.capture_dispatch() as calls:
        assert run(r.accelerate_fits_bits()) == stock
    assert (calls[DECODE], calls[ENCODE]) == ((1, 2) if width > 1 else (0, 0))
    assert (fitsrec._unwrapx, fitsrec._wrapx) == ORIGINALS


@pytest.mark.parametrize(
    "rows,width,accepted",
    [
        (1, 32, True),
        (255, 7, False),
        (256, 7, True),
        (1, 8, True),
        (255, 13, True),
        (256, 13, True),
        (301, 32, True),
        (256, 4097, False),
    ],
)
def test_constructor_and_writeback(rows, width, accepted):
    bits = np.random.default_rng(14).integers(0, 2, (rows, width), dtype="u1").astype(bool)
    bits.flags.writeable = False
    saved = snapshot(bits)

    def run():
        c = fits.Column(name="BIT", format=f"{width}X", array=bits)
        hd = fits.BinTableHDU.from_columns(
            [c, fits.Column(name="MARK", format="J", array=np.arange(rows))]
        )
        out = io.BytesIO()
        hd.writeto(out)
        return snapshot(hd.data["BIT"]), out.getvalue(), snapshot(np.recarray.field(hd.data, "BIT"))

    expected = run()
    with r.capture_dispatch() as calls, r.accelerate_fits():
        assert run() == expected
    assert bool(calls[DECODE]) is accepted and bool(calls[ENCODE]) is accepted
    assert snapshot(bits) == saved


@pytest.mark.parametrize("mode", ["update", "readonly", "copyonwrite"])
def test_file_lifetime_and_flush(tmp_path, mode):
    data, _ = fixture(30, 1107)
    path = tmp_path / "records.fits"

    def run():
        path.write_bytes(data)
        with (
            warnings.catch_warnings(record=True) as caught,
            fits.open(path, memmap=True, mode=mode) as hd,
        ):
            warnings.simplefilter("always")
            flags = hd[1].data["FLAGS"]
            flags[::2, :] = True
            if mode == "update":
                hd.flush()
            first = path.read_bytes()
            flags[::7, 0] = False
        after = path.read_bytes()
        with fits.open(path, memmap=True) as hd:
            reloaded = snapshot(hd[1].data["FLAGS"])
        return (
            first,
            after,
            snapshot(flags),
            reloaded,
            [(w.category, str(w.message)) for w in caught],
        )

    expected = run()
    with r.capture_dispatch() as calls, r.accelerate_fits_bits():
        assert run() == expected
    assert calls[DECODE] == 2
    assert calls[ENCODE] == (2 if mode == "update" else 0)


@pytest.mark.parametrize("cls,fast", [(Table, FastTable), (QTable, FastQTable)])
@pytest.mark.parametrize("fmt", [None, "fits"])
def test_automatic_table_reads_and_forced_reference(cls, fast, fmt):
    data, _ = fixture(33)

    def load(kind):
        t = kind.read(io.BytesIO(data), format=fmt)
        return [(name, snapshot(t[name]), t[name].unit) for name in t.colnames], t.meta

    stock = load(cls)
    with r.capture_dispatch() as calls:
        assert load(fast) == stock
        with r.accelerate_fits_bits():
            assert load(cls) == stock
            with r.use_backend("astropy"):
                assert load(fast) == stock
    assert calls[DECODE] == 2


@given(width=st.integers(1, 283), rows=st.integers(1, 314), gap=st.integers(0, 109))
@settings(max_examples=80, deadline=None)
def test_native_stride_padding_and_alternate_oracle(width, rows, gap):
    n = (width + 7) // 8
    rng = np.random.default_rng(width * rows)
    base = rng.integers(0, 256, (rows, n + gap), dtype="u1")
    field = base[:, :n]
    expected = np.unpackbits(field, axis=1, bitorder="big", count=width)
    field.flags.writeable = False
    out = np.full((rows, width), 255, dtype="u1")
    assert _native.fits_bits(field, out, False)
    assert out.tobytes() == expected.tobytes()
    out.flags.writeable = False
    target = np.full_like(base, 123)
    assert _native.fits_bits(out, target[:, :n], True)
    assert target[:, :n].tobytes() == np.packbits(out, axis=1, bitorder="big").tobytes()
    assert np.all(target[:, n:] == 123)


def test_late_noncanonical_value_and_noncanonical_bool_storage():
    bits = np.zeros((260, 32), dtype="u1")
    bits[-1, -1] = 254
    raw = np.full((260, 4), 23, dtype="u1")
    assert not _native.fits_bits(bits, raw, True)
    assert (raw == 23).all()
    data, _ = fixture(32, 260)

    def run():
        with fits.open(io.BytesIO(data)) as hd:
            a = hd[1].data["FLAGS"]
            a.view("u1")[-1, -1] = 254
            out = io.BytesIO()
            hd.writeto(out)
            return out.getvalue(), snapshot(a)

    stock = run()
    with r.capture_dispatch() as calls, r.accelerate_fits_bits():
        assert run() == stock
    assert calls[DECODE] == 1 and calls[ENCODE] == 0
    assert calls["fits.pack_bits", "astropy", "reference"] == 1


@pytest.mark.parametrize(
    "failure", ["read-only", "short", "reversed", "broadcast", "wrong-dtype", "shared"]
)
def test_fallback_preserves_partial_write_and_exception(failure):
    data, _ = fixture()

    def run():
        with fits.open(io.BytesIO(data)) as hd:
            t = hd[1].data
            f = t["FLAGS"]
            if failure == "read-only":
                t.flags.writeable = False
            elif failure == "short":
                t._converted["FLAGS"] = f[:, :-1]
            elif failure == "reversed":
                t._converted["FLAGS"] = f[::-1]
            elif failure == "broadcast":
                t._converted["FLAGS"] = f[:1]
            elif failure == "wrong-dtype":
                t._converted["FLAGS"] = f.astype("f8")
            else:
                raw = np.recarray.field(t, "FLAGS")
                t._converted["FLAGS"] = np.broadcast_to(raw[:, :1], f.shape)
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                error = None
                try:
                    t._scale_back()
                except Exception as exc:
                    error = (type(exc), exc.args)
            return (
                error,
                t.tobytes(),
                snapshot(t["FLAGS"]),
                [(v.category, str(v.message)) for v in w],
            )

    expected = run()
    with r.capture_dispatch() as calls, r.accelerate_fits_bits():
        assert run() == expected
    assert calls[ENCODE] == 0 and calls["fits.pack_bits", "astropy", "reference"] == 1
    assert (expected[0] is not None) == (failure in ("read-only", "short", "wrong-dtype"))


def test_private_buffer_rejections_leave_destination_untouched():
    base = np.ones((290, 16), dtype="u1")
    a = np.ones((290, 2), dtype="u1")
    for raw, logical in [
        (base[:, :2], base),
        (a, base[::-1]),
        (a[:, ::-1], base),
        (a, base[:, :8]),
        (a[:1], base),
        (a[:, 0], base),
        (a, base.view("i1")),
        (a, np.zeros((290, 4097), dtype="u1")),
        (np.broadcast_to(a[0], a.shape), base),
    ]:
        for pack, src, dst in ((False, raw, logical), (True, logical, raw)):
            before = snapshot(dst)
            with pytest.raises((ValueError, TypeError)):
                _native.fits_bits(src, dst, pack)
            assert snapshot(dst) == before
    base.flags.writeable = False
    with pytest.raises((ValueError, TypeError, RuntimeError)):
        _native.fits_bits(a, base, False)


def test_context_thread_disable_patch_and_unwind(monkeypatch):
    data, _ = fixture()

    def read():
        with fits.open(io.BytesIO(data)) as hd:
            return snapshot(hd[1].data["FLAGS"])

    expected = read()
    with r.capture_dispatch() as counts, pytest.raises(RuntimeError, match="sentinel"):
        with r.accelerate_fits_bits():
            outer = fitsrec._unwrapx
            with r.accelerate_fits_bits():
                assert read() == expected
                assert fitsrec._unwrapx is outer
            with ThreadPoolExecutor(1) as pool:
                assert pool.submit(copy_context().run, read).result() == expected
            assert Context().run(read) == expected
            with r.use_backend("astropy"):
                assert read() == expected
            with monkeypatch.context() as m:
                m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
                assert read() == expected
            with monkeypatch.context() as m:
                m.setattr(_native, "fits_bits", None)
                assert read() == expected
            assert read() == expected
            raise RuntimeError("sentinel")
    assert counts[DECODE] == 2 and (fitsrec._unwrapx, fitsrec._wrapx) == ORIGINALS
    with monkeypatch.context() as m:

        def replacement(*args):
            return column._unwrapx(*args)

        m.setattr(fitsrec, "_unwrapx", replacement)
        with r.accelerate_fits_bits():
            assert fitsrec._unwrapx is replacement and read() == expected
        assert fitsrec._unwrapx is replacement
    with monkeypatch.context() as m:
        m.setattr(fitsrec, "_unwrapx", ORIGINALS[0])
        with r.accelerate_fits_bits():
            fitsrec._unwrapx = replacement
        assert fitsrec._unwrapx is replacement
    assert (fitsrec._unwrapx, fitsrec._wrapx) == ORIGINALS
