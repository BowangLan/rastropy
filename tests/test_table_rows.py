"""Differential Table constructors, including observable aliases and fallback order."""

import inspect
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import numpy as np
import pytest
from astropy.table import Column, QTable, Row, Table

import rastropy as rt
from rastropy import _native
from rastropy.table import QTable as LocalQ
from rastropy.table import Table as Local
from rastropy.table.table import Table as Deep

NATIVE = sys.version_info[:2] == (3, 12) and np.__version__ == "2.5.5"
CLASSES = (Table, QTable, Local, LocalQ)


def array(a):
    return (type(a), a.dtype.str, a.strides, a.shape, a.flags.num, np.asarray(a).tobytes())


def state(t):
    columns = []
    for c in t.columns.values():
        storage = []
        base = c
        while base is not None:
            storage.append(array(base))
            base = base.base
        columns.append(
            (
                c.name,
                c.unit,
                c.format,
                c.description,
                c.meta,
                storage,
                array(c.mask) if hasattr(c, "mask") else None,
                c.parent_table is t,
                repr(getattr(c, "fill_value", None)),
            )
        )
    return t.colnames, t.masked, t.meta, t.primary_key, columns


def run(cls, args, kw, active):
    with (
        warnings.catch_warnings(record=True) as log,
        rt.capture_dispatch() as calls,
        rt.use_backend("auto" if active else "astropy"),
        rt.accelerate_table_rows() if active and cls in (Table, QTable) else nullcontext(),
    ):
        warnings.simplefilter("always")
        try:
            table = cls(*args, **kw)
        except Exception as exc:
            table = type(exc), str(exc)
    return table, [(w.category, str(w.message)) for w in log], calls


def compare(cls, *args, reason=None, **kw):
    ref = QTable if issubclass(cls, QTable) else Table
    a, wa, _ = run(ref, args, kw, False)
    b, wb, calls = run(cls, args, kw, True)
    assert wa == wb
    if type(a) is tuple:
        assert a == b
    else:
        assert type(b) is cls
        assert state(a) == state(b)
    native = {k[2]: v for k, v in calls.items() if k[:2] == ("table.rows", "rust")}
    assert native == ({reason: 1} if reason and NATIVE else {})
    return b


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("form", ["indexed rows", "sequences", "dictionaries"])
@pytest.mark.parametrize("masked", [False, True])
@pytest.mark.parametrize("copy", [False, True])
def test_rows_metadata_and_mutation(cls, form, masked, copy):
    meta = {"history": [1, 2]}
    names = ["id", "mag", "ok"]
    data = [(i, -0.0 if i == 0 else 2.4 * i, i % 2 == 0) for i in range(240)]
    base = Table(rows=data, names=names)
    base["mag"].unit = "mag"
    base["mag"].description = "magnitude"
    base["mag"].format = "%.3f"
    base["mag"].meta["name"] = ["old"]
    base.meta["original"] = True
    if form == "indexed rows":
        # Reordered indices, negative construction, duplicates and later source changes.
        rows = [base[-1], *list(base)[::-1], base[0]]
        base["mag"][-1] = 42.125
    elif form == "dictionaries":
        rows = [dict(zip(names, item, strict=True)) for item in data]
    else:
        rows = tuple(list(item) if i % 2 else item for i, item in enumerate(data))
    before = state(base)
    t = compare(cls, rows=rows, names=names, meta=meta, masked=masked, copy=copy, reason=form)
    assert (t.meta["history"] is meta["history"]) is (not copy)
    assert t["mag"].unit is None and t["mag"].description is None
    assert t["mag"].meta == {} and t["mag"].format is None
    assert not np.shares_memory(t["mag"], base["mag"])
    t["mag"][0] = 99.0
    assert state(base) == before
    if form == "indexed rows":
        assert t["mag"][1] == 42.125
        base["mag"][-1] = 17
        assert t["mag"][1] == 42.125
    elif form == "dictionaries":
        assert rows[0]["mag"] == 0.0


@pytest.mark.parametrize("kind", "i1 u1 >i2 <i4 >i8 >u8 >u4 <u2 >f2 >f4 f8 >c8 c16 ?".split())
@pytest.mark.parametrize("cls", (Table, LocalQ))
def test_indexed_bits(cls, kind):
    rng = np.random.default_rng(621038)
    raw = np.frombuffer(rng.bytes(256 * np.dtype(kind).itemsize), dtype=kind)
    if kind == "?":
        raw = raw.copy() & True
    t = cls({"v": raw[::-1]}, copy=False)
    rows = tuple(t[i] for i in rng.integers(0, 256, size=257))
    compare(cls, rows, reason="indexed rows")
    compare(cls, data=rows, reason="indexed rows")


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("n", [0, 1, 127, 128, 129, 1025])
def test_threshold_and_auto_names(cls, n):
    rows = [(i, -0.0, False) for i in range(n)]
    compare(cls, rows=rows, reason="sequences" if n >= 128 else None)


@pytest.mark.parametrize("cls", CLASSES)
def test_record_types_and_reordering(cls):
    keys = ("number", "count", "band", "target", "ok", "flux", "error", "flag")
    rows = [
        (
            (-1) ** i * (2**62 + i),
            np.uint64(2**63 + i),
            i % 4,
            ["", "αλ", "🪐", "X\0Y"][i % 4],
            i % 2 == 0,
            [float("nan"), float("inf"), -0.0, float("-inf")][i % 4],
            np.float32(i * 0.2),
            np.bool_(i % 2),
        )
        for i in range(173)
    ]
    compare(cls, rows=rows, names=keys, reason="sequences")
    records = [dict(zip(keys, item, strict=True)) for item in rows]
    compare(cls, records, reason="dictionaries")
    compare(cls, rows=tuple(records), names=keys[::-1], reason="dictionaries")
    compare(cls, data=records, names=keys, reason="dictionaries")
    compare(cls, rows=rows, names=keys[:-1], reason="sequences")
    compare(cls, rows=rows, dtype=["f8"])


@pytest.mark.parametrize("cls", (Table, Local))
def test_noncanonical_boolean_and_source_aliases(cls):
    bits = np.resize(np.array([0, 2, 254, 1, 128], dtype="u1"), 140)
    initial = bits.tobytes()
    source = Table({"used": bits.view("?")}, copy=False)
    rows = list(source)
    table = compare(cls, rows=rows, reason="indexed rows")
    assert table["used"].tobytes() == (bits != 0).tobytes()
    assert bits.tobytes() == initial
    source.remove_row(139)
    error = compare(cls, rows=rows)
    assert error[0] is IndexError


def test_instance_hook_and_masked_mixed_sources():
    t = Table({"x": np.arange(140)})
    u = t.copy()
    rows = list(t)
    rows[-1] = u[0]
    compare(Table, rows=rows)
    rows[-1] = t[0]

    def fail():
        raise RuntimeError("custom row keys")

    rows[-1].keys = fail
    assert compare(Table, rows=rows) == (RuntimeError, "custom row keys")
    del rows[-1].keys
    rows[-1]._index = 10**80
    compare(Table, rows=rows)
    masked = Table(t, masked=True)
    masked["x"].mask[0] = True
    compare(Table, rows=list(masked))
    for values in (["string"] * 140, np.ones((140, 3))):
        compare(Table, rows=list(Table({"x": values})))


@pytest.mark.parametrize("mode", ["sparse", "order", "mixed", "masked", "oversize", "wide"])
def test_fallback_for_irregular_records(mode):
    rows = [dict(id=i, flux=i * 0.5) for i in range(160)]
    if mode == "sparse":
        del rows[0]["flux"]
    elif mode == "order":
        rows[-1] = dict(reversed(list(rows[-1].items())))
    elif mode == "mixed":
        rows[-1]["id"] = False
    elif mode == "masked":
        rows[3]["flux"] = np.ma.masked
    elif mode == "oversize":
        rows[8]["id"] = 1 << 64
    else:
        rows = [dict.fromkeys(map(str, range(129)), i) for i in range(160)]
    compare(Table, rows=rows)


def test_fallback_preserves_generator_and_callback_counts():
    def observe(active):
        events = []

        class Probe(dict):
            def keys(self):
                events.append("keys")
                return super().keys()

            def __getitem__(self, key):
                events.append(key)
                return super().__getitem__(key)

        def generate():
            for i in range(130):
                events.append(i)
                yield {"a": i}

        with rt.accelerate_table_rows() if active else nullcontext():
            g = Table(rows=generate())
            t = Table(rows=[{"a": i} for i in range(130)] + [Probe(a=130)])
        return events, state(g), state(t)

    assert observe(True) == observe(False)


def test_failure_teardown_and_dispatch_isolation(monkeypatch):
    before = Table.__init__
    sig = inspect.signature(Table)
    rows = [{"i": i} for i in range(200)]

    def check():
        with rt.capture_dispatch() as calls:
            out = Table(rows=rows)
            assert out["i"][10] == 10
        return sum(
            v for (op, backend, _), v in calls.items() if op == "table.rows" and backend == "rust"
        )

    with pytest.raises(ValueError, match="Cannot supply both"), rt.accelerate_table_rows():
        assert inspect.signature(Table) == sig
        with rt.accelerate_table_rows():
            assert check() == int(NATIVE)
        with rt.use_backend("astropy"):
            assert check() == 0
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(copy_context().run, check).result() == 0
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        assert check() == 0
        monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION")
        Table(rows, rows=rows)
    assert Table.__init__ is before
    assert check() == 0
    assert Deep is Local


def test_subclass_and_patched_entry(monkeypatch):
    class Custom(Table):
        pass

    rows = [{"a": i} for i in range(150)]
    original = Table.__init__
    events = []

    def changed(self, *args, **kwargs):
        events.append(type(self))
        return original(self, *args, **kwargs)

    with rt.accelerate_table_rows(), rt.capture_dispatch() as calls:
        assert type(Custom(rows=rows)) is Custom
        assert not calls
        monkeypatch.setattr(Table, "__init__", changed)
    assert Table.__init__ is changed
    with rt.accelerate_table_rows():
        Table(rows=rows)
        Local(rows=rows)
    assert events == [Table, Local]


def test_native_guarded_entry_points():
    source = Table({"x": [1, 2, 3]})
    assert _native.table_row_indices([], Row, source, 3) is None
    assert _native.table_row_indices([source[0]], Row, source, 0) is None
    assert _native.table_row_indices([1], Row, source, 3) is None
    assert _native.table_row_columns([(1, 2)], False) is None
    assert _native.table_row_columns([[1], [1, 2]], True) is None
    assert _native.table_row_columns([{1: 2}], True) is None
    assert _native.table_row_columns([{}], True) is None
    assert _native.table_row_columns([{"x": Column([1])}], True) is None
