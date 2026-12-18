"""Compare stable Column permutations and subsequent index state to original Astropy."""

import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy.table import Column, MaskedColumn, QTable, Table
from astropy.table import sorted_array as sa

import rastropy as r
import rastropy.table as rt
from rastropy.table import _order

DTYPES = [
    "i1",
    "u1",
    "i2",
    "u2",
    "i4",
    "u4",
    "i8",
    "u8",
    "f4",
    "f8",
    ">i2",
    ">u2",
    ">i4",
    ">u4",
    ">i8",
    ">u8",
    ">f4",
    ">f8",
]


def hits(calls):
    return sum(
        n for (op, backend, _), n in calls.items() if op == "column.argsort" and backend == "rust"
    )


def sample(dtype, n=8193, seed=26):
    dt = np.dtype(dtype)
    rng = np.random.default_rng(seed)
    if dt.kind == "f":
        # Quiet NaN payloads, both infinities, zeros and signed minimum subnormals.
        f = np.finfo(dt)
        boundary = [
            -np.inf,
            -f.max,
            -1,
            -f.tiny,
            -f.smallest_subnormal,
            -0.0,
            0.0,
            f.smallest_subnormal,
            f.tiny,
            1,
            f.max,
            np.inf,
            np.nan,
            -np.nan,
        ]
        a = rng.standard_normal(n).astype(dt)
        a[::2] = np.resize(np.asarray(boundary, dtype=dt), len(a[::2]))
        u = a.view(np.dtype("u" + str(dt.itemsize)).newbyteorder(dt.byteorder))
        u[3::12] = np.asarray(np.nan, dtype=dt).view(u.dtype) | np.arange(
            len(u[3::12]), dtype=u.dtype
        )
        return a
    bounds = np.iinfo(dt)
    boundary = [bounds.min, bounds.max, bounds.min + 1, bounds.max - 1, 0, 1]
    if dt.itemsize == 8:
        boundary.extend([2**53 - 1, 2**53, 2**53 + 1, 2**63 - 1])
        if dt.kind == "u":
            boundary.extend([2**63, 2**63 + 1])
    a = np.frombuffer(rng.bytes(n * dt.itemsize), dtype=dt).copy()
    a[::3] = np.resize(np.asarray(boundary, dtype=dt), len(a[::3]))
    return a


def signature(col):
    # Inspect lazy state before touching any metadata descriptors.
    state = vars(col) if hasattr(col, "__dict__") else {}
    a = np.asanyarray(col)
    return (
        type(col),
        a.shape,
        a.strides,
        a.dtype.str,
        a.flags.num,
        a.tobytes(),
        type(a.base),
        tuple(sorted(state)),
        state.get("_name"),
        repr(state.get("_meta")),
        type(state.get("info")),
        len(state.get("indices", ())),
        np.ma.getmaskarray(a).tobytes() if isinstance(a, np.ma.MaskedArray) else None,
    )


def index_state(t):
    return (
        t.primary_key,
        t.colnames,
        repr(t.meta),
        tuple(sorted(vars(t))),
        tuple(signature(c) for c in t.columns.values()),
        tuple(
            (
                s.original,
                s._frozen,
                s.start,
                s._stop,
                s.step,
                s.index.engine,
                tuple(col.name for col in s.columns),
                s.index.data.unique,
                tuple(signature(col) for col in s.index.data.cols),
                signature(s.index.data.row_index),
            )
            for s in t.indices
        ),
    )


def event(fn):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            a = fn()
        except Exception as exc:
            out = type(exc), exc.args, str(exc)
        else:
            out = signature(a) if isinstance(a, np.ndarray) else repr(a)
    return out, tuple((w.category, str(w.message)) for w in seen)


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize("form", ["stable", "mergesort", "flag", "numpy", "readonly"])
def test_order_storage_and_lazy_finalization(dtype, form):
    cols = [Column(sample(dtype), name="key") for _ in range(2)]
    if form == "readonly":
        for c in cols:
            c.flags.writeable = False
            c.info.name

    def sort(c):
        if form == "numpy":
            return np.argsort(c, kind="stable")
        if form == "flag":
            return c.argsort(stable=True)
        return c.argsort(kind="stable" if form == "readonly" else form)

    a = sort(cols[0])
    with r.accelerate_column_sort(), r.capture_dispatch() as calls:
        b = sort(cols[1])
    assert hits(calls) == 1
    assert signature(a) == signature(b)
    assert signature(cols[0]) == signature(cols[1])
    assert type(b) is Column and b.base is b.parent_table is None
    assert not b.indices and not np.shares_memory(cols[1], b)
    b[0] = 7777
    assert signature(cols[0]) == signature(cols[1])


@pytest.mark.parametrize("cls", [Table, QTable, rt.Table, rt.QTable])
@pytest.mark.parametrize("dtype", ["i8", ">u8", ">f4", "f8"])
@pytest.mark.parametrize("reverse", [True, False])
def test_stable_table_and_subsequent_inplace_sort(cls, dtype, reverse):
    raw = sample(dtype)

    def run(kind, scope):
        t = kind({"key": raw, "sequence": np.arange(len(raw))}, meta={"object": "test"})
        ref = t["sequence"]
        with scope(), r.capture_dispatch() as calls:
            order = t.argsort(["key"], kind="stable", reverse=reverse)
            before = index_state(t)
            result = t.sort("key", kind="mergesort", reverse=reverse)
        assert result is None and ref is t["sequence"]
        assert np.array_equal(np.asarray(ref), np.asarray(order))
        return (signature(order), before, index_state(t)), calls

    expected, _ = run(QTable if issubclass(cls, QTable) else Table, nullcontext)
    actual, calls = run(cls, r.accelerate_column_sort if cls in (Table, QTable) else nullcontext)
    assert hits(calls) == 2
    assert actual == expected


@pytest.mark.parametrize("cls", [Table, QTable, rt.Table, rt.QTable])
@pytest.mark.parametrize("request_form", ["str", "tuple", "list"])
@pytest.mark.parametrize("unique", [False, True])
def test_index_attachments_and_mutation(cls, request_form, unique):
    values = np.arange(5050, dtype="i8")[::-1]
    if not unique:
        values = np.repeat(values[:240], 32)
    name = {"str": "id", "tuple": ("id",), "list": ["id"]}[request_form]

    def run(kind, scope):
        t = kind(dict(id=values, payload=np.arange(len(values))), meta={"test": [1]})
        before = vars(Column).get("argsort")
        with scope(), r.capture_dispatch() as counts:
            result = t.add_index(name, unique=unique)
        assert vars(Column).get("argsort") is before and result is None
        assert t.indices[0].index.engine is sa.SortedArray
        assert t.indices[0].index.columns[0] is t["id"]
        assert t.indices[0] is t["id"].indices[0]
        assert not np.shares_memory(t["id"], t.indices[0].index.data.cols[0])
        out = [index_state(t)]
        q = values[::83].copy()
        out.append(event(lambda: t.loc_indices[q]))
        out.append(event(lambda: t.add_row([values[0], 100])))
        out.append(index_state(t))
        t.add_row([6000, 10])
        t["id"][0] = 7000
        t.remove_row(3)
        out.append(index_state(t))
        with t.index_mode("freeze"):
            t["id"][0] = 8000
        out.append(event(lambda: t.loc_indices[[8000, 6000]]))
        out.append(index_state(t))
        t.remove_indices("id")
        out.append(index_state(t))
        return out, counts

    expected, _ = run(QTable if issubclass(cls, QTable) else Table, nullcontext)
    actual, calls = run(cls, r.accelerate_column_sort if cls in (Table, QTable) else nullcontext)
    assert calls == {("column.argsort", "rust", "radix" if unique else "runs"): 1}
    assert actual == expected


@pytest.mark.parametrize("size", [4095, 4096, 4097, 65535, 65536, 65537, 131073])
def test_size_fences_and_shared_group_kernel(size):
    x = sample("i8", size)
    expected = x.argsort(kind="stable")
    with r.accelerate_column_sort(), r.capture_dispatch() as calls:
        got = Column(x).argsort(kind="stable")
    assert hits(calls) == int(size >= 4096)
    np.testing.assert_array_equal(got, expected)
    order, bounds = r._native.table_group_indices(x)
    np.testing.assert_array_equal(order, expected)
    y = x[expected]
    np.testing.assert_array_equal(bounds, np.r_[0, np.flatnonzero(y[1:] != y[:-1]) + 1, size])


def test_partial_tie_recurs_in_disjoint_runs():
    keys = np.repeat(np.resize([4, 1, 4, 8, 2, 8, 1], 1051), 48)
    with r.accelerate_column_sort(), r.capture_dispatch() as calls:
        a = Column(keys).argsort(kind="stable")
        b = Column(keys[a]).argsort(kind="stable")
    assert calls == {
        ("column.argsort", "rust", "runs"): 1,
        ("column.argsort", "rust", "ascending"): 1,
    }
    np.testing.assert_array_equal(a, keys.argsort(kind="stable"))
    np.testing.assert_array_equal(b, np.arange(len(keys)))


@pytest.mark.parametrize(
    "kind",
    [
        "mask",
        "custom",
        "strided",
        "unit",
        "meta",
        "unusual",
        "unaligned",
        "matrix",
        "complex",
        "datetime",
        "longdouble",
        "f2",
        "snan32",
        "snan64",
        "indexed",
        "categorical",
    ],
)
def test_delegated_column_behavior(kind):
    class Child(Column):
        pass

    def make():
        values = np.arange(5201)[::-1].copy()
        if kind == "mask":
            return MaskedColumn(values, mask=values % 11 == 0)
        if kind == "custom":
            return Child(values)
        if kind == "strided":
            return Column(values)[::-1]
        if kind == "unaligned":
            x = np.ndarray(
                values.shape, dtype=values.dtype, buffer=bytearray(values.nbytes + 1), offset=1
            )
            x[:] = values
            return Column(x, copy=False)
        if kind == "matrix":
            return Column(np.column_stack([values, values]))
        if kind == "indexed":
            t = Table(dict(value=values))
            t.add_index("value")
            return t["value"]
        if kind == "unusual":
            return Column(values.astype(np.dtype("i8", metadata={"sample": True})))
        if kind.startswith("snan"):
            dt, bits = ("f8", 0x7FF0000000000001) if kind == "snan64" else ("f4", 0x7F800001)
            data = values.astype(dt)
            data.view("u" + dt[-1])[-1] = bits
            return Column(data)
        formats = {
            "complex": "c16",
            "datetime": "datetime64[s]",
            "longdouble": np.longdouble,
            "f2": "f2",
            "categorical": "U6",
        }
        c = Column(values.astype(formats.get(kind, "i8")))
        if kind == "unit":
            c.unit = "s"
        if kind == "meta":
            c.meta["nested"] = [{"value": 3}]
        return c

    a, b = make(), make()
    expected = event(lambda: a.argsort(kind="stable"))
    with r.capture_dispatch() as calls, r.accelerate_column_sort():
        actual = event(lambda: b.argsort(kind="stable"))
    # MaskedArray performs its own fill, then delegates to an ordinary Column.
    # The only eligible sort in this case is that inner, already filled array.
    assert hits(calls) == int(kind == "mask")
    # Padding bytes in extended precision inputs are not part of the result.
    assert actual == expected


@pytest.mark.parametrize(
    "args,kw",
    [
        ((), {}),
        ((), {"kind": "quicksort"}),
        ((), {"kind": "heapsort"}),
        ((), {"kind": "bogus"}),
        ((), {"axis": 1, "kind": "stable"}),
        ((), {"axis": None, "kind": "stable"}),
        ((), {"kind": "stable", "order": "k"}),
        ((), {"kind": "mergesort", "stable": True}),
        ((-1, "stable"), {}),
        ((), {"stable": False}),
        ((), {"descending": True, "stable": True}),
        ((), {"stable": 1}),
        ((), {"kind": np.str_("stable")}),
        ((), {"extra": True}),
    ],
)
def test_descriptor_parsing_and_rejections(args, kw):
    c = Column(sample("i8"))

    def sort():
        return c.argsort(*args, **kw)

    ref = event(sort)
    with r.accelerate_column_sort(), r.capture_dispatch() as calls:
        got = event(sort)
    assert ref == got
    assert not hits(calls)


@pytest.mark.parametrize("cls", [Table, rt.Table])
def test_index_errors_and_custom_engine(cls):
    class Alternate(sa.SortedArray):
        pass

    def run(kind, scope):
        table = kind(dict(k=sample("i4"), x=sample("i4"), bad=np.zeros((8193, 2))))
        with scope():
            events = [event(lambda: table.add_index(key)) for key in ["missing", "bad", ()]]
            events.append(event(lambda: table.add_index("x", engine="bad")))
            events.append(event(lambda: table.add_index("k", engine=Alternate)))
            events.append(event(lambda: table.add_index(["k", "x"])))
            return events, index_state(table)

    assert run(Table, nullcontext) == run(
        cls, r.accelerate_column_sort if cls is Table else nullcontext
    )


def test_context_restoration_backend_and_saved_bound_method(monkeypatch):
    c = Column(np.arange(5000))
    before = Column.argsort

    def run(method):
        with r.capture_dispatch() as counts:
            x = method(kind="stable")
            assert np.array_equal(x, c)
        return hits(counts)

    def enter():
        with r.accelerate_column_sort():
            return run(c.argsort)

    saved = c.argsort
    assert "argsort" not in vars(Column)
    with pytest.raises(ZeroDivisionError), r.accelerate_column_sort():
        copied = copy_context()
        inside = c.argsort
        assert enter() == run(inside) == 1
        assert run(saved) == Context().run(run, inside) == 0
        with r.use_backend("astropy"):
            assert run(inside) == 0
        with monkeypatch.context() as m:
            m.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert run(inside) == 0
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(copied.run, run, inside).result() == 0
            with pytest.raises(RuntimeError, match="main thread"):
                pool.submit(enter).result()
        raise ZeroDivisionError
    assert "argsort" not in vars(Column) and Column.argsort is before
    assert run(inside) == copied.run(run, inside) == 0
    with r.accelerate_column_sort():
        assert copied.run(run, c.argsort) == 0 and run(c.argsort) == 1


def test_modified_methods_and_rebound_kernel(monkeypatch):
    c = Column(np.arange(5000))

    def foreign(*a, **kw):
        return "external"

    with monkeypatch.context() as m:
        m.setattr(Column, "argsort", foreign)
        with r.accelerate_column_sort():
            assert c.argsort(kind="stable") == "external"
    assert "argsort" not in vars(Column)
    try:
        with r.accelerate_column_sort():
            Column.argsort = foreign
        assert Column.argsort is foreign
    finally:
        del Column.argsort
    with r.accelerate_column_sort(), r.capture_dispatch() as counts:
        monkeypatch.setattr(
            _order._native, "index_order", lambda *a: pytest.fail("unexpected call")
        )
        assert np.array_equal(c.argsort(kind="stable"), c)
    assert hits(counts) == 0


def test_composition_and_table_scopes():
    t = Table(dict(k=sample("i4"), x=sample("i8")))
    q = t["k"].view(np.ndarray)[::99].copy()
    ref = t.copy()
    ref.add_index("k")
    expected = ref.loc[q]
    with (
        r.capture_dispatch() as calls,
        r.accelerate_index_lookup(),
        r.accelerate_table_sort(),
        r.accelerate_column_sort(),
        r.accelerate_indexed_slicing(),
    ):
        t.add_index("k")
        actual = t.loc[q]
    assert hits(calls) >= 1 and calls["table.index_lookup", "rust", "1"] == 1
    assert index_state(actual) == index_state(expected)


@pytest.mark.parametrize("cls", [Table, QTable])
@pytest.mark.parametrize("reverse", [False, True])
def test_ordered_visits_keep_duplicate_index_state_after_scope_exit(cls, reverse):
    """Repeat a target, sort equal times and NaNs, then edit the returned table."""
    from contextlib import ExitStack

    from astropy.table import index as ix

    ids = np.repeat(np.arange(512, dtype="i8")[::-1], 16)
    times = np.resize(np.array([0.0, -0.0, 3.0, 1.0, np.nan], dtype=">f8"), len(ids))
    q = np.r_[np.random.default_rng(259).permutation(512)[:256], 42, 42]
    q.flags.writeable = False
    methods = (Column.argsort, ix.TableLoc._get_row_idxs_as_list, ix.SlicedIndex.replace_rows)

    def run(enable):
        source = cls(dict(id=ids, mjd=times, visit=np.arange(len(ids))))
        with ExitStack() as stack, r.capture_dispatch() as calls:
            if enable:
                stack.enter_context(r.accelerate_index_lookup())
                stack.enter_context(r.accelerate_column_sort())
                owner = stack.enter_context(r.accelerate_indexed_slicing())
            source.add_index("id")
            selected = source[source.loc_indices[q]]
            order = selected.argsort("mjd", kind="stable", reverse=reverse)
            ordered = selected[order]
        assert methods == (
            Column.argsort,
            ix.TableLoc._get_row_idxs_as_list,
            ix.SlicedIndex.replace_rows,
        )
        if enable:
            assert hits(calls) == 3 and calls["table.index_lookup", "rust", "1"] == 1
            if owner.installed:
                assert owner.restored
                # Reversing a permutation produces a negative stride and delegates.
                assert owner.counts["accepted"] == int(not reverse)
        assert len(ordered) == 16 * len(q)
        # Astropy can retain a copy of the pre-permutation Column. Compare
        # both the stored key and its relationship to each live table.
        key = ordered.indices[0].index.columns[0]
        links = tuple(
            (key is t["id"], np.shares_memory(key, t["id"]), key.parent_table is t)
            for t in (ordered, selected, source)
        )
        stored = signature(key)
        before = index_state(ordered)
        repeated = event(lambda: ordered.loc_indices[42])
        missing = event(lambda: ordered.loc_indices[[42, 999]])
        assert missing[0][0] is KeyError
        rejected = event(lambda: ordered["id"].__setitem__(0, 999))
        assert (
            rejected[0][0] is ValueError and rejected[0][2] == "Could not remove row 0 from index"
        )
        failed_state = index_state(ordered)
        removal = event(lambda: ordered.remove_indices("id"))
        assert removal[0][0] is ValueError
        with ordered.index_mode("discard_on_copy"):
            rebuilt = ordered.copy()
        assert not rebuilt.indices
        rebuilt.add_index("id")
        rebuilt["id"][0] = 999
        rebuilt.remove_row(1)
        found = event(lambda: rebuilt.loc_indices[[42, 999]])
        assert rebuilt.loc_indices[999] == 0
        return (
            signature(order),
            links,
            stored,
            signature(key),
            before,
            repeated,
            missing,
            rejected,
            failed_state,
            removal,
            found,
            index_state(rebuilt),
            index_state(ordered),
            index_state(selected),
            index_state(source),
        )

    reference = run(False)
    assert run(True) == reference


def test_private_buffer_alias_size_and_invalid_encodings():
    x = np.arange(6001, dtype="i8")[::-1].copy()
    original = x.copy()
    fn = r._native.index_order
    with pytest.raises(ValueError, match="overlapping"):
        fn(x[:-1], x[1:], 0)
    assert np.array_equal(x, original)
    for width, values in [
        (1, x),
        (32, np.array([2**31])),
        (32, np.array([0x7F800001])),
        (64, np.array([0x7FF0000000000001])),
    ]:
        out = np.full_like(values, -77)
        assert fn(values, out, width) is None
        assert np.all(out == -77)
    dest = np.zeros_like(x)
    assert fn(x, dest[:-1], 0) is None
    dest.flags.writeable = False
    with pytest.raises((TypeError, ValueError)):
        fn(x, dest, 0)
    with pytest.raises(ValueError, match="contiguous"):
        fn(x[::2], np.zeros_like(x[::2]), 0)
    assert not np.any(dest)


@pytest.mark.parametrize("dtype", ["i8", "f4", "f8"])
@pytest.mark.parametrize("endwith", [False, True])
def test_masked_mro_and_inner_column(monkeypatch, dtype, endwith):
    x = sample(dtype)
    mask = np.arange(x.size) % 11 == 0
    c = MaskedColumn(x, mask=mask)
    saved = MaskedColumn.argsort
    options = dict(axis=0, kind="stable", endwith=endwith)
    ref = c.argsort(**options)
    flag_ref = event(lambda: c.argsort(stable=True))
    expected = c.filled(np.ma.minimum_fill_value(c) if endwith else np.ma.maximum_fill_value(c))
    if endwith and c.dtype.kind == "f":
        expected = c.filled(np.nan)
    seen = []
    fn = _order._attempt

    def check_inner(col):
        assert type(col) is Column and col is not c
        seen.append(col.tobytes())
        return fn(col)

    monkeypatch.setattr(_order, "_attempt", check_inner)
    with r.accelerate_column_sort():
        assert MaskedColumn.argsort is saved
        assert c.argsort.__func__ is saved
        assert signature(c.argsort(**options)) == signature(ref)
        assert event(lambda: c.argsort(stable=True)) == flag_ref
    assert seen == [expected.tobytes()]


def test_cooperative_subclass_keeps_next_descriptor():
    class Alternate(np.ndarray):
        def argsort(self, *args, **kw):
            return ("alternate", kw)

    class Custom(Column, Alternate):
        pass

    x = Custom(np.arange(4300))
    ref = x.argsort(kind="stable")
    with r.accelerate_column_sort():
        assert x.argsort(kind="stable") == ref
        assert Custom.argsort is Alternate.argsort


def byte_column(n=4096, width=19, gap=56, seed=319, shuffle=False):
    rng = np.random.default_rng(seed)
    # Generate arbitrary bytes, including embedded NULs and high bytes.
    a = np.frombuffer(rng.bytes(n * width), dtype=f"S{width}").copy()
    if width >= 3:
        a[:10] = [b"a\0z", b"a", b"", b"a\0\xff", b"a\0\x01"] * 2
    if not shuffle:
        a.sort(kind="stable")
        for i in range(0, n - 4, 47):
            a[i : i + 4] = a[i : i + 4][::-1]
    packed = np.zeros((n, width + gap), np.uint8)
    packed[:, gap:] = a.view("u1").reshape(n, width)
    return Column(packed[:, gap:].view(a.dtype)[:, 0], name="key", copy=False)


@pytest.mark.parametrize("width,gap", [(1, 0), (1, 6), (3, 4093), (8, 2), (19, 56), (64, 0)])
@pytest.mark.parametrize("form", ["stable", "flag", "readonly", "numpy"])
def test_byte_order_storage_and_padding(width, gap, form):
    a, b = (byte_column(width=width, gap=gap) for _ in range(2))
    if form == "readonly":
        a.flags.writeable = b.flags.writeable = False

    def sort(col):
        if form == "flag":
            return col.argsort(axis=0, stable=True)
        if form == "numpy":
            return np.argsort(col, kind="mergesort")
        return col.argsort(kind="stable")

    expected = sort(a)
    with r.accelerate_column_sort(), r.capture_dispatch() as calls:
        actual = sort(b)
    assert calls == {("column.argsort", "rust", "bytes"): 1}
    assert signature(actual) == signature(expected)
    assert signature(a) == signature(b)
    assert actual.base is None and not np.shares_memory(actual, b)
    actual[0] = -1
    assert signature(a) == signature(b)


@pytest.mark.parametrize("cls", [Table, QTable, rt.Table, rt.QTable])
@pytest.mark.parametrize("unique", [True, False])
@pytest.mark.parametrize("shuffle", [True, False])
def test_byte_index_after_edits_and_failed_insert(cls, unique, shuffle):
    a = np.array([f"J{i:08d}" for i in range(4100)], dtype="S19")
    a[2:8] = a[2:8][::-1]
    if not unique:
        a = np.repeat(a, 2)
    if shuffle:
        np.random.default_rng(20).shuffle(a)

    def run(kind, scope):
        raw = np.zeros(len(a), dtype=[("visit", ">i8"), ("name", "S19")])
        raw["name"], raw["visit"] = a, np.arange(len(a))
        t = kind(raw, copy=False)
        with scope(), r.capture_dispatch() as calls:
            assert t.add_index("name", unique=unique) is None
        states = [index_state(t)]
        assert t.indices[0] is t["name"].indices[0]
        assert not np.shares_memory(t.indices[0].index.data.cols[0], t["name"])
        states.append(event(lambda: t.loc_indices[a[::117]]))
        states.append(event(lambda: t.loc_indices[b"unknown"]))
        states.append(event(lambda: t.add_row([700, a[10]])))
        states.append(index_state(t))
        # Astropy 7.2.4 compares decoded scalar strings to raw bytes
        # during replacement. Preserve the exception and post-error state.
        states.append(event(lambda: t["name"].__setitem__(3, b"ABC")))
        states.append(index_state(t))
        t.remove_row(12)
        states.append(index_state(t))
        with t.index_mode("freeze"):
            t["name"][4] = b"DEF"
        states.append(event(lambda: t.loc_indices[[b"ABC", b"DEF"]]))
        states.append(index_state(t))
        t.remove_indices("name")
        states.append(index_state(t))
        return states, calls

    expected, _ = run(QTable if issubclass(cls, QTable) else Table, nullcontext)
    actual, calls = run(cls, r.accelerate_column_sort if cls in (Table, QTable) else nullcontext)
    assert hits(calls) == int(not shuffle)
    assert actual == expected


@pytest.mark.parametrize("kind", ["small", "wide", "stride", "negative", "random", "meta", "quick"])
def test_byte_order_declines(kind):
    def run(scope):
        c = byte_column(
            n=4095 if kind == "small" else 4096,
            width=65 if kind == "wide" else 19,
            gap=4078 if kind == "stride" else 4,
            shuffle=kind == "random",
        )
        if kind == "negative":
            c = c[::-1]
        if kind == "meta":
            c.meta["nested"] = [1, 2]
        with scope(), r.capture_dispatch() as calls:
            result = c.argsort(kind="quicksort" if kind == "quick" else "stable")
        assert not calls
        return signature(c), signature(result)

    assert run(nullcontext) == run(r.accelerate_column_sort)
