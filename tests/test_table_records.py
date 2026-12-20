"""Compare record conversion against the installed Astropy, including hidden owner state."""

import gc
import hashlib
import inspect
import os
import pickle
import subprocess
import sys
import warnings
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import units as u
from astropy.io import fits
from astropy.table import Column, QTable, Table
from astropy.table.mixins import registry
from hypothesis import given, settings
from hypothesis import strategies as st

import rastropy as rt
from rastropy import _native
from rastropy.table import QTable as LocalQ
from rastropy.table import Table as Local
from rastropy.table import _records as impl

SCOPE = rt.accelerate_table_records
READY = impl._SUPPORTED
ACTIVE = pytest.mark.skipif(not READY, reason="requires the qualified record path")
FAST = ("table.records", "rust", "column copies")
SLOW = ("table.records", "astropy", "field layout")
N = 16384
CLASSES = (Table, QTable, Local, LocalQ)


def raw_bytes(a):
    return hashlib.sha256(np.asarray(a).tobytes(order="C")).hexdigest()


def layout(a):
    return type(a), a.dtype, a.shape, a.strides, a.flags.num, raw_bytes(a)


def record(n=N, last=">u8", *, offset=0, fields=8, readonly=False):
    dtype = np.dtype([(f"a{i}", ">i8") for i in range(fields - 1)] + [("last", last)])
    backing = np.random.default_rng(367).integers(0, 256, n * dtype.itemsize + offset, dtype="u1")
    result = backing[offset:].view(dtype)
    if result.dtype["last"].base.kind == "U":
        result["last"] = np.resize(["α", "", "star", "x\0y", "λ  "], result["last"].shape)
    if readonly:
        result.flags.writeable = False
    return result


def snapshot(t):
    fields = []
    for c in t.itercols():
        a = c
        owners = []
        while isinstance(a, np.ndarray):
            owners.append(layout(a))
            a = a.base
        fields.append(
            (
                c.info.name,
                c.unit,
                c.info.format,
                c.info.description,
                c.info.meta,
                c.info.indices,
                c.info.parent_table is t,
                tuple(owners),
                type(a),
                layout(c.mask) if hasattr(c, "mask") else None,
            )
        )
    return t.colnames, t.masked, t.primary_key, t.meta, fields


def build(cls, data, scope=nullcontext, **kw):
    with warnings.catch_warnings(record=True) as notes, rt.capture_dispatch() as calls, scope():
        warnings.simplefilter("always")
        try:
            t = cls(data, **kw)
        except Exception as error:
            t = type(error), str(error)
    return t, [(w.category, str(w.message)) for w in notes], calls


def compare(cls, data, expected=FAST, **kw):
    ref = QTable if cls in (QTable, LocalQ) else Table
    before = layout(data)
    original, warnings_a, counts = build(ref, data, **kw)
    actual, warnings_b, calls = build(cls, data, SCOPE if cls is ref else nullcontext, **kw)
    assert not counts and warnings_a == warnings_b
    assert layout(data) == before
    assert calls == ({expected: 1} if READY and expected else {})
    if isinstance(original, tuple):
        assert original == actual
        return actual
    assert type(actual) is cls and snapshot(original) == snapshot(actual)
    if expected == FAST:
        for c in actual.itercols():
            if not isinstance(c, Column):
                assert not np.shares_memory(c, data)
                continue
            assert c.base.flags.owndata and c.base.flags.writeable
            assert c.base.base is None and c.base.flags.c_contiguous
            assert not np.shares_memory(c, data)
        assert len({id(c.base) for c in actual.itercols()}) == len(actual.colnames)
    return actual


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("n", (N - 1, N, N + 1, N + 255, N + 256, N + 257))
@pytest.mark.parametrize("recarray", (False, True))
def test_exact_threshold_and_column_owners(cls, n, recarray):
    a = record(n, offset=1, readonly=n % 2 == 0)
    if recarray:
        a = a.view(np.recarray)
    out = compare(cls, a, FAST if n >= N else None)
    baseline = (QTable if cls in (LocalQ, QTable) else Table)(a)
    assert snapshot(pickle.loads(pickle.dumps(out, 5))) == snapshot(
        pickle.loads(pickle.dumps(baseline, 5))
    )
    saved = layout(a)
    out["a0"][0] = -12345
    assert layout(a) == saved
    if a.flags.writeable:
        a["a0"][0] = 42
        assert out["a0"][0] == -12345


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize(
    "kind", ("b1", "i1", ">i2", "<u8", ">f4", "<f8", ">c16", "S11", ">U7", "<U7")
)
def test_bit_patterns_including_byte_order_and_vector_fields(cls, kind):
    a = record(N + 11, (kind, 9), offset=3)
    if np.dtype(kind).kind == "f":
        a["last"][:5] = np.array([-0.0, 0.0, np.nan, np.inf, -np.inf])[:, None]
    t = compare(cls, a)
    assert t["last"].shape == (len(a), 9)
    assert raw_bytes(a["last"]) == raw_bytes(t["last"])


@pytest.mark.parametrize("w", (1, 7, 8, 17, 255, 256, 257, 296, 511, 512, 513))
def test_both_byte_and_vector_limits(w):
    compare(Table, record(last=("u1", w)), None if w < 8 else SLOW if w > 512 else FAST)


@pytest.mark.parametrize("cls", CLASSES)
def test_metadata_copy_and_renaming(cls):
    meta = {"nested": {"observers": ["J"]}}
    data = record(N, last=(">f8", 5))
    names = ["observations", None, "alt", "b", "", "d", "e", "flux"]
    t = compare(
        cls,
        data,
        names=names,
        meta=meta,
        units={"flux": "mJy"},
        descriptions={"b": "spectra"},
        copy_indices=False,
    )
    assert t.colnames == ["observations", "a1", "alt", "b", "a4", "d", "e", "flux"]
    t.meta["nested"]["observers"].append("K")
    assert meta["nested"]["observers"] == ["J"]
    assert str(t["flux"].unit) == "mJy"


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize(
    "reason",
    [
        "alias",
        "mask",
        "typed",
        "datetime",
        "nested",
        "cube",
        "strided",
        "reverse",
        "flagged",
        "few",
        "short",
        "packed",
        "metadata",
        "objects",
        "custom",
    ],
)
def test_unqualified_inputs_preserve_astropy(cls, reason):
    data = record(N + 5, last=(">i4", 5))
    kw = {}
    expected = None
    if reason == "alias":
        kw["copy"] = False
    elif reason == "mask":
        kw["masked"] = True
    elif reason == "typed":
        kw["dtype"] = ["<i8"] * 8
    elif reason == "datetime":
        data, expected = record(last="M8[us]"), SLOW
    elif reason == "nested":
        data, expected = record(last=[("one", "i4"), ("two", "i4")]), SLOW
    elif reason == "cube":
        data, expected = record(last=(">f4", (2, 3))), SLOW
    elif reason == "strided":
        data = record(2 * N)[::2]
    elif reason == "reverse":
        data = data[::-1]
    elif reason == "flagged":
        data = np.ma.array(data)
        data.mask["a0"][3] = True
    elif reason == "few":
        data = record(last="S25", fields=7)
    elif reason == "short":
        data = data[:1]
    elif reason == "packed":
        data = np.zeros((N, 8), dtype=">f8")
    elif reason == "metadata":
        data = data.view(np.dtype(data.dtype, metadata={"instrument": "sky"}))
    elif reason == "objects":
        data = np.zeros(N, dtype=[(f"o{i}", "O") for i in range(8)])
    elif reason == "custom":

        class Records(np.ndarray):
            pass

        data = data.view(Records)
    if reason in ("flagged", "objects"):
        # Object pointer bytes and masked-array internals aren't portable.
        ref = QTable if cls in (LocalQ, QTable) else Table
        baseline, a, _ = build(ref, data)
        result, b, calls = build(cls, data, SCOPE)
        assert not calls and a == b
        assert result.colnames == baseline.colnames
        for key in baseline.colnames:
            np.testing.assert_array_equal(result[key], baseline[key])
            if hasattr(result[key], "mask"):
                np.testing.assert_array_equal(result[key].mask, baseline[key].mask)
        return
    result = compare(cls, data, expected, **kw)
    if reason == "alias":
        assert np.shares_memory(data, result["a0"])
        result["a0"][0] = 273
        assert data["a0"][0] == 273
        data["a0"][1] = 17
        assert result["a0"][1] == 17


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize(
    "arguments",
    [
        {"names": ["dup"] * 8},
        {"names": ["x"]},
        {"dtype": ["f8"]},
        {"dtype": ["f8"] * 8, "copy": False},
        {"units": [None]},
        {"descriptions": {"missing": "test"}},
        {"rows": [(1,)]},
        {"unknown": 42},
    ],
)
def test_original_failure_and_warning_order(cls, arguments):
    a = record()
    ref = QTable if cls in (LocalQ, QTable) else Table
    baseline, log_a, _ = build(ref, a, **arguments)
    current, log_b, _ = build(cls, a, SCOPE, **arguments)
    assert log_a == log_b
    if isinstance(baseline, tuple):
        assert current == baseline
    else:
        assert snapshot(baseline) == snapshot(current)


@pytest.mark.parametrize("cls", CLASSES)
def test_overlapping_input_fields_get_independent_outputs(cls):
    dt = np.dtype(
        {
            "names": [f"z{i}" for i in range(8)],
            "formats": [">i8"] * 8,
            "offsets": [11, 11, 10, 9, 8, 7, 6, 5],
            "itemsize": 65,
        }
    )
    base = np.random.default_rng(2026).integers(0, 256, N * dt.itemsize, dtype="u1")
    a = base.view(dt)
    out = compare(cls, a)
    out["z0"][0] = 99
    assert out["z1"][0] == a["z0"][0] != 99


@pytest.mark.parametrize("stride", [65, 1723, 2048, 2290, 3071, 8192, 65535, 65536])
@pytest.mark.parametrize("n", [255, 256, 257, 513])
def test_native_dynamic_tile_and_unaligned_offsets(stride, n):
    raw = np.random.default_rng(n).integers(0, 256, n * stride, dtype="u1").reshape(n, -1)
    fields = [raw[:, 13:32], raw[:, 1:4], raw[:, -min(stride - 3, 512) :], raw[:, :8]]
    before = raw_bytes(raw)
    raw.flags.writeable = False
    result = [np.full(a.size + 2, 173, "u1") for a in fields]
    for a in fields:
        a.flags.writeable = False
    _native.record_fields(fields, [a[1:-1] for a in result])
    assert raw_bytes(raw) == before
    for a, b in zip(fields, result, strict=True):
        assert b[0] == b[-1] == 173
        assert a.tobytes() == b[1:-1].tobytes()


@given(
    n=st.integers(2, 800),
    cuts=st.lists(st.tuples(st.integers(0, 12), st.integers(1, 512)), min_size=2, max_size=15),
)
@settings(max_examples=96, deadline=None)
def test_random_repeated_or_overlapping_gathers(n, cuts):
    source = np.arange(n * 524, dtype="u1").reshape(n, -1)
    views = [source[:, off : off + w] for off, w in cuts]
    out = [np.empty(n * w, dtype="u1") for _, w in cuts]
    _native.record_fields(views, out)
    assert [a.tobytes() for a in out] == [a.tobytes() for a in views]


@pytest.fixture(scope="module")
def catalog(tmp_path_factory):
    root = tmp_path_factory.mktemp("wide")
    n = N + 77
    rows = np.arange(n)
    cols = [
        fits.Column(
            name="SDSS_NAME", format="18A", array=np.resize(["X", "R22", "α".encode().hex()], n)
        ),
        fits.Column(name="LOGICAL", format="L", array=rows % 2 == 0),
        fits.Column(name="UNSIGNED", format="I", bzero=32768, array=rows.astype("u2") + 32768),
        fits.Column(name="MAG", format="5E", array=np.broadcast_to(rows[:, None], (n, 5))),
        fits.Column(name="PLATE_DUPLICATE", format="74J", array=rows[:, None] + np.arange(74)),
        fits.Column(name="A", format="D", array=rows),
        fits.Column(name="B", format="E", array=rows / 2),
        fits.Column(name="C", format="K", array=rows + 2**54),
        fits.Column(name="D", format="I", array=-rows),
    ]
    path = root / "records.fits"
    fits.BinTableHDU.from_columns(cols).writeto(path)
    return path


def convert(path, cls, enabled, as_bytes, memmap):
    before = hashlib.sha256(path.read_bytes()).digest()
    with (
        warnings.catch_warnings(record=True) as notes,
        rt.capture_dispatch() as calls,
        SCOPE() if enabled else nullcontext(),
        fits.open(path, memmap=memmap, character_as_bytes=as_bytes) as hdus,
    ):
        warnings.simplefilter("always")
        data = hdus[1].data
        start = layout(data)
        direct = data["PLATE_DUPLICATE"]
        old = raw_bytes(direct)
        result = cls(data)
        assert layout(data) == start
        assert all(not np.shares_memory(result[k], data[k]) for k in result.colnames)
        cache = [(name, layout(a)) for name, a in data._converted.items()]
        state = snapshot(result)
        result["PLATE_DUPLICATE"][0, 0] = 27
        assert raw_bytes(direct) == old
        data["A"][0] = 400
        assert result["A"][0] == 0
        ref = weakref.ref(data)
    del direct, data, hdus
    gc.collect()
    assert ref() is None
    assert result["PLATE_DUPLICATE"][0, 0] == 27
    assert hashlib.sha256(path.read_bytes()).digest() == before
    log = [(w.category, str(w.message)) for w in notes]
    return (start, state, cache, snapshot(result), log), calls


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("as_bytes", (True, False))
@pytest.mark.parametrize("memmap", (True, False))
def test_fits_views_conversions_caches_and_lifetime(catalog, cls, as_bytes, memmap):
    ref = QTable if cls in (LocalQ, QTable) else Table
    stock, none = convert(catalog, ref, False, as_bytes, memmap)
    actual, calls = convert(catalog, cls, True, as_bytes, memmap)
    assert actual == stock and not none
    expected = {FAST: 1} if READY else {}
    if READY and not as_bytes and cls in (Local, LocalQ):
        expected["fits.decode_ascii", "rust", "fixed width"] = 1
    assert calls == expected


@ACTIVE
@pytest.mark.parametrize("exc", (MemoryError, ValueError, RuntimeError, BufferError))
def test_prepare_failure_reuses_original_lookups(catalog, monkeypatch, exc):
    observed = []
    reads = []
    real = fits.FITS_rec.__getitem__

    def access(data, key):
        reads.append(key)
        return real(data, key)

    def broken(src, dst):
        dst[0][:] = 17
        dst[-1][-8:] = 0
        observed.append(len(dst))
        raise exc("injected private failure")

    with fits.open(catalog, memmap=True) as hdus:
        data = hdus[1].data
        baseline = Table(data)
        monkeypatch.setattr(impl, "_FIELDS", broken)
        monkeypatch.setattr(impl._native, "record_fields", broken)
        monkeypatch.setattr(fits.FITS_rec, "__getitem__", access)
        monkeypatch.setattr(
            impl,
            "_METHODS",
            tuple(
                (obj, key, access if value is real else value) for obj, key, value in impl._METHODS
            ),
        )
        result, log, calls = build(Table, data, SCOPE)
        assert not log and calls == {SLOW: 1}
        assert observed == [len(data.dtype.names)] and reads == list(data.dtype.names)
        assert snapshot(result) == snapshot(baseline)


@ACTIVE
def test_missing_kernel_registry_and_external_methods_delegate(monkeypatch):
    data = record()
    with monkeypatch.context() as mp:
        mp.setattr(_native, "record_fields", None)
        compare(Table, data, None)
        compare(LocalQ, data, None)
    seen = []

    def custom(self, *args, **kw):
        seen.append(type(self))
        return impl._ORIGINAL(self, *args, **kw)

    with monkeypatch.context() as mp:
        mp.setattr(Table, "_init_from_ndarray", custom)
        compare(Local, data, None)
        assert seen == [Table, Local]
        assert Table._init_from_ndarray is custom

    def handle(a):
        seen.append(type(a))
        return a * u.m

    with monkeypatch.context() as mp:
        mp.setitem(registry._handlers, "numpy.ndarray", handle)
        assert compare(QTable, data, None)["a0"].unit == u.m
        assert seen.count(np.ndarray) == 2 * len(data.dtype.names)


@ACTIVE
def test_nested_scope_hooks_thread_context_and_backend(monkeypatch):
    a = record()
    original = Table._init_from_ndarray
    with pytest.raises(LookupError), SCOPE():
        live = Table._init_from_ndarray
        assert live is not original and inspect.signature(live) == inspect.signature(original)
        with SCOPE(), rt.accelerate_table_rows(), rt.accelerate_fits_close():
            assert live is QTable._init_from_ndarray
            assert build(Table, a)[2] == {FAST: 1}
            assert build(Local, a)[2] == {FAST: 1}
            assert not Context().run(build, Table, a)[2]
            with ThreadPoolExecutor(1) as pool:
                assert not pool.submit(copy_context().run, build, QTable, a).result()[2]
                assert not pool.submit(build, Local, a).result()[2]
            with rt.use_backend("astropy"):
                assert not build(Table, a)[2] and not build(LocalQ, a)[2]
            with monkeypatch.context() as mp:
                mp.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
                assert not build(Local, a)[2]
                assert not build(Table, a)[2]
        raise LookupError
    assert Table._init_from_ndarray is QTable._init_from_ndarray is original


@ACTIVE
def test_no_overwrite_on_scope_exit():
    before = Table._init_from_ndarray
    try:
        with SCOPE():
            Table._init_from_ndarray = foreign = lambda *a: None
        assert Table._init_from_ndarray is foreign
    finally:
        Table._init_from_ndarray = before


def test_command_line_record_conversion(catalog, tmp_path):
    import json
    from pathlib import Path

    script = tmp_path / "read.py"
    script.write_text("""
from astropy.io import fits
from astropy.table import Table
import sys,hashlib
t=Table(fits.getdata(sys.argv[1],1))
print([(c.name,c.dtype.str,c.shape,hashlib.sha256(c.tobytes()).hexdigest()) for c in t.itercols()])
""")

    def launch(*args):
        return subprocess.run(
            [sys.executable, "-B", *args, str(script), str(catalog)],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
            env=dict(os.environ, PYTHONPATH=str(Path(rt.__file__).parents[1])),
        )

    original = launch()
    scoped = launch("-m", "rastropy", "--scope", "table-records", "--audit")
    assert scoped.stdout == original.stdout and not original.stderr
    expected = [dict(operation=FAST[0], backend=FAST[1], reason=FAST[2], calls=1)] if READY else []
    assert json.loads(scoped.stderr) == {"rastropy_dispatch": expected}
